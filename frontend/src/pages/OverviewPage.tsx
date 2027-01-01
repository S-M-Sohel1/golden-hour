import { Link } from "react-router-dom";
import { api, useAction, useLive } from "../api";
import { Waiting } from "../components/Notice";
import { useRunPath } from "../components/Shell";
import { Status } from "../components/Status";
import { count, dollars, time, words } from "../format";
import type { Activity, Bank, CaseOverview, Costs } from "../types";

const ACCESS = { APPROVED: ["good", "Approved"], PENDING: ["warn", "Waiting for approval"], SUSPENDED: ["bad", "Suspended"], NOT_JOINED: ["rest", "Not joined"] } as const;

export function OverviewPage() {
  return (
    <>
      <h1 className="mb-4 text-2xl font-semibold">Overview</h1>
      <div className="grid items-start gap-4 lg:grid-cols-[1.35fr_1fr]">
        <Banks />
        <CostPanel />
      </div>
      <Failures />
    </>
  );
}

function Banks() {
  const { data, error, reload } = useLive<Bank[]>("/admin/banks");
  const { busy, problem, run } = useAction();
  if (!data) return <Waiting error={error} />;

  const change = (path: string, status: "APPROVED" | "SUSPENDED") => run(async () => {
    await api(path, "PUT", { status });
    reload();
  });
  return (
    <section className="panel">
      <h2 className="panel-title">Banks</h2>
      {(problem || error) && <p role="alert" className="px-4 pt-3 text-bad-ink">{problem || error?.message}</p>}
      <ul className="divide-y divide-line">
        {data.map((bank) => {
          const [tone, label] = ACCESS[bank.status];
          return (
            <li key={bank.id} className="px-4 py-3">
              <div className="flex min-h-9 flex-wrap items-center gap-x-4 gap-y-2">
                <span className="w-full font-medium sm:w-44">{bank.name}</span>
                <Status tone={tone}>{label}</Status>
                <span className="ml-auto">
                  {bank.status === "APPROVED" && <button className="button" disabled={busy} onClick={() => change(`/admin/banks/${bank.id}`, "SUSPENDED")}>Suspend</button>}
                  {bank.status === "SUSPENDED" && <button className="button" disabled={busy} onClick={() => change(`/admin/banks/${bank.id}`, "APPROVED")}>Let back in</button>}
                </span>
              </div>
              {bank.officers.map((officer) => (
                <div key={officer.id} className="mt-1 flex min-h-9 flex-wrap items-center gap-x-3 gap-y-1 text-sm text-soft">
                  <span>{officer.name}, {officer.email}{officer.status === "SUSPENDED" && " (suspended)"}</span>
                  {officer.status !== "APPROVED" && <button className="button button-main ml-auto" disabled={busy} onClick={() => change(`/admin/officers/${officer.id}`, "APPROVED")}>Approve</button>}
                </div>
              ))}
            </li>
          );
        })}
      </ul>
      <p className="border-t border-line px-4 py-3 text-sm text-soft">Suspending a bank only closes its portal. The AI goes on protecting its customers.</p>
    </section>
  );
}

function CostPanel() {
  const { data, error } = useLive<Costs>(useRunPath("/admin/costs"));
  const { data: cases } = useLive<CaseOverview[]>(useRunPath("/admin/cases"));
  if (!data) return <Waiting error={error} />;
  const inCases = cases?.reduce((total, item) => total + item.cost_usd, 0) ?? 0;
  return (
    <section className="panel">
      <h2 className="panel-title">LLM cost</h2>
      <dl className="grid grid-cols-3 gap-4 p-4">
        <div><dt className="text-sm text-soft">This run</dt><dd className="text-xl font-semibold">{dollars(data.this_run)}</dd><dd className="text-sm text-soft">{count(data.tokens)} tokens</dd></div>
        <div><dt className="text-sm text-soft">Average case</dt><dd className="text-xl font-semibold">{cases?.length ? dollars(inCases / cases.length) : "No cases"}</dd></div>
        <div><dt className="text-sm text-soft">All runs</dt><dd className="text-xl font-semibold">{dollars(data.all_runs)}</dd><dd className="text-sm text-soft">{count(data.all_tokens)} tokens</dd></div>
      </dl>
      <table className="w-full border-t border-line text-sm">
        <thead className="table-head"><tr><th>Used for</th><th className="text-right">Calls</th><th className="text-right">Tokens</th><th className="text-right">Cost</th></tr></thead>
        <tbody className="divide-y divide-line">
          {data.by_purpose.map((row) => (
            <tr key={row.purpose + row.model}><td className="px-4 py-2">{words(row.purpose)}</td><td className="px-4 py-2 text-right tabular-nums">{row.calls}</td><td className="px-4 py-2 text-right tabular-nums">{count(row.tokens)}</td><td className="px-4 py-2 text-right tabular-nums">{dollars(row.cost_usd)}</td></tr>
          ))}
        </tbody>
      </table>
      <p className="border-t border-line px-4 py-3 text-sm text-soft">{data.calls} calls, {data.failed} failed, {(data.average_ms / 1000).toFixed(1)} s each on average. The Cases page shows the cost of each case.{data.unpriced > 0 && ` The cost leaves out ${count(data.unpriced)} calls to models whose price we don't know.`}</p>
    </section>
  );
}

function Failures() {
  const { data, error } = useLive<Activity[]>(useRunPath("/admin/activity?failed=true"));
  if (!data) return <Waiting error={error} />;
  return (
    <section className="panel mt-4">
      <h2 className="panel-title">What failed in this run</h2>
      {data.length === 0 ? <p className="p-4 text-soft">Nothing has failed.</p> : (
        <ul className="divide-y divide-line">
          {data.map((step) => (
            <li key={step.id} className="grid gap-x-4 px-4 py-3 sm:grid-cols-[3.5rem_1fr_auto]">
              <time className="text-soft tabular-nums">{time(step.at)}</time>
              <p><span className="font-medium">{step.title}</span> <span className="text-soft">{step.detail}</span></p>
              {step.case_id && <Link className="link" to={`/cases/${step.case_id}`}>Open case</Link>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
