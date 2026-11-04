from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return uuid.uuid4().hex


class Base(DeclarativeBase):
    pass


class ItemStatus(str, enum.Enum):
    draft = "draft"
    voice_review = "voice_review"  # failed voice gate
    needs_ok = "needs_ok"  # waiting for owner Approve / Hold
    approved = "approved"  # owner approved, awaiting publish
    publishing = "publishing"  # claimed by the publisher; stuck here after a crash = check manually, never auto-retry
    scheduled = "scheduled"  # cleared by both gates (routine), awaiting publish time
    published = "published"
    held = "held"
    failed = "failed"


class EventStatus(str, enum.Enum):
    new = "new"
    processing = "processing"
    done = "done"
    failed = "failed"


class Event(Base):
    __tablename__ = "events"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    type: Mapped[str] = mapped_column(String(64), index=True)
    source: Mapped[str] = mapped_column(String(64), default="manual")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), default=EventStatus.new.value, index=True)
    dedupe_key: Mapped[str | None] = mapped_column(String(200), unique=True, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Item(Base):
    __tablename__ = "items"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    event_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    kind: Mapped[str] = mapped_column(String(32))  # post | reply | review_reply | dm_reply | budget_change | site_change | report
    channel: Mapped[str] = mapped_column(String(32), default="")  # instagram | facebook | gbp | wordpress | none
    department: Mapped[str] = mapped_column(String(48), default="")
    title: Mapped[str] = mapped_column(String(200), default="")
    body: Mapped[str] = mapped_column(Text, default="")
    meta: Mapped[dict] = mapped_column(JSON, default=dict)  # image_url, reply_to, rating, etc.
    status: Mapped[str] = mapped_column(String(16), default=ItemStatus.draft.value, index=True)
    flags: Mapped[list] = mapped_column(JSON, default=list)  # gate findings
    voice_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cost_cents: Mapped[int] = mapped_column(Integer, default=0)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    external_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    actor: Mapped[str] = mapped_column(String(64))  # owner | system | agent:<name>
    action: Mapped[str] = mapped_column(String(64))
    item_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)


class Spend(Base):
    __tablename__ = "spend_ledger"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    item_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    cents: Mapped[int] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(String(200), default="")


class Metric(Base):
    __tablename__ = "metrics"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    source: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(64), index=True)
    value: Mapped[float] = mapped_column()
    dims: Mapped[dict] = mapped_column(JSON, default=dict)
