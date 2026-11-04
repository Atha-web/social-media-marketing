"""Orchestrator as a LangGraph: collect -> score -> brief -> draft -> gate/route.

Every event enters here. Nothing is published from this module; it only creates Items in a status
that the publisher later acts on (scheduled = cleared both gates, needs_ok = waiting for the owner).
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from . import gates, knowledge
from .audit import log
from .config import get_settings
from .db import session
from .llm import get_llm
from .models import Event, EventStatus, Item, ItemStatus
from .playbooks import CHANNELS, PLAYBOOKS

logger = logging.getLogger(__name__)


class State(TypedDict, total=False):
    event_id: str
    event_type: str
    payload: dict
    playbook: Any
    priority: int
    context: str
    brief: str
    drafts: list[dict]
    item_ids: list[str]


async def collect(state: State) -> State:
    async with session() as db:
        ev = await db.get(Event, state["event_id"])
        if ev is None:
            raise ValueError("event not found")
        ev.status = EventStatus.processing.value
        pb = PLAYBOOKS.get(ev.type)
        if pb is None:
            raise ValueError(f"unknown event type {ev.type}")
        await log(db, "system", "event_collected", detail={"event": ev.id, "type": ev.type})
        return {"event_type": ev.type, "payload": ev.payload, "playbook": pb}


async def score(state: State) -> State:
    pb = state["playbook"]
    priority = pb.priority
    p = state.get("payload", {})
    if p.get("rating") in (1, 2) or p.get("severity") == "high":
        priority = 1
    return {"priority": priority}


def _dept_context(names: list[str]) -> str:
    return "\n\n".join(f"## Agent: {n}\n{knowledge.agent_prompt(n)}" for n in names)


async def brief(state: State) -> State:
    pb = state["playbook"]
    depts = [pb.lead, *pb.support]
    system = (
        "You are the Orchestrator of a social media agent team. Write a short brief (max 200 words) for the "
        "drafting step: goal, audience, angle, constraints. Plain text.\n\n"
        + knowledge.voice_context() + "\n\n# Brand OS\n" + knowledge.brand_os() + "\n\n" + _dept_context(depts)
    )
    user = f"Playbook: {pb.title}\nSteps: {pb.steps}\nPriority: {state['priority']}\nEvent payload:\n{json.dumps(state['payload'], default=str)}"
    res = await get_llm().json(system + '\nReturn {"brief": "..."}', user)
    return {"brief": str(res.get("brief", ""))}


async def draft(state: State) -> State:
    pb = state["playbook"]
    system = (
        f"You are the {pb.lead} agent drafting output items. Follow the brief and brand voice exactly. "
        f"Allowed kinds: {list(pb.allowed_kinds)}. Allowed channels: {list(CHANNELS)} (use 'none' for internal reports). "
        'Return {"items": [{"kind": str, "channel": str, "title": str, "body": str, "image_url": str|null, '
        '"meta": {} }]}. At most 3 items. Never include invented facts, prices, or promises.\n\n'
        + knowledge.voice_context() + "\n\n" + knowledge.agent_prompt(pb.lead)
    )
    user = f"Brief:\n{state['brief']}\n\nEvent payload:\n{json.dumps(state['payload'], default=str)}"
    res = await get_llm().json(system, user)
    items = res.get("items", []) if isinstance(res, dict) else res
    clean = []
    for it in items[:3]:
        kind = it.get("kind") if it.get("kind") in pb.allowed_kinds else pb.allowed_kinds[0]
        channel = it.get("channel") if it.get("channel") in CHANNELS else "none"
        body = str(it.get("body", "")).strip()
        if not body:
            continue
        meta = dict(it.get("meta") or {})
        if it.get("image_url"):
            meta["image_url"] = it["image_url"]
        # reply targets come from the event, never from the model
        for k in ("comment_id", "review_id", "recipient_id", "platform"):
            if k in state["payload"]:
                meta[k] = state["payload"][k]
        if "rating" in state["payload"]:
            meta["rating"] = state["payload"]["rating"]
        clean.append({"kind": kind, "channel": channel, "title": str(it.get("title", ""))[:200], "body": body, "meta": meta})
    return {"drafts": clean}


async def gate_and_route(state: State) -> State:
    s = get_settings()
    ids: list[str] = []
    pb = state["playbook"]
    for d in state.get("drafts", []):
        # Budget gate covers ad/tool spend the owner must authorise; drafting cost is tracked but not gated.
        ad_spend = int(d["meta"].get("amount_cents", 0) or 0) if d["kind"] == "budget_change" else 0
        cost = s.llm_cost_cents_per_item + ad_spend
        async with session() as db:
            res = await gates.evaluate(db, kind=d["kind"], text=f"{d['title']}\n{d['body']}", cost_cents=ad_spend)
            status = res.status
            external = None
            # Internal reports (no channel) that pass the gates are simply recorded.
            if d["channel"] == "none" and status == ItemStatus.scheduled:
                status, external = ItemStatus.published, "internal"
            # Replies and anything addressed to a person never auto-ship without owner sign-off.
            if d["kind"] in ("dm_reply", "reply") and status == ItemStatus.scheduled:
                status = ItemStatus.needs_ok
                res.findings.append(gates.Finding("policy", "owner", "Direct replies are reviewed by the owner"))
            item = Item(
                event_id=state["event_id"], kind=d["kind"], channel=d["channel"], department=pb.lead,
                title=d["title"], body=d["body"], meta=d["meta"], status=status.value,
                flags=[f.as_dict() for f in res.findings], voice_score=res.voice_score,
                cost_cents=cost, external_id=external,
                scheduled_for=datetime.now(timezone.utc) if status == ItemStatus.scheduled else None,
            )
            db.add(item)
            await db.flush()
            await log(db, f"agent:{pb.lead}", "item_routed", item.id, {"status": status.value, "flags": item.flags})
            ids.append(item.id)
    return {"item_ids": ids}


def build_graph():
    g = StateGraph(State)
    for name, fn in [("collect", collect), ("score", score), ("brief", brief), ("draft", draft), ("route", gate_and_route)]:
        g.add_node(name, fn)
    g.add_edge(START, "collect")
    g.add_edge("collect", "score")
    g.add_edge("score", "brief")
    g.add_edge("brief", "draft")
    g.add_edge("draft", "route")
    g.add_edge("route", END)
    return g.compile()


_graph = None


async def process_event(event_id: str) -> list[str]:
    """Run one event through the orchestrator. Safe to call repeatedly; failures are recorded on the event."""
    global _graph
    if _graph is None:
        _graph = build_graph()
    try:
        out = await _graph.ainvoke({"event_id": event_id})
        async with session() as db:
            ev = await db.get(Event, event_id)
            ev.status = EventStatus.done.value
        return out.get("item_ids", [])
    except Exception as e:  # noqa: BLE001
        logger.exception("event %s failed", event_id)
        async with session() as db:
            ev = await db.get(Event, event_id)
            if ev:
                ev.status = EventStatus.failed.value
                ev.error = str(e)[:2000]
            await log(db, "system", "event_failed", detail={"event": event_id, "error": str(e)[:500]})
        return []
