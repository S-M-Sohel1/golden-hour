import { useState, type FormEvent } from "react";
import { api, useAction, useLive } from "../api";
import { Waiting } from "../components/Notice";
import { date, time } from "../format";
import type { Notice } from "../types";

export function NoticesPage() {
  const { data, error, reload } = useLive<Notice[]>("/bank/notices", false);
  const { busy, problem, run } = useAction();
  const [editing, setEditing] = useState<Notice | null>(null);
  const [removing, setRemoving] = useState<Notice | null>(null);
  const [done, setDone] = useState("");
  if (!data) return <Waiting error={error} />;

  const finish = (message: string) => {
    setEditing(null);
    setRemoving(null);
    setDone(message);
    reload();
  };
  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const notice = Object.fromEntries(new FormData(form));
    run(async () => {
      await api(editing ? `/bank/notices/${editing.id}` : "/bank/notices", editing ? "PUT" : "POST", notice);
      form.reset();
      finish("Saved. The next answer to a customer can use it.");
    });
  };
  const remove = (notice: Notice) => run(async () => {
    await api(`/bank/notices/${notice.id}`, "DELETE");
    finish("Removed. Answers no longer use it.");
  });

  return (
    <>
      <h1 className="text-2xl font-semibold">Our notices</h1>
      <p className="mb-4 max-w-3xl text-soft">The next answer to a customer's question already uses what you write here. A notice never changes what may be frozen or released: only bank documents do that.</p>
      <p role="status" className={done ? "panel mb-4 border-good px-4 py-3 text-good-ink" : ""}>{done}</p>
      {problem && <p role="alert" className="panel mb-4 border-bad px-4 py-3 text-bad-ink">{problem}</p>}
      <div className="grid items-start gap-4 md:grid-cols-[1fr_24rem]">
        {data.length === 0 ? <Waiting empty="No notices yet. Add one when your bank has news for customers, such as new opening hours." /> : (
          <ul className="panel divide-y divide-line">
            {data.map((notice) => (
              <li key={notice.id} className="p-4">
                <p className="font-semibold">{notice.title}</p>
                <p className="whitespace-pre-line">{notice.body}</p>
                <p className="mt-1 text-sm text-soft">Saved {date(notice.updated_at)}, {time(notice.updated_at)}</p>
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  {removing?.id === notice.id ? (
                    <>
                      <span>Remove this notice for good?</span>
                      <button className="button text-bad-ink" disabled={busy} onClick={() => remove(notice)}>Yes, remove it</button>
                      <button className="button" onClick={() => setRemoving(null)}>Keep it</button>
                    </>
                  ) : (
                    <>
                      <button className="button" onClick={() => setEditing(notice)}>Replace</button>
                      <button className="button text-bad-ink" onClick={() => setRemoving(notice)}>Remove</button>
                    </>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
        <form key={editing?.id ?? "new"} onSubmit={save} className="panel space-y-3 p-4">
          <h2 className="font-semibold">{editing ? "Replace this notice" : "Add a notice"}</h2>
          <label className="block">Title<input className="field mt-1" name="title" minLength={2} maxLength={120} defaultValue={editing?.title} autoFocus={!!editing} required /></label>
          <label className="block">What customers should know<textarea className="field mt-1" name="body" rows={5} minLength={2} maxLength={1500} defaultValue={editing?.body} required /></label>
          <button className="button button-main" disabled={busy}>{busy ? "Saving…" : editing ? "Save changes" : "Add notice"}</button>{" "}
          {editing && <button type="button" className="button" onClick={() => setEditing(null)}>Cancel</button>}
        </form>
      </div>
    </>
  );
}
