"""Signal detectors: turn raw data into events. Pure functions where possible so they are testable."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .config import get_settings
from .db import session
from .flow import process_event
from .integrations.google import GoogleClient
from .integrations.metricool import MetricoolClient
from .models import Event

logger = logging.getLogger(__name__)


def detect_spikes(recent: list[dict], base: list[dict], ratio: float, min_clicks: int) -> list[dict]:
    """recent = last 7 days, base = prior 28 days (GSC rows with keys/clicks/impressions/position)."""
    base_daily = {r["keys"][0]: r.get("clicks", 0) / 28 * 7 for r in base}
    out = []
    for r in recent:
        q, clicks = r["keys"][0], r.get("clicks", 0)
        expected = max(base_daily.get(q, 0), 1)
        if clicks >= min_clicks and clicks / expected >= ratio:
            out.append({"query": q, "clicks": clicks, "expected": round(expected, 1), "ratio": round(clicks / expected, 2)})
    return sorted(out, key=lambda x: -x["ratio"])[:5]


def detect_rank_drops(recent: list[dict], base: list[dict], positions: float, min_impressions: int = 100) -> list[dict]:
    base_pos = {r["keys"][0]: r.get("position", 0) for r in base}
    out = []
    for r in recent:
        k = r["keys"][0]
        if k in base_pos and r.get("impressions", 0) >= min_impressions and r["position"] - base_pos[k] >= positions:
            out.append({"page": k, "from": round(base_pos[k], 1), "to": round(r["position"], 1)})
    return sorted(out, key=lambda x: x["from"] - x["to"])[:5]


async def emit(type_: str, payload: dict, dedupe_key: str, source: str = "signal") -> str | None:
    """Create an event once per dedupe_key and run it through the orchestrator."""
    try:
        async with session() as db:
            ev = Event(type=type_, source=source, payload=payload, dedupe_key=dedupe_key)
            db.add(ev)
            await db.flush()
            eid = ev.id
    except IntegrityError:
        return None
    await process_event(eid)
    return eid


async def poll_search() -> int:
    g, s = GoogleClient(), get_settings()
    if not g.configured or not s.gsc_site_url:
        return 0
    today = datetime.now(timezone.utc).strftime("%G-W%V")
    n = 0
    recent, base = await g.gsc_windows("query")
    for sp in detect_spikes(recent, base, s.spike_ratio, s.spike_min_clicks)[:1]:
        n += bool(await emit("search_demand_spike", sp, f"spike:{sp['query']}:{today}"))
    recent, base = await g.gsc_windows("page")
    for d in detect_rank_drops(recent, base, s.rank_drop_positions)[:1]:
        n += bool(await emit("ranking_drop", d, f"rankdrop:{d['page']}:{today}"))
    return n


async def poll_reviews() -> int:
    g = GoogleClient()
    if not g.configured or not get_settings().gbp_location_id:
        return 0
    n = 0
    for rv in await g.gbp_reviews():
        if rv["rating"] and rv["rating"] <= 2 and not rv["replied"]:
            n += bool(await emit("one_star_review", {**rv, "platform": "gbp"}, f"review:{rv['review_id']}"))
    return n


async def check_calendar() -> int:
    mc, s = MetricoolClient(), get_settings()
    if not mc.configured:
        return 0
    now = datetime.now(timezone.utc)
    posts = await mc.scheduled_posts(now, now + timedelta(days=s.calendar_min_days_ahead))
    if len(posts) >= s.calendar_min_days_ahead // 2:  # roughly one post every two days
        return 0
    key = f"calendar:{now.strftime('%G-W%V')}"
    return int(bool(await emit("calendar_thin", {"scheduled": len(posts), "days": s.calendar_min_days_ahead}, key)))


async def retry_new_events() -> int:
    """Pick up events that were stored but never processed (e.g. after a restart)."""
    async with session() as db:
        ids = (await db.execute(select(Event.id).where(Event.status == "new"))).scalars().all()
    for i in ids:
        await process_event(i)
    return len(ids)
