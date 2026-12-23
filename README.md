# MatchPoint

[![CI](https://github.com/mightym215/matchpoint/actions/workflows/ci.yml/badge.svg)](https://github.com/mightym215/matchpoint/actions/workflows/ci.yml)

**Three AI agents that run a mentorship program, with a person approving every match and every email.**

Matching mentors and students by hand is slow, and pairs go quiet without anyone noticing. MatchPoint is built for a scholars program of about 40 people:

- **The matcher** scores every pair whose schedules overlap and explains each match it proposes
- **The agenda agent** plans a first meeting from both people's goals, once a coordinator approves the pair
- **The nudge agent** spots pairs that have gone quiet and drafts a check in

Every run is saved with what the agent saw, what it answered, and what it cost, so you can see why a pair was chosen. It runs on FastAPI, PostgreSQL, Next.js, and Docker, with no agent framework.

![Coordinator dashboard with counts for each stage and a list of proposed pairs, each with a reason and an Approve button](docs/screenshots/dashboard.png)

## When things go wrong

| What fails | What happens |
|---|---|
| The model returns a broken draft | That pair is skipped and logged. Everyone else's drafts are already saved. |
| A draft has links, markup, or nothing in it | It never reaches the queue |
| Two people click send on the same check in | Only one goes out |
| The agenda draft isn't usable | The match stays unapproved, nothing is sent, and the coordinator can try again |

[Turncoat](https://github.com/mightym215/turncoat) found the first two by standing in for the model and misbehaving on purpose. Before the [fix](https://github.com/mightym215/matchpoint/pull/1), one broken draft could make the same people get emailed twice.

## Architecture

```mermaid
flowchart TB
    subgraph Frontend [Next.js]
        Join["/join: invite + intake"]
        Dash["/dashboard: coordinator"]
        Detail["/pair/[id]: rationale + timeline"]
    end

    subgraph API [FastAPI]
        Routes["routes/: auth, profiles, agents, pairs, dashboard"]
        Orchestrator["agents/orchestrator.py"]
        Matcher["Matcher Agent"]
        Agenda["Agenda Agent"]
        Nudge["Nudge Agent"]
        Notify["notify/: email abstraction"]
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
routes call into. It dispatches to three specialist agents, each of which
owns its own prompt, tool functions, and LLM calls. Adding a fourth agent
means adding one dispatch function, not touching route handlers.

| Agent | Tools | What it does |
|---|---|---|
| **Matcher** (`agents/matcher.py`) | `get_unmatched_users`, `get_profile`, `propose_pair` | Deterministically prefilters mentor/mentee candidates by availability overlap (keeps token cost sane), sends the survivors to the LLM in batches for a 1-10 compatibility score + rationale, then greedily assigns the best non-conflicting pairing. |
| **Agenda** (`agents/agenda.py`) | `get_pair_context`, `send_email` | Once a coordinator approves a proposed pair, drafts a first-meeting agenda (opening, talking points, action items) grounded only in both profiles and the mentee's stated goals. |
| **Nudge** (`agents/nudge.py`) | `get_stale_pairs`, `get_interaction_history`, `send_email` | Runs on a schedule, finds pairs with no logged activity in 30 days, and drafts a check-in referencing their actual history, never invented meetings. |

**Why no LangChain.** Every agent calls the Anthropic SDK directly. The
prompt, the tool functions, the JSON parsing, and the retry/validation logic
are all plain Python, not a framework's abstraction over them. For three
agents with different shapes (batch-score-and-rank, single-context-draft,
schedule-triggered-scan), a framework's generic agent loop buys less than
it costs: it obscures exactly what request is sent for a given input, and
adds a dependency whose internals aren't mine to reason about when the
prompt needs to change. Writing the loop directly means every request/
response pair is inspectable in the `agent_runs` table with no framework
layer to look through.

**Why structured outputs.** Every LLM call that feeds the database asks for
JSON only and validates the response against a Pydantic model
(`MatchScore`, `Agenda`, `NudgeDraft`) before anything is persisted. A
free-text agenda or a scoring rationale that can't be parsed and typed is a
liability, not a feature, once a coordinator dashboard depends on the shape
of the output.

**Why dry-run by default.** Every agent that can email someone takes a
`dry_run` flag that defaults to `True`. Coordinators explicitly opt into
sending, through the dashboard's Approve button or `dry_run: false` on the
API. Nothing goes out automatically: the nightly check-in job only drafts, and
each draft waits on the dashboard until a coordinator sends or dismisses it.
Drafts also have to pass the checks in `api/notify/guard.py`: no links, no
markup, nothing empty.

**Observability.** Every agent run (matcher batch, agenda draft, nudge
draft) writes a row to `agent_runs` with its input, output, token count, and
latency. That table is what the dashboard's "Agent activity" panel reads,
down to the full input/output trace behind each run, not a summary of it.

**Verified against a live run.** On 2026-07-05, a real matcher run against
the live Claude API scored all 499 candidate pairs from 25 unmatched
mentors × 26 unmatched mentees (post availability-prefilter), using
226,680 tokens over ~14 minutes, and greedily assigned 25 non-conflicting
proposed pairs, each with a rationale grounded in the actual profile data,
inspectable end-to-end in the dashboard's Agent activity trace. That run is
what's in the screenshot above.

## Evaluation

`evals/match_eval.py` is the harness: it loads hand-labeled mentor/mentee
pairs from `eval_labels`, runs the matcher's real scoring function
(`score_candidates`, the same code path production matching uses, not a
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

> This is an early run against a small initial label set (13 pairs). That is enough
> to prove the harness end-to-end, not yet enough for tight confidence
> intervals. `precision@20` correctly reports `n/a` rather than silently
> computing over fewer than 20 pairs (an early bug in `compute_metrics` did
> exactly that, fixed once caught). More labels via `evals/label_pairs.py`
> narrow this further; this table is replaced by the real
> `evals/reports/match_eval_latest.md` every time it's re-run.

<!-- BEGIN MATCH_EVAL_REPORT -->
Labeled pairs scored: 13 (5 good, 8 bad)
Accuracy (score ≥ 6 predicts "good"): 69.2%

| k | precision |
|---|---|
| 5 | 60.0% |
| 10 | 40.0% |
| 20 | n/a (fewer than 20 labels) |

| score | good | bad |
|---|---|---|
| 2 | 1 | 2 |
| 3 | 1 | 2 |
| 4 | 0 | 2 |
| 5 | 1 | 1 |
| 6 | 0 | 1 |
| 7 | 1 | 0 |
| 8 | 1 | 0 |
<!-- END MATCH_EVAL_REPORT -->

## Local quickstart

```bash
git clone https://github.com/mightym215/matchpoint.git && cd matchpoint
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

That prints a bearer token. Paste it into `/dashboard` to sign in as
coordinator.

### Environment variables

| Variable | Required | Default | Notes |
|---|---|---|---|
| `ANTHROPIC_API_KEY` | Yes | none | Powers all three agents |
| `ANTHROPIC_MODEL` | No | `claude-sonnet-4-6` | Swap models without touching code |
| `DATABASE_URL` | No | `sqlite:///./matchpoint.db` locally, set by docker-compose otherwise | Postgres in docker-compose/prod |
| `RESEND_API_KEY` | No | unset | If set, `notify/` sends via Resend |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USERNAME` / `SMTP_PASSWORD` | No | unset | If set (and no Resend key), `notify/` sends via SMTP |
| `EMAIL_FROM` | No | `MatchPoint <no-reply@matchpoint.dev>` | From address for outbound email |
| `CRON_SECRET` | No (yes for the scheduled nudge workflow) | unset | Shared secret the `nudge-cron.yml` GitHub Action sends as `X-Cron-Secret` |
| `NEXT_PUBLIC_API_URL` (web) | No | `http://localhost:8000` | Baked into the frontend at build time |

With neither `RESEND_API_KEY` nor `SMTP_HOST` set, `notify/` just logs the
would-be send, which is the safe default for local dev and CI.

### Tests

```bash
pip install -r api/requirements-dev.txt
pytest api/ evals/
```

59 tests cover the three agents, the orchestrator, auth, profiles, pairs,
the dashboard, the notify layer, and the eval harness. They need no API key
and run on every push in CI, along with ruff and the frontend build.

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
   Until `MATCHPOINT_API_URL` is set, the scheduled job skips instead of
   failing, since there is no deployment for it to call.

Note: `NEXT_PUBLIC_API_URL` is inlined into the Next.js build at build
time, not read at runtime. If the API's URL ever changes, trigger a manual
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

## License

[MIT](./LICENSE)
