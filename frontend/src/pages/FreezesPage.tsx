import { Link } from "react-router-dom";
import { useLive } from "../api";
import { Waiting } from "../components/Notice";
import { useRunPath } from "../components/Shell";
import { FreezeStatus } from "../components/Status";
import { taka } from "../format";
import type { Freeze } from "../types";
import { AccountName } from "./CasePage";

export function FreezesPage() {
  const { data, error } = useLive<(Freeze & { case_id: number })[]>(useRunPath("/bank/freezes"));
  if (!data) return <Waiting error={error} />;
  return (
    <>
      <h1 className="mb-4 text-2xl font-semibold">Freezes at our bank</h1>
      {data.length === 0 ? <Waiting empty="The system has frozen nothing at your bank in this run." /> : (
        <div className="panel overflow-x-auto">
          <table className="w-full min-w-160">
            <thead className="table-head"><tr><th>Freeze</th><th>Account</th><th className="text-right">Amount</th><th>State</th><th>Rule</th><th>Case</th></tr></thead>
            <tbody className="divide-y divide-line">
              {data.map((freeze) => (
                <tr key={freeze.freeze_id}>
                  <td className="cell font-mono text-sm">{freeze.freeze_id}</td>
                  <td className="cell"><AccountName name={freeze.account} /></td>
                  <td className="cell text-right tabular-nums">{taka(freeze.amount)}</td>
                  <td className="cell"><FreezeStatus freeze={freeze} /></td>
                  <td className="cell font-mono text-sm">{freeze.basis}</td>
                  <td className="cell"><Link className="text-brand underline" to={`/cases/${freeze.case_id}`}>Open case</Link></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
