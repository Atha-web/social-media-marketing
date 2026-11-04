---
description: Interrupt playbook - Ranking drops a page
argument-hint: <event details>
---
Event: $ARGUMENTS
Playbook: **Ranking drops a page**

Route through the `orchestrator` agent. Steps:
1. search-visibility: diagnose (competitor, content decay, technical).
2. content-engine: refresh brief.
3. Recommend fixes; queue any site change for owner approval.

Finish by applying the voice gate and budget gate, writing items needing approval to `queue/needs-your-ok.md`, and logging to `logs/results.md`. Do not publish or spend.
