from __future__ import annotations

import asyncio
import hashlib
import hmac

import httpx

from ..config import get_settings


class MetaError(RuntimeError):
    pass


def verify_signature(app_secret: str, body: bytes, header: str | None) -> bool:
    """Validates X-Hub-Signature-256 on webhook deliveries."""
    if not app_secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


class MetaClient:
    def __init__(self) -> None:
        s = get_settings()
        self.s = s
        self.base = f"https://graph.facebook.com/{s.meta_graph_version}"

    @property
    def configured(self) -> bool:
        return bool(self.s.meta_page_token and (self.s.meta_page_id or self.s.meta_ig_user_id))

    async def _post(self, path: str, data: dict) -> dict:
        data = {**data, "access_token": self.s.meta_page_token}
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.post(f"{self.base}/{path}", data=data)
        if r.status_code >= 400:
            raise MetaError(f"Meta {path}: {r.status_code} {r.text[:300]}")
        return r.json()

    async def _get(self, path: str, params: dict) -> dict:
        params = {**params, "access_token": self.s.meta_page_token}
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.get(f"{self.base}/{path}", params=params)
        if r.status_code >= 400:
            raise MetaError(f"Meta {path}: {r.status_code} {r.text[:300]}")
        return r.json()

    async def post_facebook(self, message: str, image_url: str | None = None) -> str:
        if image_url:
            r = await self._post(f"{self.s.meta_page_id}/photos", {"url": image_url, "caption": message})
            return r.get("post_id") or r["id"]
        r = await self._post(f"{self.s.meta_page_id}/feed", {"message": message})
        return r["id"]

    async def post_instagram(self, caption: str, image_url: str) -> str:
        """Two-step: create container, wait until FINISHED, publish. Instagram requires media."""
        uid = self.s.meta_ig_user_id
        container = (await self._post(f"{uid}/media", {"image_url": image_url, "caption": caption}))["id"]
        for _ in range(10):
            st = await self._get(container, {"fields": "status_code"})
            if st.get("status_code") == "FINISHED":
                break
            if st.get("status_code") == "ERROR":
                raise MetaError("Instagram container failed processing")
            await asyncio.sleep(3)
        else:
            raise MetaError("Instagram container not ready in time")
        return (await self._post(f"{uid}/media_publish", {"creation_id": container}))["id"]

    async def reply_comment(self, platform: str, comment_id: str, message: str) -> str:
        path = f"{comment_id}/replies" if platform == "instagram" else f"{comment_id}/comments"
        return (await self._post(path, {"message": message}))["id"]

    async def send_dm(self, recipient_id: str, text: str) -> str:
        import json

        r = await self._post(
            f"{self.s.meta_page_id}/messages",
            {"recipient": json.dumps({"id": recipient_id}), "message": json.dumps({"text": text}), "messaging_type": "RESPONSE"},
        )
        return r.get("message_id", "")
