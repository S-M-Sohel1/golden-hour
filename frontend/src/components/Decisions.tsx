import { useState, type FormEvent } from "react";
import { api, useAction } from "../api";
import { taka, words } from "../format";
import { AccountName } from "../pages/CasePage";
import type { CaseDetails, Suspect } from "../types";
import { Reasons } from "./Reasons";
import { Status } from "./Status";

const VERDICTS = { FREEZE: ["bad", "Part of the theft"], LEAVE: ["good", "Left alone"], UNSURE: ["warn", "Not sure"] } as const;

interface Props { item: CaseDetails; canCorrect: boolean; onCorrected: () => void }

export function Decisions({ item, canCorrect, onCorrected }: Props) {
  return (
    <section className="panel">
      <h2 className="panel-title">Decisions about accounts</h2>
      <ul className="divide-y divide-line">
        {item.suspects.map((suspect, index) => {
          const correction = item.corrections.find((c) => c.account_id === suspect.account);
          return (
            <li key={index} className="px-4 py-3">
              <p className="flex flex-wrap items-baseline justify-between gap-x-4"><span className="font-medium"><AccountName name={suspect.account} /></span><Status tone={VERDICTS[suspect.verdict][0]}>{VERDICTS[suspect.verdict][1]}</Status></p>
              <p className="text-sm text-soft">{taka(suspect.amount)}, score {suspect.score}{suspect.judged && ", weighed by the LLM"}</p>
              <Reasons text={suspect.reason} />
              {correction && <p className="mt-1 text-sm text-warn-ink">An officer corrected this to “{words(correction.should_be)}”: {correction.reason}</p>}
              {canCorrect && suspect.mine && !correction && <CorrectionForm caseId={item.id} suspect={suspect} onDone={onCorrected} />}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function CorrectionForm({ caseId, suspect, onDone }: { caseId: number; suspect: Suspect; onDone: () => void }) {
  const [open, setOpen] = useState(false);
  const { busy, problem, run } = useAction();
  const right = suspect.verdict === "FREEZE" ? "LEAVE" : "FREEZE";

  const send = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const reason = new FormData(event.currentTarget).get("reason");
    run(async () => {
      await api(`/bank/cases/${caseId}/corrections`, "POST", { account: suspect.account, should_be: right, reason });
      onDone();
    });
  };

  if (!open) return <button className="link mt-1 text-sm" onClick={() => setOpen(true)}>This was wrong</button>;
  return (
    <form onSubmit={send} className="mt-2 space-y-2">
      <label className="block text-sm">Why should we {right === "LEAVE" ? "have left this account alone" : "have frozen this account"}?<input className="field mt-1" name="reason" minLength={5} required autoFocus /></label>
      <p className="text-sm text-soft">Later cases with the same signs will take this into account. It doesn't change a case that is closed.</p>
      {problem && <p role="alert" className="text-sm text-bad-ink">{problem}</p>}
      <button className="button button-main" disabled={busy}>{busy ? "Saving…" : "Save correction"}</button> <button type="button" className="button" onClick={() => setOpen(false)}>Cancel</button>
    </form>
  );
}
