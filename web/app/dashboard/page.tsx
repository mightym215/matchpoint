"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const TOKEN_KEY = "matchpoint_coordinator_token";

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

type AgentRunSummary = {
  agent: string;
  tokens: number | null;
  latency_ms: number | null;
  created_at: string;
};

type DashboardSummary = {
  counts: Record<string, number>;
  unmatched_users: UnmatchedUser[];
  proposed_pairs: PairSummary[];
  stale_pairs: PairSummary[];
  recent_agent_runs: AgentRunSummary[];
};

export default function DashboardPage() {
  const [token, setToken] = useState<string | null>(null);
  const [tokenInput, setTokenInput] = useState("");
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [runningMatch, setRunningMatch] = useState(false);
  const [approvingId, setApprovingId] = useState<number | null>(null);

  useEffect(() => {
    const stored = localStorage.getItem(TOKEN_KEY);
    if (stored) setToken(stored);
  }, []);

  useEffect(() => {
    if (token) fetchSummary(token);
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
            className="rounded bg-neutral-900 p-2 font-medium text-white dark:bg-white dark:text-neutral-900"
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

      {loading && !summary && <p>Loading...</p>}

      {summary && (
        <>
          <section className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            {Object.entries(summary.counts).map(([key, value]) => (
              <div
                key={key}
                className="rounded border border-neutral-300 p-4 dark:border-neutral-700"
              >
                <p className="text-2xl font-bold">{value}</p>
                <p className="text-xs uppercase text-neutral-500">{key.replace(/_/g, " ")}</p>
              </div>
            ))}
          </section>

          <section className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <h2 className="text-xl font-semibold">Unmatched users</h2>
              <button
                onClick={handleRunMatch}
                disabled={runningMatch}
                className="rounded bg-neutral-900 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50 dark:bg-white dark:text-neutral-900"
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
                    className="rounded border border-neutral-300 p-4 dark:border-neutral-700"
                  >
                    <div className="flex items-center justify-between gap-4">
                      <Link href={`/pair/${pair.pair_id}`} className="font-medium hover:underline">
                        {pair.mentor_name} &rarr; {pair.mentee_name}
                      </Link>
                      <button
                        onClick={() => handleApprove(pair.pair_id)}
                        disabled={approvingId === pair.pair_id}
                        className="shrink-0 rounded bg-neutral-900 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50 dark:bg-white dark:text-neutral-900"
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
            <h2 className="text-xl font-semibold">Recent agent runs</h2>
            {summary.recent_agent_runs.length === 0 ? (
              <p className="text-sm text-neutral-500">No agent runs yet.</p>
            ) : (
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-neutral-300 dark:border-neutral-700">
                    <th className="py-1 pr-4">Agent</th>
                    <th className="py-1 pr-4">Tokens</th>
                    <th className="py-1 pr-4">Latency (ms)</th>
                    <th className="py-1">When</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.recent_agent_runs.map((run, i) => (
                    <tr key={i} className="border-b border-neutral-100 dark:border-neutral-900">
                      <td className="py-1 pr-4">{run.agent}</td>
                      <td className="py-1 pr-4">{run.tokens ?? "-"}</td>
                      <td className="py-1 pr-4">{run.latency_ms ?? "-"}</td>
                      <td className="py-1">{new Date(run.created_at).toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </>
      )}
    </main>
  );
}
