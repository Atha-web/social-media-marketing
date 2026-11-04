# AI Native Social Media Agent Team

One orchestrator, eight departments, one shared knowledge base (`brand-os/`), one owner who approves.

## Core rule
Every event enters the **orchestrator** first. **Nothing publishes on its own.**

## Loop
Signals -> Orchestrator (Collect, Score, Brief, Draft, Schedule, Approve) -> Distribution -> Results & ROI -> back to Signals.

## Gates (every item passes both)
1. **Voice gate** - check against `owner/brand-voice.md` and `owner/positioning.md`.
2. **Budget gate** - check against `owner/budget-cap.md`.

## Routing
- Routine content ships end to end once both gates pass.
- Budget changes, edge cases, and anything that reads like a promise (prices, guarantees, results, availability) go to `queue/needs-your-ok.md` for **Hold** or **Approve**.
- Items failing the voice gate go to `queue/voice-review.md`.

## Departments (agents)
search-visibility, market-radar, content-engine, creative-studio, publishing-social, reviews-reputation, leads-conversations, results-roi.

## Interrupt playbooks (slash commands)
/search-demand-spikes, /competitor-drops-a-promo, /one-star-review-lands, /content-calendar-looks-thin, /a-post-goes-viral, /ranking-drops-a-page, /ad-creative-fatigues, /dm-lead-at-11pm

## Safety rails
Never publish, post, send, or spend without an approved item in `queue/needs-your-ok.md`. Log every outcome to `logs/results.md`.
