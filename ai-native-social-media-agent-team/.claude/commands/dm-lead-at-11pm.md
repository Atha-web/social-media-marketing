---
description: Interrupt playbook - DM or lead at 11pm
argument-hint: <event details>
---
Event: $ARGUMENTS
Playbook: **DM or lead at 11pm**

Route through the `orchestrator` agent. Steps:
1. leads-conversations: qualify and draft a reply.
2. Routine questions: reply from approved templates. Anything about price, availability or results: queue for owner.
3. Prepare the CRM record.

Finish by applying the voice gate and budget gate, writing items needing approval to `queue/needs-your-ok.md`, and logging to `logs/results.md`. Do not publish or spend.
