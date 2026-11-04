# AI Native Social Media Agent Team

A Claude Code project: orchestrator + 8 departments + Brand OS + owner approval.

## Quick start
```
cd ai-native-social-media-agent-team
claude
```
In Claude Code: `/agents` lists agents. Run a playbook, e.g. `/one-star-review-lands Google review, 1 star, late delivery`.

## Structure
- `.claude/agents` - 9 agent files; `.claude/commands` - 8 playbooks
- `brand-os/` - brand-brain, content, conversation, creative, reporting, reputation, signals-seo, social
- `owner/` - brand voice, approval bar, budget cap, positioning
- `queue/` - needs-your-ok.md, voice-review.md
- `logs/results.md`, `TOOLS.md`

## Status
Rules, agents, commands, folders: ready. Brand OS and owner files: templates, fill them in. Tool connections: not configured (see TOOLS.md).

---
# Production system

FastAPI + LangGraph + Postgres. Dashboard at `/` (queue, voice review, events, results, audit).

## Run locally
```
python -m venv .venv && .venv/Scripts/pip install -e ".[dev]"   # Linux/macOS: .venv/bin/pip
cp .env.example .env            # set ANTHROPIC_API_KEY, OWNER_PASSWORD, SECRET_KEY
.venv/Scripts/python -m pytest
.venv/Scripts/uvicorn app.main:app --reload
```
Defaults to SQLite and `DRY_RUN=true` (no external writes). `docker compose up` runs it with Postgres.

## Deploy (Railway or Fly)
Single replica (the scheduler runs in-process). Set the env vars from `.env.example`, add Postgres, deploy the Dockerfile (`railway.json` / `fly.toml` included). Health check: `/healthz`.
The app refuses to start with `DRY_RUN=false` unless `SECRET_KEY` and `OWNER_PASSWORD` are set.

## Go-live checklist
1. Fill `owner/*` and `brand-os/*` (agents read them on every run; redeploy to update).
2. Set a real budget cap in `owner/budget-cap.md` (cap 0 means all ad spend needs approval).
3. Run with `DRY_RUN=true`, trigger playbooks from `/events`, review the queue.
4. Register the Meta webhook at `/webhooks/meta` (subscribe to `messages`), set `META_VERIFY_TOKEN`/`META_APP_SECRET`.
5. Verify the Metricool payload in `app/integrations/metricool.py` against your plan's API docs.
6. Set `DRY_RUN=false`. Consider `AUTO_SHIP_ROUTINE=false` for the first weeks.

## How the rules are enforced (code, not prompts)
- `app/publisher.py` is the only writer to platforms; it rejects anything not approved or gate-cleared.
- `app/gates.py`: voice rules + LLM voice score, promise detection, budget cap; review replies, budget and site changes always go to the owner. Direct replies/DMs are always owner-reviewed.
- Reply targets (comment/review/recipient IDs) come from the event, never the model.
- Items are claimed (`publishing`) before sending so a crash cannot double-post.
