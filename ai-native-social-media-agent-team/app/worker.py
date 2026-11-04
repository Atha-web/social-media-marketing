from __future__ import annotations

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from . import publisher, signals

logger = logging.getLogger(__name__)


def _safe(fn):
    async def run():
        try:
            await fn()
        except Exception:  # noqa: BLE001
            logger.exception("job %s failed", fn.__name__)

    run.__name__ = fn.__name__
    return run


def build_scheduler() -> AsyncIOScheduler:
    """Run in exactly one instance (the web process on a single replica)."""
    sch = AsyncIOScheduler(timezone="UTC")
    sch.add_job(_safe(publisher.publish_due), "interval", minutes=1, id="publish_due", max_instances=1)
    sch.add_job(_safe(signals.retry_new_events), "interval", minutes=5, id="retry_new", max_instances=1)
    sch.add_job(_safe(signals.poll_reviews), "interval", minutes=30, id="poll_reviews", max_instances=1)
    sch.add_job(_safe(signals.poll_search), "interval", hours=6, id="poll_search", max_instances=1)
    sch.add_job(_safe(signals.check_calendar), "cron", hour=7, id="calendar", max_instances=1)
    return sch
