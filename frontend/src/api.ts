import { useCallback, useEffect, useState } from "react";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  const answer = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = typeof answer?.detail === "string" ? answer.detail : "Please check what you typed.";
    throw new ApiError(response.status, response.status >= 500 ? "The server had a problem. Try again." : detail);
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
