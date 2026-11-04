from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from .models import AuditLog


async def log(db: AsyncSession, actor: str, action: str, item_id: str | None = None, detail: dict | None = None) -> None:
    db.add(AuditLog(actor=actor, action=action, item_id=item_id, detail=detail or {}))
