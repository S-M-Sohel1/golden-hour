import { useState, type FormEvent } from "react";
import { api, useLive } from "../api";
import { Waiting } from "../components/Notice";
import { date, time } from "../format";
import type { Notice } from "../types";

export function NoticesPage() {
  const { data, error, reload } = useLive<Notice[]>("/bank/notices", false);
  const [editing, setEditing] = useState<Notice | null>(null);
  const [problem, setProblem] = useState("");
  if (!data) return <Waiting error={error} />;

  const save = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    try {
      await api(editing ? `/bank/notices/${editing.id}` : "/bank/notices", editing ? "PUT" : "POST", Object.fromEntries(new FormData(form)));
      form.reset();
      setEditing(null);
      setProblem("");
      reload();
    } catch (failed) {
      setProblem((failed as Error).message);
    }
  };
  const remove = async (notice: Notice) => {
    await api(`/bank/notices/${notice.id}`, "DELETE");
    setEditing(null);
    reload();
  };

  return (
    <>
      <h1 className="text-2xl font-semibold">Our notices</h1>
      <p className="mb-4 max-w-3xl text-soft">The next answer to a customer's question already uses what you write here. A notice never changes what may be frozen or released: only bank documents do that.</p>
      <div className="grid items-start gap-4 md:grid-cols-[1fr_24rem]">
        {data.length === 0 ? <Waiting empty="No notices yet. Add one when your bank has news for customers, such as new opening hours." /> : (
          <ul className="panel divide-y divide-line">
            {data.map((notice) => (
              <li key={notice.id} className="p-4">
                <p className="font-semibold">{notice.title}</p>
                <p className="whitespace-pre-line">{notice.body}</p>
                <p className="mt-2 flex flex-wrap items-center gap-3 text-sm text-soft">
                  Saved {date(notice.updated_at)}, {time(notice.updated_at)}
                  <button className="text-brand underline" onClick={() => setEditing(notice)}>Replace</button>
                  <button className="text-bad-ink underline" onClick={() => remove(notice)}>Remove</button>
                </p>
              </li>
            ))}
          </ul>
        )}
        <form key={editing?.id ?? "new"} onSubmit={save} className="panel space-y-3 p-4">
          <h2 className="font-semibold">{editing ? "Replace this notice" : "Add a notice"}</h2>
          <label className="block">Title<input className="field mt-1" name="title" minLength={2} maxLength={120} defaultValue={editing?.title} required /></label>
          <label className="block">What customers should know<textarea className="field mt-1" name="body" rows={5} minLength={2} maxLength={1500} defaultValue={editing?.body} required /></label>
          {problem && <p role="alert" className="text-bad-ink">{problem}</p>}
          <button className="button button-main">{editing ? "Save changes" : "Add notice"}</button>{" "}
          {editing && <button type="button" className="button" onClick={() => setEditing(null)}>Cancel</button>}
        </form>
      </div>
    </>
  );
}
