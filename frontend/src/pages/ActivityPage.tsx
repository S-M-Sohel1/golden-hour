import { useState } from "react";
import { Link } from "react-router-dom";
import { useLive } from "../api";
import { Waiting } from "../components/Notice";
import { useRunPath } from "../components/Shell";
import { MARKS } from "../components/Timeline";
import { time } from "../format";
import { BANKS, type Activity } from "../types";

export function ActivityPage() {
  const [bank, setBank] = useState("");
  const [problemsOnly, setProblemsOnly] = useState(false);
  const { data, error } = useLive<Activity[]>(useRunPath(`/admin/activity?failed=${problemsOnly}${bank && `&bank=${bank}`}`));
  const chosen = bank || problemsOnly;
  return (
    <>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Activity at every bank</h1>
          <p className="text-soft">The latest 100 steps, newest first.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button className={`button ${problemsOnly ? "button-main" : ""}`} aria-pressed={problemsOnly} onClick={() => setProblemsOnly(!problemsOnly)}>Problems only</button>
          <select className="button" aria-label="Bank" value={bank} onChange={(e) => setBank(e.target.value)}>
            <option value="">All banks</option>
            {BANKS.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
          </select>
        </div>
      </div>
      {(error || !data) && <Waiting error={error} />}
      {data?.length === 0 && <Waiting empty={chosen ? "No step matches this choice." : "Nothing has happened in this run yet."} />}
      {data && data.length > 0 && (
        <ul className="panel divide-y divide-line">
          {data.map((step) => (
            <li key={step.id} className="grid grid-cols-[3rem_1fr] gap-x-3 px-4 py-2.5 md:grid-cols-[3rem_1fr_11rem_5.5rem] md:gap-x-6">
              <time className="text-soft tabular-nums">{time(step.at)}</time>
              <div className="min-w-0">
                <p className="font-medium"><span aria-hidden className={`mr-2 inline-block size-2.5 rounded-full ${step.failed ? "bg-bad" : (MARKS[step.kind] ?? "bg-rest")}`} />{step.title}{step.failed && <span className="ml-2 text-sm text-bad-ink">× Problem</span>}</p>
                <p className="line-clamp-2 text-sm text-soft first-letter:uppercase">{step.detail}</p>
              </div>
              <div className="col-start-2 flex items-center justify-between gap-4 text-sm md:contents">
                <span className="text-soft">{step.banks?.join(", ")}</span>
                {step.case_id && <Link className="link shrink-0 self-start" to={`/cases/${step.case_id}`}>Open case</Link>}
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
