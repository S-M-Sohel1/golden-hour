import { useState } from "react";
import { Link } from "react-router-dom";
import { useLive } from "../api";
import { MoneyBar } from "../components/MoneyBar";
import { Waiting } from "../components/Notice";
import { useRunPath } from "../components/Shell";
import { CaseStatus, isUrgent, Status } from "../components/Status";
import { dollars, taka, time } from "../format";
import type { CaseOverview, User } from "../types";

const FILTERS: Record<string, (item: CaseOverview) => boolean> = {
  All: () => true,
  "Needs attention": (item) => isUrgent(item) || item.unsure.length > 0,
  Open: (item) => item.status === "OPEN",
  Closed: (item) => item.status !== "OPEN",
};

export function CasesPage({ user }: { user: User }) {
  const { data, error } = useLive<CaseOverview[]>(useRunPath(user.role === "ADMIN" ? "/admin/cases" : "/bank/cases"));
  const [filter, setFilter] = useState("All");
  if (!data) return <Waiting error={error} />;

  const shown = data.filter(FILTERS[filter]).sort((a, b) => Number(isUrgent(b)) - Number(isUrgent(a)));
  const sum = (key: "stolen" | "secured" | "cashed_out") => data.reduce((total, item) => total + item[key], 0);
  return (
    <>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">{user.bank ? `Cases that involve ${user.bank}` : "Cases at every bank"}</h1>
          <p className="text-soft"><Sum amount={sum("stolen")} /> reported stolen, <Sum amount={sum("secured")} /> frozen, <Sum amount={sum("cashed_out")} /> taken out</p>
        </div>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Filter cases">
          {Object.keys(FILTERS).map((name) => (
            <button key={name} aria-pressed={filter === name} onClick={() => setFilter(name)} className={`button ${filter === name ? "button-main" : ""}`}>{name} {data.filter(FILTERS[name]).length}</button>
          ))}
        </div>
      </div>
      {error && <Waiting error={error} />}
      {shown.length === 0 ? <Waiting empty={data.length ? "No cases match this filter." : "No cases yet. They appear here as soon as a customer reports something."} /> : (
        <ul className="panel divide-y divide-line">
          {shown.map((item) => <CaseRow key={item.id} item={item} showCost={user.role === "ADMIN"} />)}
        </ul>
      )}
    </>
  );
}

const Sum = ({ amount }: { amount: number }) => <strong className="font-semibold whitespace-nowrap text-ink">{taka(amount)}</strong>;

function CaseRow({ item, showCost }: { item: CaseOverview; showCost: boolean }) {
  return (
    <li>
      <Link to={`/cases/${item.id}`} className="grid gap-x-6 gap-y-3 px-4 py-4 transition-colors hover:bg-page/60 md:grid-cols-[1fr_22rem_10rem]">
        <div className="min-w-0">
          <p className="flex flex-wrap items-center gap-x-3">
            <span className="font-semibold">{item.kind === "THEFT" ? "Theft" : "Release request"} {item.city_case_id}</span>
            <span className="text-sm text-soft">{time(item.opened_at)} · {item.banks.join(", ")}{showCost && ` · LLM ${dollars(item.cost_usd)}`}</span>
          </p>
          <p className="mt-0.5 line-clamp-2">{item.summary}</p>
          {item.unsure.length > 0 && <p className="mt-1 text-sm text-warn-ink">Not sure: {item.unsure.join(" ")}</p>}
        </div>
        <div className="empty:hidden md:empty:block">
          {item.stolen > 0 && <p className="mb-1.5 font-medium">{taka(item.stolen)}</p>}
          <MoneyBar item={item} />
        </div>
        <div className="flex flex-wrap gap-x-4 gap-y-1 md:flex-col md:items-start">
          <CaseStatus item={item} />
          {isUrgent(item) && <Status tone="bad">Urgent</Status>}
        </div>
      </Link>
    </li>
  );
}
