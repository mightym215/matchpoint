# MatchPoint web

The Next.js 14 (App Router) frontend for [MatchPoint](../README.md). TypeScript and Tailwind, three pages:

| Page | What it is |
| --- | --- |
| `/join` | Invite code and intake form: interests, goals, availability |
| `/dashboard` | Coordinator view: unmatched users, proposed pairs with the agent's rationale and an Approve button, stale pairs, and agent run stats |
| `/pair/[id]` | One pair: why they were matched, and the timeline of what the agents did |

## Run it

The usual way is `docker-compose up --build` from the repo root, which starts the API, Postgres, and this app together. To run the frontend alone:

```bash
npm install
npm run dev
```

It talks to the API at `NEXT_PUBLIC_API_URL`, which defaults to `http://localhost:8000`. That value is baked in at build time, so rebuild after changing it.
