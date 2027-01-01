import type { CaseOverview, Freeze } from "../types";
import { words } from "../format";

type Tone = "good" | "warn" | "bad" | "rest";
const ICONS: Record<Tone, string> = { good: "✓", warn: "!", bad: "×", rest: "•" };
const COLORS: Record<Tone, string> = { good: "bg-good text-white", warn: "bg-warn text-ink", bad: "bg-bad text-white", rest: "bg-rest text-ink" };

export function Status({ tone, children }: { tone: Tone; children: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-sm whitespace-nowrap">
      <span aria-hidden className={`grid size-4 place-items-center rounded-full text-[11px] leading-none font-semibold ${COLORS[tone]}`}>{ICONS[tone]}</span>
      {children}
    </span>
  );
}

const OUTCOMES: Record<string, [Tone, string]> = {
  RECOVERED: ["good", "Recovered"], PARTIAL: ["warn", "Partly recovered"], LOST: ["bad", "Lost"], REJECTED: ["rest", "No theft found"],
  DUPLICATE: ["rest", "Duplicate"], RELEASED: ["good", "Released"], RELEASE_REFUSED: ["rest", "Freeze kept"],
};

export function CaseStatus({ item }: { item: CaseOverview }) {
  if (item.outcome) {
    const [tone, label] = item.kind === "RELEASE" && item.outcome === "REJECTED" ? (["rest", "Nothing was frozen"] as const) : (OUTCOMES[item.outcome] ?? ["rest", words(item.outcome)]);
    return <Status tone={tone}>{label}</Status>;
  }
  return item.status === "OPEN" ? <Status tone="warn">In progress</Status> : <Status tone="bad">Not finished</Status>;
}

export function FreezeStatus({ freeze }: { freeze: Freeze }) {
  if (freeze.status === "ACTIVE") return freeze.kind === "TEMPORARY" ? <Status tone="warn">Temporary</Status> : <Status tone="good">Confirmed</Status>;
  return <Status tone={freeze.status === "RELEASED" ? "rest" : freeze.status === "LAPSED" ? "bad" : "warn"}>{words(freeze.status)}</Status>;
}

export const isUrgent = (item: CaseOverview) => item.status === "OPEN" && (item.urgent || item.stolen - item.secured - item.cashed_out > 0);
