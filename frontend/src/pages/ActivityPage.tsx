import { Link } from "react-router-dom";
import { useLive } from "../api";
import { Waiting } from "../components/Notice";
import { useRunPath } from "../components/Shell";
import { time } from "../format";
import type { Activity } from "../types";

export function ActivityPage() {
  const { data, error } = useLive<Activity[]>(useRunPath("/admin/activity"));
  if (!data) return <Waiting error={error} />;
  return (
    <>
      <h1 className="text-2xl font-semibold">Activity at every bank</h1>
      <p className="mb-4 text-soft">The latest 100 steps, newest first.</p>
      {data.length === 0 ? <Waiting empty="Nothing has happened in this run yet." /> : (
        <div className="panel overflow-x-auto">
          <table className="w-full min-w-180">
            <thead className="table-head"><tr><th>Time</th><th>What happened</th><th>Banks</th><th>Case</th></tr></thead>
            <tbody className="divide-y divide-line">
              {data.map((step) => (
                <tr key={step.id}>
                  <td className="cell text-soft tabular-nums">{time(step.at)}</td>
                  <td className="cell"><span className="font-medium">{step.title}</span>{step.failed && <span className="ml-2 text-sm text-bad-ink">× Problem</span>}<p className="line-clamp-2 text-soft">{step.detail}</p></td>
                  <td className="cell">{step.banks?.join(", ")}</td>
                  <td className="cell">{step.case_id && <Link className="text-brand underline" to={`/cases/${step.case_id}`}>Open</Link>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
