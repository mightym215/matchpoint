"use client";

import { useState } from "react";

type PrecisionPoint = { k: number; precision: number | null };
type ScoreBucket = { score: number; good: number; bad: number };

const BAR_AREA_HEIGHT = 120;
const BAR_WIDTH = 24;

export function PrecisionChart({ data }: { data: PrecisionPoint[] }) {
  const [hovered, setHovered] = useState<number | null>(null);

  return (
    <div className="rounded border border-neutral-300 p-4 dark:border-neutral-700">
      <h3 className="text-sm font-semibold">Precision@k</h3>
      <p className="mt-1 text-xs text-neutral-500">
        Of the top-k highest-scored labeled pairs, the share a human called good.
      </p>

      <div className="relative mt-6" style={{ height: BAR_AREA_HEIGHT }}>
        {/* gridlines at 0/50/100% */}
        {[0, 0.5, 1].map((frac) => (
          <div
            key={frac}
            className="absolute left-0 right-0 border-t"
            style={{ bottom: `${frac * 100}%`, borderColor: "var(--chart-grid)" }}
          />
        ))}

        <div className="relative flex h-full items-end justify-around">
          {data.map((point, i) => {
            const heightPct = point.precision === null ? 0 : Math.max(point.precision * 100, 2);
            return (
              <div key={point.k} className="flex h-full flex-col items-center justify-end">
                {hovered === i && (
                  <div className="relative">
                    <div className="absolute -top-8 left-1/2 -translate-x-1/2 whitespace-nowrap rounded bg-neutral-900 px-2 py-1 text-xs text-white dark:bg-white dark:text-neutral-900">
                      {point.precision === null ? "n/a" : `${(point.precision * 100).toFixed(0)}%`}
                    </div>
                  </div>
                )}
                <button
                  type="button"
                  aria-label={`Precision at k=${point.k}: ${point.precision === null ? "not enough labels" : `${(point.precision * 100).toFixed(0)}%`}`}
                  onMouseEnter={() => setHovered(i)}
                  onMouseLeave={() => setHovered(null)}
                  onFocus={() => setHovered(i)}
                  onBlur={() => setHovered(null)}
                  className="rounded-t transition-opacity hover:opacity-80"
                  style={{
                    width: BAR_WIDTH,
                    height: `${heightPct}%`,
                    minHeight: 2,
                    backgroundColor: "var(--chart-blue)",
                  }}
                />
              </div>
            );
          })}
        </div>
      </div>

      <div className="mt-2 flex items-end justify-around">
        {data.map((point) => (
          <span key={point.k} className="text-xs text-neutral-500" style={{ width: BAR_WIDTH + 24 }}>
            <span className="flex justify-center">k={point.k}</span>
          </span>
        ))}
      </div>
    </div>
  );
}

export function ScoreDistributionChart({ data }: { data: ScoreBucket[] }) {
  const [hovered, setHovered] = useState<number | null>(null);
  const maxTotal = Math.max(1, ...data.map((d) => d.good + d.bad));

  return (
    <div className="rounded border border-neutral-300 p-4 dark:border-neutral-700">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold">Score distribution</h3>
        <div className="flex items-center gap-3 text-xs text-neutral-500">
          <span className="flex items-center gap-1">
            <span
              className="inline-block h-2 w-2 rounded-sm"
              style={{ backgroundColor: "var(--chart-good)" }}
            />
            Good
          </span>
          <span className="flex items-center gap-1">
            <span
              className="inline-block h-2 w-2 rounded-sm"
              style={{ backgroundColor: "var(--chart-bad)" }}
            />
            Bad
          </span>
        </div>
      </div>
      <p className="mt-1 text-xs text-neutral-500">
        How the matcher&apos;s 1-10 scores split against human good/bad labels.
      </p>

      <div className="relative mt-6" style={{ height: BAR_AREA_HEIGHT }}>
        <div className="absolute inset-x-0 bottom-0 border-t" style={{ borderColor: "var(--chart-baseline)" }} />
        <div className="flex h-full items-end justify-around">
          {data.map((bucket, i) => {
            const total = bucket.good + bucket.bad;
            const totalHeightPct = total === 0 ? 0 : Math.max((total / maxTotal) * 100, 2);
            const goodSharePct = total === 0 ? 0 : (bucket.good / total) * 100;
            return (
              <div key={bucket.score} className="flex h-full flex-col items-center justify-end">
                {hovered === i && (
                  <div className="relative">
                    <div className="absolute -top-12 left-1/2 -translate-x-1/2 whitespace-nowrap rounded bg-neutral-900 px-2 py-1 text-xs text-white dark:bg-white dark:text-neutral-900">
                      score {bucket.score}: {bucket.good} good, {bucket.bad} bad
                    </div>
                  </div>
                )}
                <button
                  type="button"
                  aria-label={`Score ${bucket.score}: ${bucket.good} good, ${bucket.bad} bad`}
                  onMouseEnter={() => setHovered(i)}
                  onMouseLeave={() => setHovered(null)}
                  onFocus={() => setHovered(i)}
                  onBlur={() => setHovered(null)}
                  className="flex flex-col justify-end overflow-hidden rounded-t transition-opacity hover:opacity-80"
                  style={{ width: BAR_WIDTH, height: `${totalHeightPct}%`, minHeight: total === 0 ? 0 : 2 }}
                >
                  {bucket.bad > 0 && (
                    <div style={{ height: `${100 - goodSharePct}%`, backgroundColor: "var(--chart-bad)" }} />
                  )}
                  {bucket.good > 0 && (
                    <div
                      style={{
                        height: `${goodSharePct}%`,
                        backgroundColor: "var(--chart-good)",
                        marginTop: bucket.bad > 0 ? 2 : 0,
                      }}
                    />
                  )}
                </button>
              </div>
            );
          })}
        </div>
      </div>

      <div className="mt-2 flex items-end justify-around">
        {data.map((bucket) => (
          <span key={bucket.score} className="text-xs text-neutral-500" style={{ width: BAR_WIDTH + 8 }}>
            <span className="flex justify-center">{bucket.score}</span>
          </span>
        ))}
      </div>
    </div>
  );
}
