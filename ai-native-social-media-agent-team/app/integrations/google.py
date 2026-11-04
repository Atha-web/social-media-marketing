from __future__ import annotations

import time
from datetime import date, timedelta

import httpx

from ..config import get_settings

STAR = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5}


class GoogleError(RuntimeError):
    pass


class GoogleClient:
    """Search Console and Business Profile via one OAuth refresh token.

    Required scopes: webmasters.readonly, business.manage.
    """

    def __init__(self) -> None:
        self.s = get_settings()
        self._token: str | None = None
        self._exp = 0.0

    @property
    def configured(self) -> bool:
        return bool(self.s.google_client_id and self.s.google_client_secret and self.s.google_refresh_token)

    async def _access_token(self) -> str:
        if self._token and time.time() < self._exp - 60:
            return self._token
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": self.s.google_client_id,
                    "client_secret": self.s.google_client_secret,
                    "refresh_token": self.s.google_refresh_token,
                    "grant_type": "refresh_token",
                },
            )
        if r.status_code >= 400:
            raise GoogleError(f"token refresh failed: {r.status_code} {r.text[:200]}")
        j = r.json()
        self._token, self._exp = j["access_token"], time.time() + j.get("expires_in", 3600)
        return self._token

    async def _req(self, method: str, url: str, **kw) -> dict:
        tok = await self._access_token()
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.request(method, url, headers={"Authorization": f"Bearer {tok}"}, **kw)
        if r.status_code >= 400:
            raise GoogleError(f"{method} {url}: {r.status_code} {r.text[:300]}")
        return r.json() if r.content else {}

    # ---- Search Console
    async def gsc_query(self, start: date, end: date, dimension: str = "query", limit: int = 500) -> list[dict]:
        from urllib.parse import quote

        url = f"https://www.googleapis.com/webmasters/v3/sites/{quote(self.s.gsc_site_url, safe='')}/searchAnalytics/query"
        r = await self._req("POST", url, json={
            "startDate": start.isoformat(), "endDate": end.isoformat(), "dimensions": [dimension], "rowLimit": limit,
        })
        return r.get("rows", [])

    async def gsc_windows(self, dimension: str = "query") -> tuple[list[dict], list[dict]]:
        """(last 7 days, previous 28 days). GSC data lags ~2 days."""
        end = date.today() - timedelta(days=2)
        recent = await self.gsc_query(end - timedelta(days=6), end, dimension)
        base = await self.gsc_query(end - timedelta(days=34), end - timedelta(days=7), dimension)
        return recent, base

    # ---- Business Profile reviews
    def _loc(self) -> str:
        return f"accounts/{self.s.gbp_account_id}/locations/{self.s.gbp_location_id}"

    async def gbp_reviews(self, page_size: int = 20) -> list[dict]:
        r = await self._req("GET", f"https://mybusiness.googleapis.com/v4/{self._loc()}/reviews", params={"pageSize": page_size, "orderBy": "updateTime desc"})
        out = []
        for rv in r.get("reviews", []):
            out.append({
                "review_id": rv["reviewId"], "rating": STAR.get(rv.get("starRating", ""), 0),
                "comment": rv.get("comment", ""), "reviewer": rv.get("reviewer", {}).get("displayName", ""),
                "replied": "reviewReply" in rv, "time": rv.get("updateTime"),
            })
        return out

    async def gbp_reply(self, review_id: str, comment: str) -> str:
        await self._req("PUT", f"https://mybusiness.googleapis.com/v4/{self._loc()}/reviews/{review_id}/reply", json={"comment": comment})
        return review_id
