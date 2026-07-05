import Link from "next/link";

export default function Home() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-4 p-8">
      <h1 className="text-4xl font-bold">MatchPoint</h1>
      <p className="text-lg text-neutral-600 dark:text-neutral-400">
        Agentic mentorship-matching for engineering scholars.
      </p>
      <Link
        href="/join"
        className="mt-2 rounded bg-neutral-900 px-4 py-2 font-medium text-white dark:bg-white dark:text-neutral-900"
      >
        Join with an invite code
      </Link>
      <Link href="/dashboard" className="text-sm text-neutral-500 underline">
        Coordinator dashboard
      </Link>
    </main>
  );
}
