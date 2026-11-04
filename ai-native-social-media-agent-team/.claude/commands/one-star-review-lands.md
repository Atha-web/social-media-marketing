---
description: Interrupt playbook - One-star review lands
argument-hint: <event details>
---
Event: $ARGUMENTS
Playbook: **One-star review lands**

Route through the `orchestrator` agent. Steps:
1. reviews-reputation: classify the issue and draft a calm, owned reply.
2. leads-conversations: draft a private follow-up if contact info exists.
3. Always queue for owner approval before replying.

Finish by applying the voice gate and budget gate, writing items needing approval to `queue/needs-your-ok.md`, and logging to `logs/results.md`. Do not publish or spend.
