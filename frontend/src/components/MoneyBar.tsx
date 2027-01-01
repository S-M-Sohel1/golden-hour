import { taka } from "../format";
import type { CaseOverview } from "../types";

/** Where the stolen money is now: one whole, split into parts. */
function partsOf(item: CaseOverview) {
  const cashed = Math.min(item.cashed_out, Math.max(0, item.stolen - item.secured - item.temporary));
  const rest = Math.max(0, item.stolen - item.secured - item.temporary - cashed);
  return [
    { name: "Frozen", amount: item.secured, color: "bg-good text-white" },
    { name: "Held for now", amount: item.temporary, color: "bg-warn text-ink" },
    { name: "Taken out", amount: cashed, color: "bg-bad text-white" },
    { name: item.status === "OPEN" ? "Not held yet" : "Not held", amount: rest, color: "bg-rest text-ink" },
  ].filter((part) => part.amount > 0);
}

export function MoneyBar({ item, tall = false }: { item: CaseOverview; tall?: boolean }) {
  const parts = partsOf(item);
  if (!item.stolen) return item.kind === "THEFT" && <span className="text-sm text-soft">No transfer found</span>;
  const label = parts.map((part) => `${part.name}: ${taka(part.amount)}`).join(", ");
  return (
    <div>
      <div role="img" aria-label={label} className={`flex gap-0.5 ${tall ? "h-7" : "h-2"}`}>
        {parts.map((part) => (
          <div key={part.name} title={`${part.name}: ${taka(part.amount)}`} style={{ flexGrow: part.amount, flexBasis: 0 }} className={`min-w-1 overflow-hidden rounded ${part.color} ${tall ? "px-2 text-sm leading-7 whitespace-nowrap" : ""}`}>
            {tall && part.amount / item.stolen > 0.15 && taka(part.amount)}
          </div>
        ))}
      </div>
      <p className="mt-1.5 flex flex-wrap gap-x-4 text-sm text-soft">
        {parts.map((part) => (
          <span key={part.name} className="inline-flex items-center gap-1.5">
            <span aria-hidden className={`size-2.5 rounded-sm ${part.color}`} />
            {part.name}{(!tall || part.amount / item.stolen <= 0.15) && ` ${taka(part.amount)}`}
          </span>
        ))}
      </p>
    </div>
  );
}
