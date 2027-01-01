import { Link } from "react-router-dom";
import { useLive } from "../api";
import { Waiting } from "../components/Notice";
import { useRunPath } from "../components/Shell";
import { time, words } from "../format";
import type { Message } from "../types";

export function MessagesPage() {
  const { data, error } = useLive<Message[]>(useRunPath("/admin/messages"));
  if (!data) return <Waiting error={error} />;
  return (
    <>
      <h1 className="mb-4 text-2xl font-semibold">Messages from customers</h1>
      {error && <Waiting error={error} />}
      {data.length === 0 ? <Waiting empty="No customer has written in this run yet." /> : (
        <ul className="panel divide-y divide-line">
          {data.map((message) => (
            <li key={message.message_id} className="grid gap-x-6 gap-y-2 px-4 py-4 md:grid-cols-2">
              <div>
                <p className="mb-0.5 text-sm text-soft"><span className="tabular-nums">{time(message.at)}</span> <span className="ml-1 font-medium text-ink">{message.customer_name}</span>, through {message.bank}. Read as: <span className="font-medium text-ink">{words(message.intent)}</span></p>
                <p>{message.text}</p>
              </div>
              <div className="empty:hidden">
                {message.reply && <><p className="mb-0.5 text-sm font-medium">Our answer</p><p>{message.reply}</p></>}
                {message.case_id && <Link className="link" to={`/cases/${message.case_id}`}>Open its case</Link>}
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
