import { useEffect, type ReactNode } from "react";
import { NavLink, useLocation, useSearchParams } from "react-router-dom";
import { api, useLive } from "../api";
import type { Run, User } from "../types";

const ADMIN_PAGES = [["/overview", "Overview"], ["/cases", "Cases"], ["/activity", "Activity"], ["/messages", "Messages"]];
const BANK_PAGES = [["/cases", "Cases"], ["/freezes", "Freezes"], ["/documents", "Documents"], ["/notices", "Notices"]];
const PAGES_WITHOUT_RUNS = ["/documents", "/notices"];

interface Props { user: User; onAccessChange: () => void; children: ReactNode }

export function Shell({ user, onAccessChange, children }: Props) {
  const { search, pathname } = useLocation();
  const pages = user.role === "ADMIN" ? ADMIN_PAGES : BANK_PAGES;
  const showsRuns = !PAGES_WITHOUT_RUNS.includes(pathname) && !pathname.startsWith("/cases/");

  useEffect(() => {
    const page = pages.find(([to]) => pathname.startsWith(to));
    document.title = page ? `${page[1]} · Golden Hour` : "Golden Hour";
  }, [pages, pathname]);

  const signOut = async () => {
    await api("/logout", "POST");
    onAccessChange();
  };

  return (
    <>
      <header className="bg-ink text-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-1 px-4 py-2">
          <NavLink to="/" className="flex items-center gap-2 font-semibold pointer-coarse:min-h-11">
            <img src="/icon.svg" alt="" className="size-7" /> Golden Hour
          </NavLink>
          <nav className="order-last -mx-2 flex w-full overflow-x-auto sm:order-none sm:mx-0 sm:w-auto">
            {pages.map(([to, label]) => (
              <NavLink key={to} to={to + search} className={({ isActive }) => `flex items-center border-b-2 px-3 py-2 text-sm whitespace-nowrap transition-colors pointer-coarse:min-h-11 ${isActive ? "border-sun" : "border-transparent text-white/75 hover:text-white"}`}>
                {label}
              </NavLink>
            ))}
          </nav>
          <span className="ml-auto text-sm text-white/75">{user.bank ?? "Administrator"}</span>
          <button className="cursor-pointer text-sm underline underline-offset-4 pointer-coarse:min-h-11" onClick={signOut}>Sign out</button>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-6">
        {showsRuns && <RunPicker user={user} onAccessChange={onAccessChange} />}
        {children}
      </main>
    </>
  );
}

/** Each run is one night in the city. Without a choice, the pages follow the newest one. */
function RunPicker({ user, onAccessChange }: { user: User; onAccessChange: () => void }) {
  const [params, setParams] = useSearchParams();
  const { data: runs, error } = useLive<Run[]>(user.role === "ADMIN" ? "/admin/runs" : "/bank/runs");

  if (error && [401, 403].includes(error.status)) onAccessChange();
  if (!runs?.length) return null;
  return (
    <label className="mb-4 flex items-center justify-end gap-2 text-sm text-soft">
      Run
      <select className="cursor-pointer rounded-md border border-line bg-panel px-2 py-1 text-ink pointer-coarse:min-h-11 pointer-coarse:text-base" value={params.get("run") ?? ""} onChange={(e) => setParams(e.target.value ? { run: e.target.value } : {})}>
        <option value="">Newest</option>
        {runs.map((run) => (
          <option key={run.id} value={run.id}>{run.run_id} · {run.cases} cases{run.status === "ACTIVE" ? " · live" : ""}</option>
        ))}
      </select>
    </label>
  );
}

/** The address of a list, for the run that is chosen on the page. */
export function useRunPath(path: string) {
  const [params] = useSearchParams();
  const run = params.get("run");
  return run ? `${path}${path.includes("?") ? "&" : "?"}run=${run}` : path;
}
