import type { ApiError } from "../api";

/** What a page shows while it loads, fails or has nothing to show. */
export function Waiting({ error, empty }: { error?: ApiError | null; empty?: string }) {
  if (error) return <p role="alert" className="panel border-bad p-4 text-bad-ink">{error.message}</p>;
  return <p role="status" className="panel p-4 text-soft">{empty ?? "Loading…"}</p>;
}
