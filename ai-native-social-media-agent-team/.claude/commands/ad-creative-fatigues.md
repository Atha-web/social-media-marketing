---
description: Interrupt playbook - Ad creative fatigues
argument-hint: <event details>
---
Event: $ARGUMENTS
Playbook: **Ad creative fatigues**

Route through the `orchestrator` agent. Steps:
1. results-roi: confirm CTR/frequency decline.
2. creative-studio: 3 fresh variants.
3. content-engine: new hooks from the hook bank.
4. Any budget change goes to the owner queue.

Finish by applying the voice gate and budget gate, writing items needing approval to `queue/needs-your-ok.md`, and logging to `logs/results.md`. Do not publish or spend.
