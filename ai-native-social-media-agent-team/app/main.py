from __future__ import annotations

import asyncio
import hmac
import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, Form, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy import func, select

from . import flow, gates, knowledge, publisher
from .audit import log
from .config import get_settings
from .db import create_all, session
from .integrations.meta import verify_signature
from .models import AuditLog, Event, Item, ItemStatus, Metric, Spend
from .playbooks import PLAYBOOKS

logger = logging.getLogger("agent_team")
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
templates.env.globals["settings"] = get_settings
COOKIE = "owner_session"
_tasks: set[asyncio.Task] = set()


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_settings().secret_key, salt="owner-session")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    if not s.dry_run and (s.secret_key == "change-me" or not s.owner_password):
        raise RuntimeError("Refusing to start with DRY_RUN=false: set SECRET_KEY and OWNER_PASSWORD")
    await create_all()
    sch = None
    if s.run_worker:
        from .worker import build_scheduler

        sch = build_scheduler()
        sch.start()
    yield
    if sch:
        sch.shutdown(wait=False)


app = FastAPI(title="AI Native Social Media Agent Team", lifespan=lifespan)


def require_owner(request: Request) -> str:
    s = get_settings()
    if not s.owner_password:  # dev mode only; lifespan forbids this when dry_run is false
        return "owner"
    tok = request.cookies.get(COOKIE)
    try:
        if tok and _serializer().loads(tok, max_age=60 * 60 * 12) == "owner":
            return "owner"
    except BadSignature:
        pass
    raise HTTPException(status_code=303, headers={"Location": "/login"})


Owner = Depends(require_owner)


def spawn(coro) -> None:
    t = asyncio.create_task(coro)
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)


# ---------- health & auth
@app.get("/healthz", response_class=PlainTextResponse)
async def healthz() -> str:
    async with session() as db:
        await db.execute(select(1))
    return "ok"


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse(request, "login.html", {"error": None})


@app.post("/login")
async def login(request: Request, password: str = Form(...)):
    s = get_settings()
    if s.owner_password and hmac.compare_digest(password.encode(), s.owner_password.encode()):
        resp = RedirectResponse("/", status_code=303)
        resp.set_cookie(COOKIE, _serializer().dumps("owner"), httponly=True, samesite="strict",
                        secure=request.url.scheme == "https", max_age=60 * 60 * 12)
        return resp
    return templates.TemplateResponse(request, "login.html", {"error": "Wrong password"}, status_code=401)


@app.post("/logout")
async def logout():
    resp = RedirectResponse("/login", status_code=303)
    resp.delete_cookie(COOKIE)
    return resp


# ---------- dashboard
async def _items(db, statuses: list[str], limit: int = 100):
    q = select(Item).where(Item.status.in_(statuses)).order_by(Item.created_at.desc()).limit(limit)
    return (await db.execute(q)).scalars().all()


@app.get("/", response_class=HTMLResponse)
async def queue(request: Request, _: str = Owner):
    async with session() as db:
        needs = await _items(db, [ItemStatus.needs_ok.value])
        voice = await _items(db, [ItemStatus.voice_review.value])
        upcoming = await _items(db, [ItemStatus.approved.value, ItemStatus.scheduled.value, ItemStatus.publishing.value])
        failed = await _items(db, [ItemStatus.failed.value], 20)
    return templates.TemplateResponse(request, "queue.html", {
        "needs": needs, "voice": voice, "upcoming": upcoming, "failed": failed, "dry_run": get_settings().dry_run})


@app.get("/items/{item_id}", response_class=HTMLResponse)
async def item_page(request: Request, item_id: str, _: str = Owner):
    async with session() as db:
        item = await db.get(Item, item_id)
        if not item:
            raise HTTPException(404)
        trail = (await db.execute(select(AuditLog).where(AuditLog.item_id == item_id).order_by(AuditLog.ts))).scalars().all()
    return templates.TemplateResponse(request, "item.html", {"item": item, "trail": trail})


_DECIDABLE = {ItemStatus.needs_ok.value, ItemStatus.voice_review.value, ItemStatus.held.value, ItemStatus.failed.value}


@app.post("/items/{item_id}/approve")
async def approve(item_id: str, body: str = Form(None), _: str = Owner):
    async with session() as db:
        item = await db.get(Item, item_id)
        if not item:
            raise HTTPException(404)
        if item.status not in _DECIDABLE:
            raise HTTPException(409, f"Item is {item.status}")
        edited = body is not None and body.strip() != item.body.strip()
        if edited:
            item.body = body.strip()
        item.status = ItemStatus.approved.value
        item.error = None
        if item.scheduled_for is None:
            item.scheduled_for = datetime.now(timezone.utc)
        await log(db, "owner", "approved", item.id, {"edited": edited, "overrode": item.flags})
    return RedirectResponse("/", status_code=303)


@app.post("/items/{item_id}/hold")
async def hold(item_id: str, _: str = Owner):
    async with session() as db:
        item = await db.get(Item, item_id)
        if not item:
            raise HTTPException(404)
        if item.status in (ItemStatus.published.value, ItemStatus.publishing.value):
            raise HTTPException(409, f"Item is {item.status}")
        item.status = ItemStatus.held.value
        await log(db, "owner", "held", item.id)
    return RedirectResponse("/", status_code=303)


# ---------- events
@app.get("/events", response_class=HTMLResponse)
async def events_page(request: Request, _: str = Owner):
    async with session() as db:
        evs = (await db.execute(select(Event).order_by(Event.created_at.desc()).limit(50))).scalars().all()
    return templates.TemplateResponse(request, "events.html", {"events": evs, "playbooks": PLAYBOOKS.values()})


@app.post("/events")
async def create_event(type: str = Form(...), details: str = Form(""), _: str = Owner):
    if type not in PLAYBOOKS:
        raise HTTPException(400, "unknown playbook")
    payload = {"details": details}
    async with session() as db:
        ev = Event(type=type, source="owner", payload=payload)
        db.add(ev)
        await db.flush()
        eid = ev.id
    spawn(flow.process_event(eid))
    return RedirectResponse("/events", status_code=303)


# ---------- results & audit
@app.get("/results", response_class=HTMLResponse)
async def results(request: Request, _: str = Owner):
    async with session() as db:
        counts = dict((await db.execute(select(Item.status, func.count()).group_by(Item.status))).all())
        spent = await gates.month_spend_cents(db)
        published = (await db.execute(select(Item).where(Item.status == "published").order_by(Item.updated_at.desc()).limit(30))).scalars().all()
        metrics = (await db.execute(select(Metric).order_by(Metric.ts.desc()).limit(30))).scalars().all()
    return templates.TemplateResponse(request, "results.html", {
        "counts": counts, "spent": spent / 100, "cap": knowledge.budget_cap_cents() / 100, "published": published, "metrics": metrics})


@app.get("/audit", response_class=HTMLResponse)
async def audit(request: Request, _: str = Owner):
    async with session() as db:
        rows = (await db.execute(select(AuditLog).order_by(AuditLog.ts.desc()).limit(200))).scalars().all()
    return templates.TemplateResponse(request, "audit.html", {"rows": rows})


# ---------- Meta webhooks (DMs / leads)
@app.get("/webhooks/meta")
async def meta_verify(request: Request):
    q = request.query_params
    if q.get("hub.mode") == "subscribe" and get_settings().meta_verify_token and \
            hmac.compare_digest(q.get("hub.verify_token", ""), get_settings().meta_verify_token):
        return PlainTextResponse(q.get("hub.challenge", ""))
    raise HTTPException(403)


@app.post("/webhooks/meta")
async def meta_webhook(request: Request, bg: BackgroundTasks):
    raw = await request.body()
    if not verify_signature(get_settings().meta_app_secret, raw, request.headers.get("X-Hub-Signature-256")):
        raise HTTPException(403, "bad signature")
    data = json.loads(raw)
    from .signals import emit

    for entry in data.get("entry", []):
        for m in entry.get("messaging", []):
            msg = m.get("message") or {}
            if not msg.get("text") or msg.get("is_echo"):
                continue
            payload = {"text": msg["text"], "recipient_id": m["sender"]["id"], "platform": data.get("object", "page")}
            bg.add_task(emit, "dm_lead", payload, f"dm:{msg.get('mid', m['sender']['id'] + str(m.get('timestamp')))}", "meta")
    return Response(status_code=200)
