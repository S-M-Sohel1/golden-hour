import { useState } from "react";
import { time } from "../format";
import type { Step } from "../types";

export const MARKS: Record<string, string> = { FREEZE: "bg-good", RELEASE: "bg-good", CLOSE: "bg-ink", DECISION: "bg-brand", RULE: "bg-warn", RETRY: "bg-warn", WARNING: "bg-warn" };

const LONG = 320;

/** Long texts, such as the closing report, start folded so the steps stay easy to follow. */
function Detail({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  const long = text.length > LONG;
  return (
    <>
      <p className={`whitespace-pre-line text-soft first-letter:uppercase ${long && !open ? "line-clamp-4" : ""}`}>{text}</p>
      {long && <button className="link text-sm" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Show less" : "Show all of it"}</button>}
    </>
  );
}

export function Timeline({ steps }: { steps: Step[] }) {
  const [problemsOnly, setProblemsOnly] = useState(false);
  const problems = steps.filter((step) => step.failed).length;
  const shown = problemsOnly ? steps.filter((step) => step.failed) : steps;
  return (
    <section className="panel">
      <div className="panel-title flex items-center justify-between">
        <h2>Every step, in order</h2>
        {problems > 0 && <button className="link text-sm font-normal" aria-pressed={problemsOnly} onClick={() => setProblemsOnly(!problemsOnly)}>{problemsOnly ? "Show all steps" : `Show ${problems} problem${problems > 1 ? "s" : ""}`}</button>}
      </div>
      <ol className="p-4">
        {shown.map((step) => (
          <li key={step.id} className="grid grid-cols-[3rem_1rem_1fr] gap-x-2">
            <time className="text-sm leading-6 text-soft tabular-nums">{time(step.at)}</time>
            <span aria-hidden className="flex flex-col items-center">
              <span className={`mt-1.5 size-2.5 shrink-0 rounded-full ${step.failed ? "bg-bad" : (MARKS[step.kind] ?? "bg-rest")}`} />
              <span className="w-px grow bg-line" />
            </span>
            <div className="min-w-0 pb-4">
              <p className="font-medium">{step.title}{step.failed && <span className="ml-2 text-sm text-bad-ink">× Problem</span>}</p>
              {step.detail && <Detail text={step.detail} />}
              {(step.documents.length > 0 || step.evidence.length > 0) && (
                <p className="mt-0.5 font-mono text-[13px] break-words text-soft">{[...step.documents, ...step.evidence].join("  ")}</p>
              )}
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}
