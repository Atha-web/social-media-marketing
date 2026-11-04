---
description: Interrupt playbook - Search demand spikes
argument-hint: <event details>
---
Event: $ARGUMENTS
Playbook: **Search demand spikes**

Route through the `orchestrator` agent. Steps:
1. search-visibility: confirm spike (query, size, source).
2. content-engine: brief a fast piece/post matching the demand.
3. creative-studio: asset spec.
4. publishing-social: proposed schedule.
5. results-roi: set a check-back metric.

Finish by applying the voice gate and budget gate, writing items needing approval to `queue/needs-your-ok.md`, and logging to `logs/results.md`. Do not publish or spend.
