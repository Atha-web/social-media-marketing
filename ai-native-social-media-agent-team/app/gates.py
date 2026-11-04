"""The two gates every item must pass, plus the routing decision.

Voice gate : deterministic rules + LLM judgement against owner/brand-voice.md.
Budget gate: month-to-date spend + this item's cost vs owner/budget-cap.md.
Promise check: prices, guarantees, results, availability -> always needs the owner.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from . import knowledge
from .config import get_settings
from .llm import get_llm
from .models import ItemStatus, Spend

# Item kinds that always need the owner regardless of gate results.
ALWAYS_OWNER_KINDS = {"budget_change", "site_change", "review_reply"}

PROMISE_PATTERNS = [
    (r"[$€£]\s?\d", "mentions a price"),
    (r"\b\d{1,3}\s?%\s?(off|discount)", "mentions a discount"),
    (r"\b(free|complimentary)\b", "offers something free"),
    (r"\bguarantee[sd]?\b|\bmoney[- ]back\b|\brisk[- ]free\b", "guarantee"),
    (r"\b(results?|cure[sd]?|heals?|permanent(ly)?|100%)\b", "results claim"),
    (r"\b(in stock|available (now|today|tomorrow)|limited spots?|only \d+ left|book(ed)? out|open (today|now))\b", "availability claim"),
    (r"\b(refund|warranty|deadline|ends (today|tonight|soon))\b", "commitment or deadline"),
]

FEAR_PATTERNS = r"\b(regret|before it'?s too late|you'?ll lose|don'?t miss out|warning|dangerous|ruin(ed|s)?)\b"
MEDICAL_PATTERNS = r"\b(cures?|treats?|heals?|diagnos\w+|clinically proven|dermatologist[- ]proven|prescription)\b"


@dataclass
class Finding:
    gate: str  # voice | budget | promise | policy
    severity: str  # block | owner
    message: str

    def as_dict(self) -> dict:
        return {"gate": self.gate, "severity": self.severity, "message": self.message}


@dataclass
class GateResult:
    status: ItemStatus
    findings: list[Finding] = field(default_factory=list)
    voice_score: int | None = None


def find_promises(text: str) -> list[Finding]:
    out = []
    for pat, label in PROMISE_PATTERNS:
        if re.search(pat, text, re.I):
            out.append(Finding("promise", "owner", f"Reads like a promise: {label}"))
    return out


def rule_voice_findings(text: str) -> list[Finding]:
    out = []
    caps = re.findall(r"\b[A-Z]{4,}\b", text)
    if len(caps) >= 2:
        out.append(Finding("voice", "block", f"ALL-CAPS hype ({', '.join(caps[:3])})"))
    if re.search(FEAR_PATTERNS, text, re.I):
        out.append(Finding("voice", "block", "Fear-based hook"))
    if re.search(MEDICAL_PATTERNS, text, re.I):
        out.append(Finding("voice", "block", "Medical claim"))
    if text.count("!") >= 3:
        out.append(Finding("voice", "block", "Excessive exclamation marks"))
    return out


async def month_spend_cents(db: AsyncSession) -> int:
    now = datetime.now(timezone.utc)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    r = await db.execute(select(func.coalesce(func.sum(Spend.cents), 0)).where(Spend.ts >= start))
    return int(r.scalar_one())


async def budget_findings(db: AsyncSession, cost_cents: int) -> list[Finding]:
    if cost_cents <= 0:
        return []
    cap = knowledge.budget_cap_cents()
    if cap <= 0:
        return [Finding("budget", "owner", "No budget cap set in owner/budget-cap.md; spend needs approval")]
    spent = await month_spend_cents(db)
    if spent + cost_cents > cap:
        return [Finding("budget", "owner", f"Would exceed monthly cap ({(spent + cost_cents) / 100:.2f} > {cap / 100:.2f})")]
    return []


async def llm_voice_check(text: str) -> tuple[int, list[Finding]]:
    system = (
        "You are the brand voice gate. Judge the text strictly against the owner's brand voice and positioning. "
        'Return {"score": 0-100, "issues": [short strings]}. Score below 70 means off-brand.\n\n'
        + knowledge.voice_context()
    )
    res = await get_llm().json(system, f"Text to judge:\n{text}")
    score = int(res.get("score", 0))
    issues = [str(i) for i in res.get("issues", [])]
    findings = []
    if score < 70:
        findings = [Finding("voice", "block", f"Off-brand (score {score}): " + "; ".join(issues)[:300])]
    return score, findings


async def evaluate(db: AsyncSession, *, kind: str, text: str, cost_cents: int, use_llm: bool = True) -> GateResult:
    findings = rule_voice_findings(text)
    score: int | None = None
    if use_llm and not any(f.severity == "block" for f in findings):
        score, llm_findings = await llm_voice_check(text)
        findings += llm_findings
    findings += find_promises(text)
    findings += await budget_findings(db, cost_cents)
    if kind in ALWAYS_OWNER_KINDS:
        findings.append(Finding("policy", "owner", f"'{kind}' always needs the owner"))

    if any(f.severity == "block" for f in findings):
        status = ItemStatus.voice_review
    elif findings:
        status = ItemStatus.needs_ok
    elif get_settings().auto_ship_routine:
        status = ItemStatus.scheduled
    else:
        status = ItemStatus.needs_ok
    return GateResult(status, findings, score)
