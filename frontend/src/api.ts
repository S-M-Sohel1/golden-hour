import { useCallback, useEffect, useState } from "react";

export class ApiError extends Error {
  constructor(public status: number, message: string, public fields: Record<string, string> = {}) {
    super(message);
  }
}

/** What the server says is wrong: one sentence, or a list with one entry for each wrong field. */
function readDetail(detail: unknown): { message: string; fields: Record<string, string> } {
  if (typeof detail === "string") return { message: detail, fields: {} };
  const fields: Record<string, string> = {};
  for (const entry of Array.isArray(detail) ? detail : []) {
    const name = entry?.loc?.at?.(-1);
    if (typeof name !== "string" || typeof entry.msg !== "string") continue;
    // The pattern itself means nothing to a reader.
    fields[name] = entry.type === "string_pattern_mismatch" ? "This doesn't look right." : `${entry.msg.replace(/^Value error, /, "").replace(/^String/, "This").replace(/\.$/, "")}.`;
  }
  const message = Object.entries(fields).map(([name, text]) => `${name.charAt(0).toUpperCase()}${name.slice(1)}: ${text}`).join(" ");
  return { message: message || "Please check what you typed.", fields };
}

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  const answer = await response.json().catch(() => null);
  if (!response.ok) {
    const { message, fields } = readDetail(answer?.detail);
    throw new ApiError(response.status, response.status >= 500 ? "The server had a problem. Try again." : message, fields);
  }
  return answer as T;
}

/** Runs what a button does, once at a time, and keeps what went wrong. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setProblem("");
    try {
      await action();
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : "No connection to the server. Try again.");
    }
    setBusy(false);
  };
  return { busy, problem, run };
}

const REFRESH_EVERY = 2500;

/** Loads data and keeps it fresh while the page is open. */
export function useLive<T>(path: string, refresh = true) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [round, setRound] = useState(0);

  useEffect(() => {
    let active = true;
    let timer = 0;
    const load = async () => {
      try {
        const answer = document.hidden ? null : await api<T>(path);
        if (active && answer !== null) {
          setData(answer);
          setError(null);
        }
      } catch (problem) {
        if (active) setError(problem instanceof ApiError ? problem : new ApiError(0, "No connection to the server. Trying again."));
      }
      if (active && refresh) timer = window.setTimeout(load, REFRESH_EVERY);
    };
    load();
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [path, refresh, round]);

  useEffect(() => setData(null), [path]);
  const reload = useCallback(() => setRound((n) => n + 1), []);
  return { data, error, reload };
}
