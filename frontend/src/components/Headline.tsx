import { taka, time } from "../format";
import { BANKS, type CaseDetails } from "../types";

const bankName = (id: string) => BANKS.find(([bank]) => bank === id)?.[1] ?? id;
const HIDDEN = "Shown only to the customer's own bank.";

/** What happened in one line, in a few sentences, and as a bar. It uses only what the server sent to this bank. */
export function Headline({ item }: { item: CaseDetails }) {
  const banks = [...new Set(item.map.flatMap((hop) => [hop.from_bank, hop.to_bank]))].filter((id) => BANKS.some(([bank]) => bank === id)).map(bankName); // Cash is a stop on the map, but not a bank.
  return (
    <div className="mb-5">
      <h1 className="text-[1.75rem] leading-tight font-semibold tracking-tight text-balance sm:text-4xl">{item.kind === "THEFT" ? theft(item) : release(item)}</h1>
      <p className="mt-3 max-w-2xl text-base sm:text-lg">
        {item.summary !== HIDDEN && item.summary}
        {item.outcome !== "REJECTED" && banks.length > 1 && ` The money went through ${banks.slice(0, -1).join(", ")} and ${banks.at(-1)}.`}
      </p>
      {item.kind === "THEFT" && item.outcome !== "REJECTED" && <HeldBar item={item} />}
    </div>
  );
}

export function theft(item: CaseDetails): string {
  const held = Math.min(item.stolen, item.secured + item.temporary);
  const open = item.status === "OPEN";
  if (!item.stolen) return open ? "A theft was reported. The payment isn't found yet." : "A theft was reported, but no stolen payment was found.";
  if (item.outcome === "REJECTED") return `${taka(item.stolen)} was reported stolen. We found no theft.`;
  const start = `${taka(item.stolen)} was ${item.outcome ? "" : "reported "}stolen.`;
  if (!held) return `${start} ${open ? "Nothing is frozen yet." : "None of it was frozen."}`;
  if (held < item.stolen) return `${start} ${taka(held)} ${open ? "is frozen so far" : "was frozen"}.`;
  if (open) return `${start} All of it is frozen${item.temporary ? " for now" : ""}.`;
  const minutes = minutesToFreeze(item);
  return `${start} All of it was frozen${minutes ? ` in ${minutes} minute${minutes > 1 ? "s" : ""}` : ""}.`;
}

/** From the first report to the last new freeze, by the city's clock as the page shows it. */
function minutesToFreeze(item: CaseDetails): number {
  const last = item.steps.filter((step) => step.kind === "FREEZE" && step.title.startsWith("Froze ")).at(-1);
  const minute = (at: string) => Math.floor(new Date(at).getTime() / 60000);
  return last ? minute(last.at) - minute(item.opened_at) : 0;
}

function release(item: CaseDetails): string {
  if (item.outcome === "RELEASED") return "The frozen money was given back.";
  if (item.outcome === "RELEASE_REFUSED") return "The money stays frozen.";
  if (item.outcome) return "A customer asked for frozen money back, but nothing was frozen.";
  return item.status === "OPEN" ? "A customer asks for frozen money back. We are checking." : "A customer asked for frozen money back. The run ended first.";
}

function HeldBar({ item }: { item: CaseDetails }) {
  const held = new Map<string, { bank: string; temporary: boolean; amount: number }>();
  for (const freeze of item.freezes.filter((f) => f.status === "ACTIVE" || f.status === "UNDER_REVIEW")) {
    const temporary = freeze.kind === "TEMPORARY", key = freeze.bank + temporary;
    held.set(key, { bank: freeze.bank, temporary, amount: (held.get(key)?.amount ?? 0) + freeze.amount });
  }
  const free = Math.max(0, item.stolen - item.secured - item.temporary);
  const taken = Math.min(item.cashed_out, free);
  const parts = [
    ...[...held.values()].map((h) => ({ label: `${h.temporary ? "Held for now" : "Frozen"} at ${bankName(h.bank)}`, amount: h.amount, color: h.temporary ? "bg-warn text-ink" : "bg-brand text-white" })),
    { label: "Taken out", amount: taken, color: "bg-bad-ink text-white" },
    { label: item.status === "OPEN" ? "Not held yet" : "Not held", amount: free - taken, color: "bg-rest text-ink" },
  ].filter((part) => part.amount > 0);
  if (!parts.length) return null;
  return (
    <ul className="mt-5 flex flex-col gap-0.5 sm:flex-row" aria-label="Where the stolen money is now">
      {parts.map((part) => (
        <li key={part.label} style={{ flexGrow: part.amount }} className={`px-3.5 py-2 sm:min-w-36 sm:basis-0 ${part.color}`}>
          <span className="block font-semibold">{taka(part.amount)}</span>
          <span className="block text-sm">{part.label}</span>
        </li>
      ))}
    </ul>
  );
}

export const openedAndClosed = (item: CaseDetails) => `Opened ${time(item.opened_at)}${item.closed_at ? `, closed ${time(item.closed_at)}` : ""}`;
