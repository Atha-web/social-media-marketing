from __future__ import annotations

from datetime import datetime

import httpx

from ..config import get_settings

BASE = "https://app.metricool.com/api"


class MetricoolError(RuntimeError):
    pass


class MetricoolClient:
    """Scheduling through Metricool. Verify payload shapes against your Metricool API plan/docs before go-live."""

    def __init__(self) -> None:
        self.s = get_settings()

    @property
    def configured(self) -> bool:
        return bool(self.s.metricool_user_token and self.s.metricool_user_id and self.s.metricool_blog_id)

    def _params(self) -> dict:
        return {"userId": self.s.metricool_user_id, "blogId": self.s.metricool_blog_id}

    def _headers(self) -> dict:
        return {"X-Mc-Auth": self.s.metricool_user_token}

    async def schedule_post(self, network: str, text: str, when: datetime, image_url: str | None = None) -> str:
        body = {
            "text": text,
            "providers": [{"network": network}],
            "publicationDate": {"dateTime": when.strftime("%Y-%m-%dT%H:%M:%S"), "timezone": self.s.timezone},
            "autoPublish": True,
            "media": [image_url] if image_url else [],
        }
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.post(f"{BASE}/v2/scheduler/posts", params=self._params(), headers=self._headers(), json=body)
        if r.status_code >= 400:
            raise MetricoolError(f"Metricool schedule: {r.status_code} {r.text[:300]}")
        j = r.json()
        data = j.get("data", j)
        return str(data.get("id") or data.get("uuid") or "scheduled")

    async def scheduled_posts(self, start: datetime, end: datetime) -> list[dict]:
        """Used by the calendar-thin detector."""
        params = {**self._params(), "start": start.strftime("%Y-%m-%dT%H:%M:%S"), "end": end.strftime("%Y-%m-%dT%H:%M:%S"), "timezone": self.s.timezone}
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.get(f"{BASE}/v2/scheduler/posts", params=params, headers=self._headers())
        if r.status_code >= 400:
            raise MetricoolError(f"Metricool list: {r.status_code} {r.text[:300]}")
        j = r.json()
        return j.get("data", j) if isinstance(j, dict) else j
