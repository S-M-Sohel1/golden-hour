import { useRef, useState } from "react";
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
  const article = useRef<HTMLElement>(null);
  if (!data) return <Waiting error={error} />;

  const wanted = search.toLowerCase();
  const shown = data.filter((d) => `${d.id} ${d.title} ${d.body}`.toLowerCase().includes(wanted));
  const open = shown.find((d) => d.id === chosen) ?? shown[0];
  const choose = (id: string) => {
    setChosen(id);
    // On a phone the text stands below the list, out of sight.
    if (!window.matchMedia("(min-width: 48rem)").matches) requestAnimationFrame(() => article.current?.scrollIntoView());
  };
  return (
    <>
      <h1 className="text-2xl font-semibold">Bank documents</h1>
      <p className="mb-4 text-soft">Our own documents and the city's. They can only be read here: the system follows them as they are.</p>
      <div className="grid items-start gap-4 md:grid-cols-[20rem_1fr]">
        <div className="panel">
          <div className="border-b border-line p-3"><input className="field" type="search" aria-label="Search documents" placeholder="Search documents" value={search} onChange={(e) => setSearch(e.target.value)} /></div>
          <ul className="max-h-[40vh] divide-y divide-line overflow-y-auto md:max-h-[65vh]">
            {shown.map((d) => (
              <li key={d.id}>
                <button onClick={() => choose(d.id)} aria-current={d === open} className={`w-full cursor-pointer border-l-4 py-2.5 pr-4 pl-3 text-left hover:bg-page ${d === open ? "border-brand bg-page" : "border-transparent"}`}>
                  <span className="font-mono text-sm text-soft">{d.id}{d.replaced && " · replaced"}</span><br />{d.title}
                </button>
              </li>
            ))}
            {shown.length === 0 && <li className="p-4 text-soft">No document contains “{search}”.</li>}
          </ul>
        </div>
        {open && (
          <article ref={article} className="panel document scroll-mt-4 p-4 md:p-6">
            <p className="mb-4 text-sm text-soft">{open.id}, in force from {date(open.effective)}{open.replaced && ". A newer document has replaced it."}</p>
            <Markdown remarkPlugins={[remarkGfm]}>{open.body}</Markdown>
          </article>
        )}
      </div>
    </>
  );
}
