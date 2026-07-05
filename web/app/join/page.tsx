"use client";

import { FormEvent, KeyboardEvent, useState } from "react";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"];
const SLOTS = ["Morning", "Afternoon", "Evening"];
const YEARS = ["Freshman", "Sophomore", "Junior", "Senior"];

type Step = "redeem" | "intake" | "done";

export default function JoinPage() {
  const [step, setStep] = useState<Step>("redeem");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [token, setToken] = useState<string | null>(null);
  const [role, setRole] = useState<string | null>(null);

  const [interests, setInterests] = useState<string[]>([]);
  const [interestInput, setInterestInput] = useState("");
  const [goals, setGoals] = useState("");
  const [availability, setAvailability] = useState<Record<string, string[]>>({});
  const [major, setMajor] = useState("");
  const [year, setYear] = useState(YEARS[0]);
  const [bio, setBio] = useState("");

  async function handleRedeem(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await fetch(`${API_URL}/auth/redeem`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code: code.trim(), name: name.trim(), email: email.trim() }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || "Could not redeem invite code");
      }
      const data = await res.json();
      setToken(data.token);
      setRole(data.role);
      setStep("intake");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setLoading(false);
    }
  }

  function addInterest(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key !== "Enter" && e.key !== ",") return;
    e.preventDefault();
    const value = interestInput.trim();
    if (value && !interests.includes(value)) {
      setInterests([...interests, value]);
    }
    setInterestInput("");
  }

  function removeInterest(value: string) {
    setInterests(interests.filter((i) => i !== value));
  }

  function toggleSlot(day: string, slot: string) {
    setAvailability((prev) => {
      const current = prev[day] || [];
      const next = current.includes(slot)
        ? current.filter((s) => s !== slot)
        : [...current, slot];
      return { ...prev, [day]: next };
    });
  }

  async function handleIntake(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await fetch(`${API_URL}/profiles`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ interests, goals, availability, major, year, bio }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || "Could not save profile");
      }
      setStep("done");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-8 p-8">
      <div>
        <h1 className="text-3xl font-bold">Join MatchPoint</h1>
        <p className="mt-1 text-neutral-600 dark:text-neutral-400">
          {step === "redeem" && "Enter your invite code to get started."}
          {step === "intake" && `You're in as a ${role}. Tell us about yourself.`}
          {step === "done" && "You're all set."}
        </p>
      </div>

      {error && (
        <p className="rounded border border-red-300 bg-red-50 p-3 text-sm text-red-700 dark:border-red-800 dark:bg-red-950 dark:text-red-300">
          {error}
        </p>
      )}

      {step === "redeem" && (
        <form onSubmit={handleRedeem} className="flex flex-col gap-4">
          <label className="flex flex-col gap-1">
            <span className="text-sm font-medium">Invite code</span>
            <input
              required
              value={code}
              onChange={(e) => setCode(e.target.value)}
              className="rounded border border-neutral-300 bg-transparent p-2 dark:border-neutral-700"
              placeholder="ABCD1234"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-sm font-medium">Name</span>
            <input
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="rounded border border-neutral-300 bg-transparent p-2 dark:border-neutral-700"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-sm font-medium">School email</span>
            <input
              required
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="rounded border border-neutral-300 bg-transparent p-2 dark:border-neutral-700"
            />
          </label>
          <button
            type="submit"
            disabled={loading}
            className="mt-2 rounded bg-neutral-900 p-2 font-medium text-white disabled:opacity-50 dark:bg-white dark:text-neutral-900"
          >
            {loading ? "Checking..." : "Continue"}
          </button>
        </form>
      )}

      {step === "intake" && (
        <form onSubmit={handleIntake} className="flex flex-col gap-5">
          <label className="flex flex-col gap-1">
            <span className="text-sm font-medium">Interests</span>
            <div className="flex flex-wrap gap-2 rounded border border-neutral-300 p-2 dark:border-neutral-700">
              {interests.map((interest) => (
                <span
                  key={interest}
                  className="flex items-center gap-1 rounded-full bg-neutral-200 px-2 py-1 text-sm dark:bg-neutral-800"
                >
                  {interest}
                  <button
                    type="button"
                    onClick={() => removeInterest(interest)}
                    aria-label={`Remove ${interest}`}
                    className="text-neutral-500 hover:text-neutral-900 dark:hover:text-neutral-100"
                  >
                    ×
                  </button>
                </span>
              ))}
              <input
                value={interestInput}
                onChange={(e) => setInterestInput(e.target.value)}
                onKeyDown={addInterest}
                placeholder="Type and press Enter"
                className="min-w-[8rem] flex-1 bg-transparent outline-none"
              />
            </div>
          </label>

          <label className="flex flex-col gap-1">
            <span className="text-sm font-medium">Goals</span>
            <textarea
              value={goals}
              onChange={(e) => setGoals(e.target.value)}
              rows={3}
              className="rounded border border-neutral-300 bg-transparent p-2 dark:border-neutral-700"
              placeholder="What do you want to get out of mentorship?"
            />
          </label>

          <div className="flex flex-col gap-1">
            <span className="text-sm font-medium">Availability</span>
            <table className="text-sm">
              <thead>
                <tr>
                  <th></th>
                  {DAYS.map((day) => (
                    <th key={day} className="px-2 py-1 font-medium">
                      {day}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {SLOTS.map((slot) => (
                  <tr key={slot}>
                    <td className="pr-2 py-1">{slot}</td>
                    {DAYS.map((day) => (
                      <td key={day} className="text-center">
                        <input
                          type="checkbox"
                          checked={(availability[day] || []).includes(slot)}
                          onChange={() => toggleSlot(day, slot)}
                        />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <label className="flex flex-col gap-1">
            <span className="text-sm font-medium">Major</span>
            <input
              value={major}
              onChange={(e) => setMajor(e.target.value)}
              className="rounded border border-neutral-300 bg-transparent p-2 dark:border-neutral-700"
            />
          </label>

          <label className="flex flex-col gap-1">
            <span className="text-sm font-medium">Year</span>
            <select
              value={year}
              onChange={(e) => setYear(e.target.value)}
              className="rounded border border-neutral-300 bg-transparent p-2 dark:border-neutral-700"
            >
              {YEARS.map((y) => (
                <option key={y} value={y}>
                  {y}
                </option>
              ))}
            </select>
          </label>

          <label className="flex flex-col gap-1">
            <span className="text-sm font-medium">Bio</span>
            <textarea
              value={bio}
              onChange={(e) => setBio(e.target.value)}
              rows={3}
              className="rounded border border-neutral-300 bg-transparent p-2 dark:border-neutral-700"
            />
          </label>

          <button
            type="submit"
            disabled={loading}
            className="mt-2 rounded bg-neutral-900 p-2 font-medium text-white disabled:opacity-50 dark:bg-white dark:text-neutral-900"
          >
            {loading ? "Saving..." : "Finish"}
          </button>
        </form>
      )}

      {step === "done" && (
        <p className="rounded border border-green-300 bg-green-50 p-4 text-green-800 dark:border-green-800 dark:bg-green-950 dark:text-green-300">
          Profile saved. The coordinator will match you soon.
        </p>
      )}
    </main>
  );
}
