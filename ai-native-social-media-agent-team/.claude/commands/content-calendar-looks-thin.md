---
description: Interrupt playbook - Content calendar looks thin
argument-hint: <event details>
---
Event: $ARGUMENTS
Playbook: **Content calendar looks thin**

Route through the `orchestrator` agent. Steps:
1. content-engine: audit the next 14 days and list gaps.
2. search-visibility: supply top keyword opportunities.
3. content-engine + creative-studio: draft fills.
4. publishing-social: proposed schedule.

Finish by applying the voice gate and budget gate, writing items needing approval to `queue/needs-your-ok.md`, and logging to `logs/results.md`. Do not publish or spend.
