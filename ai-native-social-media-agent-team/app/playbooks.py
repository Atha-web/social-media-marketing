"""Interrupt playbooks. Mirrors .claude/commands/*.md so the same logic runs in production."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Playbook:
    type: str
    title: str
    lead: str  # lead department agent
    support: tuple[str, ...]
    steps: str
    priority: int  # 1 (urgent) .. 4 (low)
    allowed_kinds: tuple[str, ...]


PLAYBOOKS: dict[str, Playbook] = {p.type: p for p in [
    Playbook("search_demand_spike", "Search demand spikes", "search-visibility",
             ("content-engine", "creative-studio", "publishing-social"),
             "Confirm the spike, brief a fast piece matching the demand, draft the post(s) and an asset spec.",
             2, ("post", "report")),
    Playbook("competitor_promo", "Competitor drops a promo", "market-radar",
             ("content-engine",),
             "Summarise the promo and impact. Draft a response fitting our positioning; avoid price wars. Flag any price/offer.",
             2, ("post", "report")),
    Playbook("one_star_review", "One-star review lands", "reviews-reputation",
             ("leads-conversations",),
             "Classify the issue and draft a calm, owned public reply. Never admit liability or promise refunds.",
             1, ("review_reply",)),
    Playbook("calendar_thin", "Content calendar looks thin", "content-engine",
             ("search-visibility", "creative-studio", "publishing-social"),
             "Fill the gaps in the next two weeks with on-brand posts using keyword opportunities and the hook bank.",
             3, ("post",)),
    Playbook("post_viral", "A post goes viral", "results-roi",
             ("content-engine", "leads-conversations", "reviews-reputation"),
             "Confirm the metrics, draft follow-up posts that ride the moment, and note surge-handling steps.",
             2, ("post", "report")),
    Playbook("ranking_drop", "Ranking drops a page", "search-visibility",
             ("content-engine",),
             "Diagnose the drop and propose a refresh. Any site change is kind 'site_change' for the owner.",
             2, ("site_change", "post", "report")),
    Playbook("ad_fatigue", "Ad creative fatigues", "creative-studio",
             ("results-roi", "content-engine"),
             "Propose three fresh creative variants with new hooks. Any budget change is kind 'budget_change'.",
             3, ("post", "budget_change", "report")),
    Playbook("dm_lead", "DM or lead at 11pm", "leads-conversations",
             (),
             "Qualify the lead and draft a reply. Do not promise price, availability or results.",
             1, ("dm_reply", "report")),
]}

CHANNELS = ("instagram", "facebook", "gbp", "none")
