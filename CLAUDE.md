# MatchPoint — Agentic Mentorship Platform

## What this is
A multi-agent mentorship platform for a ~40-person engineering scholar cohort (Clark Scholars / CSP at Penn State). It matches mentors with mentees, generates personalized first-meeting agendas, nudges inactive pairs, and gives the program coordinator a dashboard. Built by Michael Mensah as a portfolio project targeting AI engineering roles; the architecture should demonstrate real agentic patterns (orchestration, tool calling, memory, evaluation), not a single prompt in a loop.

## Non-negotiable outcomes
1. **Agentic architecture with tool calling** — an orchestrator agent that plans and calls discrete tools. Not one mega-prompt.
2. **Evaluation harness** — a hand-labelable eval set for match quality with a runnable script that reports metrics. This must exist even in v1.
3. **Boring, provable infra** — FastAPI + PostgreSQL + Docker + GitHub Actions CI. Deployable on a free tier (Render/Railway/Fly).
4. **Privacy-safe by default** — opt-in only, minimal PII (name, school email, interests), no sensitive categories stored, easy account deletion.

## Stack (do not substitute)
- **Backend:** Python 3.11+, FastAPI, SQLAlchemy 2.0, Pydantic v2, PostgreSQL (SQLite fallback for local dev)
- **LLM:** Anthropic API (claude-sonnet-4-6) via the official `anthropic` SDK. All LLM calls behind a single `llm/client.py` wrapper so the model is swappable. API key from env var `ANTHROPIC_API_KEY`, never committed.
- **Frontend:** Next.js 14 (App Router) + TypeScript + Tailwind. Keep it minimal: intake form, coordinator dashboard, pair detail view.
- **Auth:** Magic-link email auth OR a simple invite-code system for v1 (coordinator generates codes). Do NOT build full OAuth in v1.
- **Email:** Resend or SMTP via env config; abstract behind `notify/` so Slack can be added later.
- **CI:** GitHub Actions — lint (ruff), typecheck (mypy loose mode), pytest, frontend build.
- **Container:** Single docker-compose for local (api + db + web).

## Data model (v1)
- `users`: id, role (mentor|mentee|coordinator), name, email, invite_code_used, created_at, active
- `profiles`: user_id FK, interests (text[]), goals (text), availability (jsonb), major, year, bio
- `pairs`: id, mentor_id, mentee_id, status (proposed|accepted|active|stale|ended), match_rationale (text), created_at
- `interactions`: id, pair_id, type (agenda_sent|nudge_sent|checkin_logged), payload (jsonb), created_at
- `agent_runs`: id, agent (matcher|agenda|nudge), input (jsonb), output (jsonb), tokens, latency_ms, created_at  ← keep this; it powers the metrics story
- `eval_labels`: id, mentor_id, mentee_id, label (good|bad), labeler, notes, created_at

## Agent architecture
One orchestrator (`agents/orchestrator.py`) that dispatches to three specialist agents, each with explicit tool definitions:

1. **Matcher agent** — tools: `get_unmatched_users()`, `get_profile(user_id)`, `propose_pair(mentor_id, mentee_id, rationale)`. Strategy: generate candidate pairings from profile overlap, have the LLM score/rank with structured JSON output (score 1-10 + rationale), propose top pairs. Deterministic pre-filter (availability overlap) BEFORE the LLM to keep token cost sane.
2. **Agenda agent** — tools: `get_pair_context(pair_id)`, `send_email(to, subject, body)`. Generates a personalized first-meeting agenda from both profiles; grounded in mentee's stated goals, never invented facts.
3. **Nudge agent** — tools: `get_stale_pairs(days=30)`, `get_interaction_history(pair_id)`, `send_email(...)`. Runs on a schedule (simple cron endpoint hit by GitHub Actions scheduled workflow or Render cron); drafts a check-in prompt referencing the pair's actual history.

Rules:
- Every agent run is logged to `agent_runs` with tokens + latency.
- All LLM outputs that feed the DB must be structured (JSON mode / tool result), validated with Pydantic before persistence.
- Agents never email anyone without a `dry_run=false` flag; default is dry run. Coordinator approves proposed matches in the dashboard before agendas go out.

## Evaluation harness (this is the differentiator — do not skip)
- `evals/match_eval.py`: loads `eval_labels`, runs the matcher's scoring function over labeled pairs, reports precision@k, accuracy vs labels, and score distribution. Output a markdown report to `evals/reports/`.
- Seed script generates 25 synthetic mentor + 25 synthetic mentee profiles so the eval runs before real users exist. Michael will hand-label ~50 synthetic pairings to bootstrap `eval_labels`.
- `evals/agenda_eval.py` (v1-lite): rubric-based LLM-as-judge scoring agenda outputs on grounding (no invented facts), specificity, and tone; flag regressions in CI as a non-blocking job.

## API surface (v1)
- POST `/auth/invite` (coordinator), POST `/auth/redeem`
- POST `/profiles` , GET `/profiles/me`
- POST `/agents/match/run` (coordinator; returns proposed pairs, dry-run default)
- POST `/pairs/{id}/approve` → triggers agenda agent
- POST `/agents/nudge/run` (cron)
- GET `/dashboard/summary` (counts: matched, active, stale, agent run stats)

## Frontend pages (keep minimal)
- `/join` — invite code + intake form (interests as tag input, goals, availability grid)
- `/dashboard` — coordinator: unmatched users, proposed pairs w/ rationale + approve button, stale pairs, agent run stats
- `/pair/[id]` — pair detail: rationale, interaction timeline

## Repo layout
```
matchpoint/
  api/            # FastAPI app
    agents/       # orchestrator + matcher/agenda/nudge
    llm/          # anthropic client wrapper
    notify/       # email abstraction
    models.py routes/ db.py
  web/            # Next.js app
  evals/          # harness + seed data + reports
  .github/workflows/ci.yml
  docker-compose.yml
  README.md
```

## README requirements (recruiters read this, treat it as a deliverable)
- One-paragraph pitch + architecture diagram (mermaid is fine)
- "Agentic design" section: orchestrator, tools, why structured outputs
- "Evaluation" section with the latest metrics table from the eval report
- Local quickstart (docker-compose up), env var table
- Screenshot or GIF of the dashboard

## Build order (commit at each checkpoint, even in one session)
1. Scaffold: repo layout, docker-compose, FastAPI hello + Next.js hello, CI green
2. Data model + migrations + invite auth + intake form end-to-end
3. Matcher agent + seed data + `match_eval.py` running with metrics output
4. Coordinator dashboard + approve flow + agenda agent (dry run)
5. Email delivery + nudge agent + cron workflow
6. README, eval report committed, deploy

## Guardrails
- No real student data in the repo, ever. Seed data is synthetic.
- Dry-run defaults on anything that sends email.
- Keep dependencies lean; no LangChain — direct Anthropic SDK tool use only (interview talking point: "I built the agent loop myself").
- Every metric claimed in the README must be reproducible by a script in `evals/`.
