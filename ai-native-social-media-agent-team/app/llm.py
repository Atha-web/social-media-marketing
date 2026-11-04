from __future__ import annotations

import json
import re
from typing import Any, Protocol

from .config import get_settings


class LLM(Protocol):
    async def json(self, system: str, user: str) -> Any: ...


def parse_json(text: str) -> Any:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=-1)
        if start < 0:
            raise
        end = max(text.rfind("}"), text.rfind("]"))
        return json.loads(text[start : end + 1])


class AnthropicLLM:
    def __init__(self) -> None:
        from anthropic import AsyncAnthropic

        s = get_settings()
        if not s.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set")
        self.client = AsyncAnthropic(api_key=s.anthropic_api_key)
        self.model = s.llm_model
        self.max_tokens = s.llm_max_tokens

    async def json(self, system: str, user: str) -> Any:
        resp = await self.client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system + "\n\nRespond with valid JSON only, no prose.",
            messages=[{"role": "user", "content": user}],
        )
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        return parse_json(text)


_llm: LLM | None = None


def get_llm() -> LLM:
    global _llm
    if _llm is None:
        _llm = AnthropicLLM()
    return _llm


def set_llm(llm: LLM | None) -> None:
    """Tests inject a fake here."""
    global _llm
    _llm = llm
