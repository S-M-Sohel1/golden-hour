import { useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { useLive } from "../api";
import { Waiting } from "../components/Notice";
import { date } from "../format";
import type { BankDocument } from "../types";

export function DocumentsPage() {
  const { data, error } = useLive<BankDocument[]>("/bank/documents", false);
  const [search, setSearch] = useState("");
  const [chosen, setChosen] = useState("");
  if (!data) return <Waiting error={error} />;

  const wanted = search.toLowerCase();
  const shown = data.filter((d) => `${d.id} ${d.title} ${d.body}`.toLowerCase().includes(wanted));
  const open = shown.find((d) => d.id === chosen) ?? shown[0];
  return (
    <>
      <h1 className="text-2xl font-semibold">Bank documents</h1>
      <p className="mb-4 text-soft">Our own documents and the city's. They can only be read here: the system follows them as they are.</p>
      <div className="grid items-start gap-4 md:grid-cols-[20rem_1fr]">
        <div className="panel">
          <div className="border-b border-line p-3"><input className="field" type="search" aria-label="Search documents" placeholder="Search documents" value={search} onChange={(e) => setSearch(e.target.value)} /></div>
          <ul className="max-h-[65vh] divide-y divide-line overflow-y-auto">
            {shown.map((d) => (
              <li key={d.id}>
                <button onClick={() => setChosen(d.id)} aria-current={d === open} className={`w-full cursor-pointer px-4 py-2.5 text-left hover:bg-page ${d === open ? "bg-page" : ""}`}>
                  <span className="font-mono text-sm text-soft">{d.id}{d.replaced && " · replaced"}</span><br />{d.title}
                </button>
              </li>
            ))}
            {shown.length === 0 && <li className="p-4 text-soft">No document contains “{search}”.</li>}
          </ul>
        </div>
        {open && (
          <article className="panel document p-6">
            <p className="mb-4 text-sm text-soft">{open.id}, in force from {date(open.effective)}{open.replaced && ". A newer document has replaced it."}</p>
            <Markdown remarkPlugins={[remarkGfm]}>{open.body}</Markdown>
          </article>
        )}
      </div>
    </>
  );
}
