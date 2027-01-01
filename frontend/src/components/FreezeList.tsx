import { Link } from "react-router-dom";
import { taka } from "../format";
import { AccountName } from "../pages/CasePage";
import type { Freeze } from "../types";
import { FreezeStatus } from "./Status";

export function FreezeList({ freezes }: { freezes: (Freeze & { case_id?: number })[] }) {
  return (
    <ul className="divide-y divide-line">
      {freezes.map((freeze) => (
        <li key={freeze.freeze_id} className="flex flex-wrap items-baseline justify-between gap-x-4 px-4 py-3">
          <span>{taka(freeze.amount)} in <AccountName name={freeze.account} /></span>
          <FreezeStatus freeze={freeze} />
          <span className="w-full text-sm text-soft">{freeze.freeze_id} under {freeze.basis}</span>
          {freeze.case_id && <Link className="link text-sm" to={`/cases/${freeze.case_id}`}>Open case</Link>}
        </li>
      ))}
    </ul>
  );
}
