import { taka, time } from "../format";
import type { Hop } from "../types";

const BOX = { width: 176, height: 58, across: 292, down: 84 };

interface Place { key: string; name: string; bank: string; frozen: number; column: number; x: number; y: number }
interface Flow { from: string; to: string; amount: number; hops: Hop[] }

/** The path of the stolen money, from left to right. */
export function MoneyMap({ hops }: { hops: Hop[] }) {
  if (!hops.length) return <p className="p-4 text-soft">No movement of money has been traced in this case.</p>;
  const flows = join(hops);
  const places = arrange(hops, flows);
  const at = new Map(places.map((place) => [place.key, place]));
  const width = Math.max(...places.map((p) => p.x)) + BOX.width + 2;
  const height = Math.max(...places.map((p) => p.y)) + BOX.height + 2;
  const largest = Math.max(...flows.map((f) => f.amount));

  return (
    <div className="overflow-x-auto p-4">
      <svg width={width} height={height} role="img" aria-label={flows.map((f) => `${taka(f.amount)} from ${at.get(f.from)!.name} to ${at.get(f.to)!.name}`).join("; ")}>
        {flows.map((flow) => {
          const from = at.get(flow.from)!;
          const to = at.get(flow.to)!;
          const [x1, y1, x2, y2] = [from.x + BOX.width, from.y + BOX.height / 2, to.x, to.y + BOX.height / 2];
          const bend = Math.max(36, (x2 - x1) / 2);
          // Lines lie apart where they start or end alone, so the amount stands there.
          const joins = flows.filter((f) => f.to === flow.to).length > 1;
          return (
            <g key={`${flow.from}-${flow.to}`}>
              <title>{flow.hops.map((hop) => `${time(hop.at)}  ${taka(hop.amount)}  ${hop.ref}`).join("\n")}</title>
              <path d={`M${x1} ${y1} C${x1 + bend} ${y1} ${x2 - bend} ${y2} ${x2} ${y2}`} fill="none" stroke="var(--color-rest)" strokeWidth={2 + 8 * (flow.amount / largest)} />
              <text {...(joins ? { x: x1 + 8, y: y1 - 10 } : { x: x2 - 8, y: y2 - 10, textAnchor: "end" as const })} paintOrder="stroke" stroke="white" strokeWidth={5} className="fill-ink text-[13px]">{taka(flow.amount)}</text>
            </g>
          );
        })}
        {places.map((place) => {
          const cash = place.name === "CASH";
          const color = cash ? "var(--color-bad)" : place.frozen ? "var(--color-good)" : "var(--color-line)";
          const note = cash ? "× Taken out" : place.frozen ? `✓ ${taka(place.frozen)} frozen` : place.column === 0 ? "Victim" : place.name.startsWith("an account") ? "Another bank's account" : place.bank;
          return (
            <g key={place.key} transform={`translate(${place.x + 1} ${place.y + 1})`}>
              <rect width={BOX.width} height={BOX.height} rx={6} fill="white" stroke={color} strokeWidth={cash || place.frozen ? 2 : 1} />
              <text x={12} y={24} className={`fill-ink text-sm font-medium ${/^\w+-\d/.test(place.name) ? "font-mono" : ""}`}>{cash ? "Cash" : place.name.replace("an account at ", "Account at ")}</text>
              <text x={12} y={44} className="fill-soft text-[13px]">{note}</text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

function join(hops: Hop[]): Flow[] {
  const flows = new Map<string, Flow>();
  for (const hop of hops) {
    const id = `${hop.from_key} ${hop.to_key}`;
    const flow = flows.get(id) ?? { from: hop.from_key, to: hop.to_key, amount: 0, hops: [] };
    flows.set(id, { ...flow, amount: flow.amount + hop.amount, hops: [...flow.hops, hop] });
  }
  return [...flows.values()];
}

/** An account stands one column after the last account that paid it. */
function arrange(hops: Hop[], flows: Flow[]): Place[] {
  const places = new Map<string, Place>();
  const add = (key: string, name: string, bank: string, frozen: number) => {
    places.set(key, { key, name, bank, frozen: Math.max(frozen, places.get(key)?.frozen ?? 0), column: 0, x: 0, y: 0 });
  };
  for (const hop of hops) {
    add(hop.from_key, hop.from, hop.from_bank, 0);
    add(hop.to_key, hop.to, hop.to_bank, hop.frozen);
  }
  // Money can come back to an account, so the number of rounds is limited.
  for (let round = 0; round < places.size; round++) {
    for (const flow of flows) {
      const to = places.get(flow.to)!;
      to.column = Math.min(places.size - 1, Math.max(to.column, places.get(flow.from)!.column + 1));
    }
  }
  const used = [...new Set([...places.values()].map((place) => place.column))].sort((a, b) => a - b);
  const filled: number[] = [];
  for (const place of places.values()) {
    place.column = used.indexOf(place.column);
    const row = filled[place.column] ?? 0;
    filled[place.column] = row + 1;
    Object.assign(place, { x: place.column * BOX.across, y: row * BOX.down });
  }
  return [...places.values()];
}
