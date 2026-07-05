# MatchPoint

MatchPoint is a multi-agent mentorship platform for a ~40-person engineering
scholars cohort. A matcher agent proposes mentor/mentee pairs from profile
overlap and an LLM compatibility score, an agenda agent drafts a grounded
first-meeting agenda once a coordinator approves a match, and a nudge agent
checks in on pairs that have gone quiet — each logging its tool calls,
tokens, and latency so match quality can be measured, not just asserted.
It's a portfolio project built to demonstrate real agentic patterns
(orchestration, tool calling, structured outputs, evaluation) on boring,
provable infrastructure: FastAPI, PostgreSQL, Docker, and GitHub Actions CI.

## Architecture

```mermaid
flowchart TB
    subgraph Frontend [Next.js]
        Join["/join — invite + intake"]
        Dash["/dashboard — coordinator"]
        Detail["/pair/[id] — rationale + timeline"]
    end

    subgraph API [FastAPI]
        Routes["routes/ — auth, profiles, agents, pairs, dashboard"]
        Orchestrator["agents/orchestrator.py"]
        Matcher["Matcher Agent"]
        Agenda["Agenda Agent"]
        Nudge["Nudge Agent"]
        Notify["notify/ — email abstraction"]
        DB[(PostgreSQL)]
    end

    Claude["Anthropic API"]
    Provider["Resend / SMTP"]
    Cron["GitHub Actions nudge-cron.yml"]

    Join --> Routes
    Dash --> Routes
    Detail --> Routes

    Routes --> Orchestrator
    Orchestrator --> Matcher
    Orchestrator --> Agenda
    Orchestrator --> Nudge

    Matcher --> Claude
    Agenda --> Claude
    Nudge --> Claude

    Agenda --> Notify
    Nudge --> Notify
    Notify --> Provider

    Matcher --> DB
    Agenda --> DB
    Nudge --> DB
    Routes --> DB

    Cron -->|POST /agents/nudge/run| Routes
```

## Agentic design

A single orchestrator (`api/agents/orchestrator.py`) is the only thing
routes call into — it dispatches to three specialist agents, each of which
owns its own prompt, tool functions, and LLM calls. Adding a fourth agent
means adding one dispatch function, not touching route handlers.

| Agent | Tools | What it does |
|---|---|---|
| **Matcher** (`agents/matcher.py`) | `get_unmatched_users`, `get_profile`, `propose_pair` | Deterministically prefilters mentor/mentee candidates by availability overlap (keeps token cost sane), sends the survivors to the LLM in batches for a 1-10 compatibility score + rationale, then greedily assigns the best non-conflicting pairing. |
| **Agenda** (`agents/agenda.py`) | `get_pair_context`, `send_email` | Once a coordinator approves a proposed pair, drafts a first-meeting agenda (opening, talking points, action items) grounded only in both profiles and the mentee's stated goals. |
| **Nudge** (`agents/nudge.py`) | `get_stale_pairs`, `get_interaction_history`, `send_email` | Runs on a schedule, finds pairs with no logged activity in 30 days, and drafts a check-in referencing their actual history — never invented meetings. |

**Why structured outputs.** Every LLM call that feeds the database asks for
JSON only and validates the response against a Pydantic model
(`MatchScore`, `Agenda`, `NudgeDraft`) before anything is persisted. A
free-text agenda or a scoring rationale that can't be parsed and typed is a
liability, not a feature, once a coordinator dashboard depends on the shape
of the output.

**Why dry-run by default.** Every agent that can email someone takes a
`dry_run` flag that defaults to `True`. Coordinators explicitly opt into
sending — via the dashboard's Approve button, or `dry_run: false` on the
API — nothing goes out automatically. See the Guardrails in `CLAUDE.md`.

**Observability.** Every agent run (matcher batch, agenda draft, nudge
draft) writes a row to `agent_runs` with its input, output, token count, and
latency. That table is what the dashboard's "Recent agent runs" panel reads
and what makes the tokens/latency numbers in this README's evaluation
section reproducible rather than anecdotal.

## Evaluation

`evals/match_eval.py` is the harness: it loads hand-labeled mentor/mentee
pairs from `eval_labels`, runs the matcher's real scoring function
(`score_candidates` — the same code path production matching uses, not a
separate eval-only implementation) against them, and reports accuracy
against the labels, precision@{5,10,20}, and the score distribution. It
writes `evals/reports/match_eval_latest.md` so every number here is
reproducible by re-running one script.

Reproduce it:

```bash
cd api && python -m evals.seed_synthetic          # 25 synthetic mentors + 25 mentees
python -m evals.label_pairs --labeler "your name"  # hand-label ~50 pairs (interactive CLI)
python -m evals.match_eval                         # scores them, writes the report
```

> **⚠️ Illustrative example — not yet run on real data.** The table below
> shows the *shape* of a `match_eval.py` report, with placeholder numbers,
> so this section isn't blank while hand-labeling is in progress
> (`evals/label_pairs.py` deliberately never consults the LLM, so labels
> stay an independent signal). It is replaced with the real
> `evals/reports/match_eval_latest.md` — committed, not hand-edited — the
> first time the three commands above are run to completion.

<!-- BEGIN MATCH_EVAL_REPORT -->
*Example shape only — replace by running the harness:*

Labeled pairs scored: 30
Accuracy (score ≥ 6 predicts "good"): 80%

| k | precision |
|---|---|
| 5 | 100% |
| 10 | 90% |
| 20 | 75% |

| score | good | bad |
|---|---|---|
| 1-3 | 0 | 5 |
| 4-6 | 3 | 3 |
| 7-8 | 8 | 2 |
| 9-10 | 9 | 0 |
<!-- END MATCH_EVAL_REPORT -->

## Local quickstart

```bash
git clone <this repo> && cd matchpoint
cp api/.env.example api/.env   # fill in ANTHROPIC_API_KEY at minimum
docker-compose up --build
```

- API: http://localhost:8000 (docs at `/docs`, health at `/health`)
- Web: http://localhost:3000
- Postgres: `localhost:5432` (`matchpoint` / `matchpoint`)

The API container runs `alembic upgrade head` on boot, so the schema is
ready immediately. Bootstrap the first coordinator (coordinators are
normally created by another coordinator's invite code, so the very first
one needs a script):

```bash
docker-compose exec api python -m scripts.seed_coordinator "Your Name" you@example.com
```

That prints a bearer token — paste it into `/dashboard` to sign in as
coordinator.

### Environment variables

| Variable | Required | Default | Notes |
|---|---|---|---|
| `ANTHROPIC_API_KEY` | Yes | — | Powers all three agents |
| `ANTHROPIC_MODEL` | No | `claude-sonnet-4-6` | Swap models without touching code |
| `DATABASE_URL` | No | `sqlite:///./matchpoint.db` locally, set by docker-compose otherwise | Postgres in docker-compose/prod |
| `RESEND_API_KEY` | No | unset | If set, `notify/` sends via Resend |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USERNAME` / `SMTP_PASSWORD` | No | unset | If set (and no Resend key), `notify/` sends via SMTP |
| `EMAIL_FROM` | No | `MatchPoint <no-reply@matchpoint.dev>` | From address for outbound email |
| `CRON_SECRET` | No (yes for the scheduled nudge workflow) | unset | Shared secret the `nudge-cron.yml` GitHub Action sends as `X-Cron-Secret` |
| `NEXT_PUBLIC_API_URL` (web) | No | `http://localhost:8000` | Baked into the frontend at build time |

With neither `RESEND_API_KEY` nor `SMTP_HOST` set, `notify/` just logs the
would-be send — the safe default for local dev and CI.

## Dashboard

![Coordinator dashboard](docs/screenshots/dashboard.png)

## Deployment

`render.yaml` is a [Render Blueprint](https://render.com/docs/blueprint-spec)
that provisions a free-tier Postgres instance plus the API and web services
as Docker services. To deploy:

1. Connect this repo to Render and create a Blueprint from `render.yaml`.
2. Fill in the secret env vars Render can't read from git
   (`ANTHROPIC_API_KEY`, `CRON_SECRET`, and optionally `RESEND_API_KEY`) in
   the dashboard for `matchpoint-api`.
3. Add `MATCHPOINT_API_URL` (the deployed API's URL) and `CRON_SECRET` as
   **GitHub Actions repo secrets** so `.github/workflows/nudge-cron.yml` can
   hit `/agents/nudge/run` daily. The nudge schedule is a GitHub Actions
   cron, not a Render cron job, so it isn't declared in `render.yaml`.

Note: `NEXT_PUBLIC_API_URL` is inlined into the Next.js build at build
time, not read at runtime — if the API's URL ever changes, trigger a manual
redeploy of `matchpoint-web` afterwards so the new value gets baked in.
Railway or Fly work the same way with their own equivalent of a Blueprint;
the Dockerfiles in `api/` and `web/` are platform-agnostic.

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
  .github/workflows/   # CI + scheduled nudge cron
  docker-compose.yml
  render.yaml
```
