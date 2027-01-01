import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useLive } from "../api";
import { Decisions } from "../components/Decisions";
import { MoneyBar } from "../components/MoneyBar";
import { MoneyMap } from "../components/MoneyMap";
import { Waiting } from "../components/Notice";
import { CaseStatus, FreezeStatus, isUrgent, Status } from "../components/Status";
import { Timeline } from "../components/Timeline";
import { date, dollars, taka, time, words } from "../format";
import type { CaseDetails, User } from "../types";

export function CasePage({ user }: { user: User }) {
  const { id } = useParams();
  const { data: item, error, reload } = useLive<CaseDetails>(`/${user.role === "ADMIN" ? "admin" : "bank"}/cases/${id}`);
  if (!item) return <Waiting error={error} />;

  return (
    <>
      <p className="mb-3"><Link className="text-brand underline" to={`/cases?run=${item.run}`}>All cases in this run</Link></p>
      <div className="mb-5 flex flex-wrap items-center gap-x-5 gap-y-1">
        <h1 className="text-2xl font-semibold">{item.kind === "THEFT" ? "Theft" : "Release request"} {item.city_case_id}{item.stolen > 0 && `, ${taka(item.stolen)}`}</h1>
        <CaseStatus item={item} />
        {isUrgent(item) && <Status tone="bad">Urgent</Status>}
        <span className="text-soft">Opened {time(item.opened_at)}{item.closed_at && `, closed ${time(item.closed_at)}`} · {date(item.opened_at)}</span>
      </div>
      {error && <Waiting error={error} />}
      {item.unsure.length > 0 && <p className="panel mb-4 border-warn bg-warn/10 px-4 py-3"><strong className="font-semibold">Not sure:</strong> {item.unsure.join(" ")}</p>}

      {item.kind === "THEFT" && (
        <section className="panel mb-4">
          <h2 className="panel-title">Where the money is</h2>
          <div className="px-4 pt-4"><MoneyBar item={item} tall /></div>
          <MoneyMap hops={item.map} />
        </section>
      )}

      <div className="grid items-start gap-4 lg:grid-cols-[1.35fr_1fr]">
        <Timeline steps={item.steps} />
        <div className="grid gap-4">
          <Words item={item} />
          {item.suspects.length > 0 && <Decisions item={item} canCorrect={user.role === "OFFICER"} onCorrected={reload} />}
          {item.freezes.length > 0 && (
            <section className="panel">
              <h2 className="panel-title">Freezes</h2>
              <ul className="divide-y divide-line">
                {item.freezes.map((freeze) => (
                  <li key={freeze.freeze_id} className="flex flex-wrap items-baseline justify-between gap-x-4 px-4 py-3">
                    <span>{taka(freeze.amount)} in <AccountName name={freeze.account} /></span>
                    <FreezeStatus freeze={freeze} />
                    <span className="w-full text-sm text-soft">{freeze.freeze_id} under {freeze.basis}</span>
                  </li>
                ))}
              </ul>
            </section>
          )}
          {item.linked.length > 0 && (
            <section className="panel">
              <h2 className="panel-title">Linked cases</h2>
              <ul className="divide-y divide-line">
                {item.linked.map((other, index) => (
                  <li key={index} className="px-4 py-3">
                    Money from {other.case_id ? <Link className="text-brand underline" to={`/cases/${other.case_id}`}>another theft{other.stolen ? ` of ${taka(other.stolen)}` : ""}</Link> : "a case at other banks"} went through {other.shared_accounts.join(", ")}.
                  </li>
                ))}
              </ul>
            </section>
          )}
          {item.documents.length > 0 && (
            <section className="panel">
              <h2 className="panel-title">Bank documents used</h2>
              <ul className="divide-y divide-line">
                {item.documents.map((document) => <li key={document.id} className="px-4 py-2.5"><span className="font-mono text-sm">{document.id}</span> {document.title}</li>)}
              </ul>
            </section>
          )}
          <section className="panel">
            <h2 className="panel-title">LLM cost: {dollars(item.cost_usd)}</h2>
            <ul className="divide-y divide-line text-sm">
              {item.llm_calls.map((call) => (
                <li key={call.purpose + call.model} className="flex justify-between gap-4 px-4 py-2"><span>{words(call.purpose)}, {call.calls}×</span><span className="text-soft">{call.tokens.toLocaleString("en-US")} tokens, {dollars(call.cost_usd)}</span></li>
              ))}
            </ul>
          </section>
        </div>
      </div>
    </>
  );
}

export function AccountName({ name }: { name: string }) {
  return <span className={/^\w+-\d/.test(name) ? "font-mono text-sm" : ""}>{name}</span>;
}

function Words({ item }: { item: CaseDetails }) {
  const [report, setReport] = useState(false);
  return (
    <section className="panel">
      <h2 className="panel-title">What was said</h2>
      <div className="space-y-4 p-4">
        {item.messages.map((message) => (
          <div key={message.id}>
            <p className="text-sm text-soft">{message.customer}, through {message.bank} at {time(message.at)}{message.files > 0 && `, ${message.files} file${message.files > 1 ? "s" : ""}`}</p>
            <p className="whitespace-pre-line">{message.text}</p>
          </div>
        ))}
        {item.message_to_caller && (
          <div className="border-t border-line pt-4">
            <p className="text-sm text-soft">Our final message to the customer</p>
            <p className="whitespace-pre-line">{item.message_to_caller}</p>
          </div>
        )}
        {item.report_to_bank && <button className="text-sm text-brand underline" aria-expanded={report} onClick={() => setReport(!report)}>{report ? "Hide" : "Show"} the report to the banks</button>}
        {report && <p className="text-sm whitespace-pre-line">{item.report_to_bank}</p>}
      </div>
    </section>
  );
}
