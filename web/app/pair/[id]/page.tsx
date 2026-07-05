"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const TOKEN_KEY = "matchpoint_coordinator_token";

type Interaction = {
  type: string;
  payload: Record<string, unknown>;
  created_at: string;
};

type PairDetail = {
  pair_id: number;
  mentor_id: number;
  mentor_name: string;
  mentee_id: number;
  mentee_name: string;
  status: string;
  match_rationale: string;
  created_at: string;
  interactions: Interaction[];
};

export default function PairDetailPage() {
  const params = useParams<{ id: string }>();
  const [pair, setPair] = useState<PairDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const token = localStorage.getItem(TOKEN_KEY);
    if (!token) {
      setError("No coordinator token found. Visit /dashboard first.");
      return;
    }

    fetch(`${API_URL}/pairs/${params.id}`, { headers: { Authorization: `Bearer ${token}` } })
      .then(async (res) => {
        if (!res.ok) throw new Error("Could not load pair");
        setPair(await res.json());
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Something went wrong"));
  }, [params.id]);

  if (error) {
    return (
      <main className="mx-auto max-w-2xl p-8">
        <p className="text-red-600 dark:text-red-400">{error}</p>
      </main>
    );
  }

  if (!pair) {
    return (
      <main className="mx-auto max-w-2xl p-8">
        <p>Loading...</p>
      </main>
    );
  }

  return (
    <main className="mx-auto flex max-w-2xl flex-col gap-6 p-8">
      <div>
        <h1 className="text-2xl font-bold">
          {pair.mentor_name} &rarr; {pair.mentee_name}
        </h1>
        <p className="text-sm text-neutral-500">Status: {pair.status}</p>
      </div>

      <section>
        <h2 className="text-lg font-semibold">Match rationale</h2>
        <p className="mt-1 text-sm text-neutral-600 dark:text-neutral-400">
          {pair.match_rationale}
        </p>
      </section>

      <section>
        <h2 className="text-lg font-semibold">Interaction timeline</h2>
        {pair.interactions.length === 0 ? (
          <p className="mt-1 text-sm text-neutral-500">No interactions yet.</p>
        ) : (
          <ul className="mt-2 flex flex-col gap-3">
            {pair.interactions.map((interaction, i) => (
              <li
                key={i}
                className="rounded border border-neutral-300 p-3 text-sm dark:border-neutral-700"
              >
                <p className="font-medium">{interaction.type}</p>
                <p className="text-neutral-500">
                  {new Date(interaction.created_at).toLocaleString()}
                </p>
                <pre className="mt-2 overflow-x-auto whitespace-pre-wrap text-xs">
                  {JSON.stringify(interaction.payload, null, 2)}
                </pre>
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  );
}
