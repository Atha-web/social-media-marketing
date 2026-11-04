---
description: Interrupt playbook - Competitor drops a promo
argument-hint: <event details>
---
Event: $ARGUMENTS
Playbook: **Competitor drops a promo**

Route through the `orchestrator` agent. Steps:
1. market-radar: summarise the promo and likely impact.
2. content-engine: draft a response fitting our positioning (no price wars unless owner approves).
3. Flag any price/offer as NEEDS-OWNER-OK.

Finish by applying the voice gate and budget gate, writing items needing approval to `queue/needs-your-ok.md`, and logging to `logs/results.md`. Do not publish or spend.
