"""Loads the owner files, Brand OS and agent prompts from disk so agents always read the latest version."""
from __future__ import annotations

import re
from pathlib import Path

from .config import get_settings


def _read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""


def owner_file(name: str) -> str:
    return _read(get_settings().knowledge_dir / "owner" / name)


def brand_os(max_chars: int = 12000) -> str:
    base = get_settings().knowledge_dir / "brand-os"
    parts: list[str] = []
    for p in sorted(base.rglob("*.md")):
        parts.append(f"### {p.relative_to(base).as_posix()}\n{_read(p).strip()}")
    return "\n\n".join(parts)[:max_chars]


def agent_prompt(name: str) -> str:
    raw = _read(get_settings().knowledge_dir / ".claude" / "agents" / f"{name}.md")
    return re.sub(r"\A---.*?---\s*", "", raw, flags=re.S).strip()


def budget_cap_cents() -> int:
    """Parses 'Monthly ad/tool spend cap: $1,500' from owner/budget-cap.md. Unset or 0 means every spend needs approval."""
    m = re.search(r"cap:\s*\$?\s*([\d,]+(?:\.\d+)?)", owner_file("budget-cap.md"), re.I)
    if not m:
        return 0
    return int(round(float(m.group(1).replace(",", "")) * 100))


def voice_context() -> str:
    return (
        "## Brand voice\n" + owner_file("brand-voice.md")
        + "\n## Positioning\n" + owner_file("positioning.md")
        + "\n## Approval bar\n" + owner_file("approval-bar.md")
    )
