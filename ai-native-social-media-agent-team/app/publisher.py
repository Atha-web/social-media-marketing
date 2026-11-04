"""The only module that writes to external platforms.

Hard rule enforced here, not in prompts: an item is only sent if the owner approved it, or it was cleared
by both gates as routine. DRY_RUN (default true) turns every external write into a logged no-op.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select

from .audit import log
from .config import get_settings
from .db import session
from .integrations.google import GoogleClient
from .integrations.meta import MetaClient
from .integrations.metricool import MetricoolClient
from .models import Item, ItemStatus, Spend

logger = logging.getLogger(__name__)
_lock = asyncio.Lock()

PUBLISHABLE = {ItemStatus.approved.value, ItemStatus.scheduled.value}


class NotPublishable(Exception):
    pass


def assert_publishable(item: Item) -> None:
    if item.status not in PUBLISHABLE:
        raise NotPublishable(f"item {item.id} is '{item.status}', not approved or cleared")
    if item.channel in ("", "none"):
        raise NotPublishable("item has no external channel")
    if not item.body.strip():
        raise NotPublishable("empty body")


async def _send(item: Item) -> str:
    """Dispatch to the right platform. Returns the external id."""
    s = get_settings()
    meta, goog, mc = MetaClient(), GoogleClient(), MetricoolClient()
    m = item.meta or {}
    when = item.scheduled_for
    future = when is not None and when.replace(tzinfo=when.tzinfo or timezone.utc) > datetime.now(timezone.utc)

    if s.dry_run:
        return f"dry-run:{item.id}"

    if item.kind == "review_reply":
        if not goog.configured or not m.get("review_id"):
            raise RuntimeError("Google not configured or review_id missing")
        return await goog.gbp_reply(m["review_id"], item.body)
    if item.kind == "dm_reply":
        if not meta.configured or not m.get("recipient_id"):
            raise RuntimeError("Meta not configured or recipient_id missing")
        return await meta.send_dm(m["recipient_id"], item.body)
    if item.kind == "reply":
        if not meta.configured or not m.get("comment_id"):
            raise RuntimeError("Meta not configured or comment_id missing")
        return await meta.reply_comment(m.get("platform", "facebook"), m["comment_id"], item.body)
    if item.kind == "post":
        if item.channel == "instagram" and not m.get("image_url"):
            raise RuntimeError("Instagram posts need an image_url")
        if future and mc.configured:
            return await mc.schedule_post(item.channel, item.body, when, m.get("image_url"))
        if not meta.configured:
            raise RuntimeError("Meta not configured")
        if item.channel == "facebook":
            return await meta.post_facebook(item.body, m.get("image_url"))
        if item.channel == "instagram":
            return await meta.post_instagram(item.body, m["image_url"])
    raise RuntimeError(f"No publisher for kind={item.kind} channel={item.channel}")


async def publish_item(item_id: str) -> Item:
    """Claims the item (status -> publishing) before sending so a crash can never cause a double post."""
    async with session() as db:
        item = await db.get(Item, item_id)
        if item is None:
            raise NotPublishable("not found")
        assert_publishable(item)
        item.status = ItemStatus.publishing.value
        await log(db, "system", "publish_claimed", item.id)
    async with session() as db:
        item = await db.get(Item, item_id)
        try:
            ext = await _send(item)
            item.status, item.external_id, item.error = ItemStatus.published.value, ext, None
            if item.cost_cents:
                db.add(Spend(item_id=item.id, cents=item.cost_cents, note=f"{item.kind}/{item.channel}"))
            await log(db, "system", "published", item.id, {"external_id": ext, "dry_run": get_settings().dry_run})
        except Exception as e:  # noqa: BLE001
            logger.exception("publish failed for %s", item_id)
            item.status, item.error = ItemStatus.failed.value, str(e)[:1000]
            await log(db, "system", "publish_failed", item.id, {"error": str(e)[:500]})
        return item


async def publish_due() -> int:
    """Worker entry point. Sends everything approved/cleared whose time has come."""
    async with _lock:
        now = datetime.now(timezone.utc)
        async with session() as db:
            rows = (await db.execute(select(Item).where(Item.status.in_(PUBLISHABLE)))).scalars().all()
            due = []
            for i in rows:
                t = i.scheduled_for
                if t is not None and t.tzinfo is None:
                    t = t.replace(tzinfo=timezone.utc)
                # Metricool-bound future posts are handed over immediately; everything else waits for its time.
                if t is None or t <= now or MetricoolClient().configured and i.kind == "post":
                    due.append(i.id)
        for iid in due:
            await publish_item(iid)
        return len(due)
