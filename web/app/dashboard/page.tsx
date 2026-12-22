"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { PrecisionChart, ScoreDistributionChart } from "./charts";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const TOKEN_KEY = "matchpoint_coordinator_token";

const AGENT_COLORS: Record<string, string> = {
  matcher: "var(--chart-blue)",
  agenda: "var(--chart-aqua)",
  nudge: "var(--chart-yellow)",
};

type UnmatchedUser = {
  user_id: number;
  name: string;
  role: string;
};

type PairSummary = {
  pair_id: number;
  mentor_id: number;
  mentor_name: string;
  mentee_id: number;
  mentee_name: string;
  status: string;
  match_rationale: string;
  created_at: string;
};

type CheckIn = {
  id: number;
  pair_id: number;
  mentor_name: string;
  mentee_name: string;
  subject: string;
  body: string;
  created_at: string;
};

type AgentRunSummary = {
  id: number;
  agent: string;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  tokens: number | null;
  latency_ms: number | null;
  created_at: string;
};

type DashboardSummary = {
  counts: Record<string, number>;
  unmatched_users: UnmatchedUser[];
  proposed_pairs: PairSummary[];
  waiting_check_ins: CheckIn[];
  stale_pairs: PairSummary[];
  recent_agent_runs: AgentRunSummary[];
};

type EvalSummary = {
  generated_at: string;
  good_threshold: number;
  total: number;
  accuracy: number;
  precision_at_k: { k: number; precision: number | null }[];
  distribution: { score: number; good: number; bad: number }[];
};

function AgentDot({ agent }: { agent: string }) {
  return (
    <span
      className="inline-block h-2.5 w-2.5 shrink-0 rounded-full"
      style={{ backgroundColor: AGENT_COLORS[agent] ?? "var(--chart-muted, #898781)" }}
      aria-hidden
    />
  );
}

export default function DashboardPage() {
  const [token, setToken] = useState<string | null>(null);
  const [tokenInput, setTokenInput] = useState("");
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [evalSummary, setEvalSummary] = useState<EvalSummary | null>(null);
  const [evalPending, setEvalPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [runningMatch, setRunningMatch] = useState(false);
  const [approvingId, setApprovingId] = useState<number | null>(null);
  const [decidingId, setDecidingId] = useState<number | null>(null);
  const [expandedRunId, setExpandedRunId] = useState<number | null>(null);

  useEffect(() => {
    const stored = localStorage.getItem(TOKEN_KEY);
    if (stored) setToken(stored);
  }, []);

  useEffect(() => {
    if (token) {
      fetchSummary(token);
      fetchEvalSummary(token);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  async function fetchSummary(bearerToken: string) {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_URL}/dashboard/summary`, {
        headers: { Authorization: `Bearer ${bearerToken}` },
      });
      if (!res.ok) throw new Error("Could not load dashboard. Check your coordinator token.");
      setSummary(await res.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setLoading(false);
    }
  }

  async function fetchEvalSummary(bearerToken: string) {
    try {
      const res = await fetch(`${API_URL}/evals/summary`, {
        headers: { Authorization: `Bearer ${bearerToken}` },
      });
      if (res.status === 404) {
        setEvalPending(true);
        setEvalSummary(null);
        return;
      }
      if (!res.ok) return;
      setEvalPending(false);
      setEvalSummary(await res.json());
    } catch {
      // Eval metrics are a bonus panel — a failure here shouldn't block the rest of the dashboard.
    }
  }

  function handleTokenSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = tokenInput.trim();
    localStorage.setItem(TOKEN_KEY, trimmed);
    setToken(trimmed);
  }

  function handleSignOut() {
    localStorage.removeItem(TOKEN_KEY);
    setToken(null);
    setSummary(null);
    setEvalSummary(null);
  }

  async function handleRunMatch() {
    if (!token) return;
    setRunningMatch(true);
    setError(null);
    try {
      const res = await fetch(`${API_URL}/agents/match/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({ dry_run: false }),
      });
      if (!res.ok) throw new Error("Matcher run failed");
      await fetchSummary(token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setRunningMatch(false);
    }
  }

  async function handleApprove(pairId: number) {
    if (!token) return;
    setApprovingId(pairId);
    setError(null);
    try {
      const res = await fetch(`${API_URL}/pairs/${pairId}/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({ dry_run: false }),
      });
      if (!res.ok) throw new Error("Approve failed");
      await fetchSummary(token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setApprovingId(null);
    }
  }

  async function handleCheckIn(id: number, decision: "send" | "dismiss") {
    if (!token) return;
    setDecidingId(id);
    setError(null);
    let problem: string | null = null;
    try {
      const res = await fetch(`${API_URL}/check-ins/${id}/${decision}`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) problem = (await res.json().catch(() => null))?.detail ?? "That didn't work";
    } catch (err) {
      problem = err instanceof Error ? err.message : "Something went wrong";
    }
    await fetchSummary(token);
    if (problem) setError(problem);
    setDecidingId(null);
  }

  if (!token) {
    return (
      <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-4 p-8">
        <h1 className="text-2xl font-bold">Coordinator Dashboard</h1>
        <p className="text-sm text-neutral-600 dark:text-neutral-400">
          Paste your coordinator bearer token (from{" "}
          <code className="rounded bg-neutral-200 px-1 dark:bg-neutral-800">
            scripts/seed_coordinator.py
          </code>
          ).
        </p>
        <form onSubmit={handleTokenSubmit} className="flex flex-col gap-2">
          <input
            required
            value={tokenInput}
            onChange={(e) => setTokenInput(e.target.value)}
            className="rounded border border-neutral-300 bg-transparent p-2 dark:border-neutral-700"
            placeholder="Bearer token"
          />
          <button
            type="submit"
            className="mt-2 rounded bg-neutral-900 p-2 font-medium text-white transition-colors hover:bg-neutral-700 dark:bg-white dark:text-neutral-900 dark:hover:bg-neutral-200"
          >
            Continue
          </button>
        </form>
      </main>
    );
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-4xl flex-col gap-8 p-8">
      <div className="flex items-center justify-between">
        <h1 className="text-3xl font-bold">Coordinator Dashboard</h1>
        <button onClick={handleSignOut} className="text-sm text-neutral-500 underline">
          Sign out
        </button>
      </div>

      {error && (
        <p className="rounded border border-red-300 bg-red-50 p-3 text-sm text-red-700 dark:border-red-800 dark:bg-red-950 dark:text-red-300">
          {error}
        </p>
      )}

      {loading && !summary && <p className="text-sm text-neutral-500">Loading...</p>}

      {summary && (
        <div className="fade-in flex flex-col gap-8">
          <section className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            {Object.entries(summary.counts).map(([key, value]) => (
              <div
                key={key}
                className="rounded border border-neutral-300 p-4 transition-shadow hover:shadow-sm dark:border-neutral-700"
              >
                <p className="text-2xl font-semibold tabular-nums">{value}</p>
                <p className="text-xs uppercase tracking-wide text-neutral-500">
                  {key.replace(/_/g, " ")}
                </p>
              </div>
            ))}
          </section>

          <section className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <h2 className="text-xl font-semibold">Unmatched users</h2>
              <button
                onClick={handleRunMatch}
                disabled={runningMatch}
                className="rounded bg-neutral-900 px-3 py-1.5 text-sm font-medium text-white transition-colors hover:bg-neutral-700 disabled:opacity-50 dark:bg-white dark:text-neutral-900 dark:hover:bg-neutral-200"
              >
                {runningMatch ? "Running matcher..." : "Run matcher"}
              </button>
            </div>
            {summary.unmatched_users.length === 0 ? (
              <p className="text-sm text-neutral-500">Everyone active is matched.</p>
            ) : (
              <ul className="divide-y divide-neutral-200 dark:divide-neutral-800">
                {summary.unmatched_users.map((u) => (
                  <li key={u.user_id} className="py-2 text-sm">
                    {u.name} <span className="text-neutral-500">({u.role})</span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="flex flex-col gap-3">
            <h2 className="text-xl font-semibold">Proposed pairs</h2>
            {summary.proposed_pairs.length === 0 ? (
              <p className="text-sm text-neutral-500">
                No proposed pairs. Run the matcher to generate some.
              </p>
            ) : (
              <ul className="flex flex-col gap-3">
                {summary.proposed_pairs.map((pair) => (
                  <li
                    key={pair.pair_id}
                    className="rounded border border-neutral-300 p-4 transition-shadow hover:shadow-sm dark:border-neutral-700"
                  >
                    <div className="flex items-center justify-between gap-4">
                      <Link href={`/pair/${pair.pair_id}`} className="font-medium hover:underline">
                        {pair.mentor_name} &rarr; {pair.mentee_name}
                      </Link>
                      <button
                        onClick={() => handleApprove(pair.pair_id)}
                        disabled={approvingId === pair.pair_id}
                        className="shrink-0 rounded bg-neutral-900 px-3 py-1.5 text-sm font-medium text-white transition-colors hover:bg-neutral-700 disabled:opacity-50 dark:bg-white dark:text-neutral-900 dark:hover:bg-neutral-200"
                      >
                        {approvingId === pair.pair_id ? "Approving..." : "Approve"}
                      </button>
                    </div>
                    <p className="mt-1 text-sm text-neutral-600 dark:text-neutral-400">
                      {pair.match_rationale}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="flex flex-col gap-3">
            <h2 className="text-xl font-semibold">Check-ins waiting for you</h2>
            {summary.waiting_check_ins.length === 0 ? (
              <p className="text-sm text-neutral-500">
                Nothing to review. Drafts show up here when a pair goes quiet.
              </p>
            ) : (
              <ul className="flex flex-col gap-3">
                {summary.waiting_check_ins.map((c) => (
                  <li
                    key={c.id}
                    className="rounded border border-neutral-300 p-4 dark:border-neutral-700"
                  >
                    <Link href={`/pair/${c.pair_id}`} className="font-medium hover:underline">
                      {c.mentor_name} &rarr; {c.mentee_name}
                    </Link>
                    <p className="mt-3 text-sm font-medium">{c.subject}</p>
                    <p className="mt-1 whitespace-pre-line text-sm text-neutral-600 dark:text-neutral-400">
                      {c.body}
                    </p>
                    <div className="mt-3 flex gap-2">
                      <button
                        onClick={() => handleCheckIn(c.id, "send")}
                        disabled={decidingId === c.id}
                        className="rounded bg-neutral-900 px-3 py-1.5 text-sm font-medium text-white transition-colors hover:bg-neutral-700 disabled:opacity-50 dark:bg-white dark:text-neutral-900 dark:hover:bg-neutral-200"
                      >
                        Send to both
                      </button>
                      <button
                        onClick={() => handleCheckIn(c.id, "dismiss")}
                        disabled={decidingId === c.id}
                        className="rounded border border-neutral-300 px-3 py-1.5 text-sm font-medium transition-colors hover:bg-neutral-100 disabled:opacity-50 dark:border-neutral-700 dark:hover:bg-neutral-800"
                      >
                        Dismiss
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="flex flex-col gap-3">
            <h2 className="text-xl font-semibold">Stale pairs</h2>
            {summary.stale_pairs.length === 0 ? (
              <p className="text-sm text-neutral-500">No stale pairs.</p>
            ) : (
              <ul className="flex flex-col gap-2">
                {summary.stale_pairs.map((pair) => (
                  <li key={pair.pair_id} className="text-sm">
                    <Link href={`/pair/${pair.pair_id}`} className="hover:underline">
                      {pair.mentor_name} &rarr; {pair.mentee_name}
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="flex flex-col gap-3">
            <h2 className="text-xl font-semibold">Match quality</h2>
            {evalPending ? (
              <p className="text-sm text-neutral-500">
                No eval report committed yet. Run{" "}
                <code className="rounded bg-neutral-200 px-1 dark:bg-neutral-800">
                  python -m evals.match_eval
                </code>{" "}
                after hand-labeling some pairs.
              </p>
            ) : evalSummary ? (
              <>
                <p className="text-xs text-neutral-500">
                  {evalSummary.total} hand-labeled pairs scored &middot; accuracy{" "}
                  {(evalSummary.accuracy * 100).toFixed(0)}% (score &ge; {evalSummary.good_threshold}{" "}
                  predicts good) &middot; generated{" "}
                  {new Date(evalSummary.generated_at).toLocaleDateString()}
                </p>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <PrecisionChart data={evalSummary.precision_at_k} />
                  <ScoreDistributionChart data={evalSummary.distribution} />
                </div>
              </>
            ) : (
              <p className="text-sm text-neutral-500">Loading eval report...</p>
            )}
          </section>

          <section className="flex flex-col gap-3">
            <h2 className="text-xl font-semibold">Agent activity</h2>
            {summary.recent_agent_runs.length === 0 ? (
              <p className="text-sm text-neutral-500">No agent runs yet.</p>
            ) : (
              <ul className="flex flex-col divide-y divide-neutral-200 dark:divide-neutral-800">
                {summary.recent_agent_runs.map((run) => {
                  const expanded = expandedRunId === run.id;
                  return (
                    <li key={run.id}>
                      <button
                        type="button"
                        onClick={() => setExpandedRunId(expanded ? null : run.id)}
                        className="flex w-full items-center gap-3 py-2 text-left text-sm hover:bg-neutral-50 dark:hover:bg-neutral-900"
                      >
                        <AgentDot agent={run.agent} />
                        <span className="w-16 shrink-0 font-medium capitalize">{run.agent}</span>
                        <span className="w-20 shrink-0 tabular-nums text-neutral-500">
                          {run.tokens ?? "-"} tok
                        </span>
                        <span className="w-24 shrink-0 tabular-nums text-neutral-500">
                          {run.latency_ms ?? "-"} ms
                        </span>
                        <span className="flex-1 text-neutral-500">
                          {new Date(run.created_at).toLocaleString()}
                        </span>
                        <span className="shrink-0 text-neutral-400">{expanded ? "-" : "+"}</span>
                      </button>
                      {expanded && (
                        <div className="fade-in grid grid-cols-1 gap-3 pb-3 pl-6 sm:grid-cols-2">
                          <div>
                            <p className="mb-1 text-xs font-medium uppercase text-neutral-500">
                              Input
                            </p>
                            <pre className="overflow-x-auto rounded bg-neutral-100 p-2 text-xs dark:bg-neutral-900">
                              {JSON.stringify(run.input, null, 2)}
                            </pre>
                          </div>
                          <div>
                            <p className="mb-1 text-xs font-medium uppercase text-neutral-500">
                              Output
                            </p>
                            <pre className="overflow-x-auto rounded bg-neutral-100 p-2 text-xs dark:bg-neutral-900">
                              {JSON.stringify(run.output, null, 2)}
                            </pre>
                          </div>
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        </div>
      )}
    </main>
  );
}
