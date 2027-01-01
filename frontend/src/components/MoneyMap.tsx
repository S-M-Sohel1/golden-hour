import { useLayoutEffect, useRef, useState } from "react";
import { taka, time } from "../format";
import type { Hop } from "../types";

const BOX = { width: 176, height: 58, across: 260, down: 84 };
const TREE = { indent: 22, down: 70, widest: 440 };

interface Place { key: string; name: string; bank: string; frozen: number; column: number; x: number; y: number }
interface Flow { from: string; to: string; amount: number; hops: Hop[] }

/** The path of the stolen money: from left to right, or from top to bottom where that doesn't fit. */
export function MoneyMap({ hops }: { hops: Hop[] }) {
  const frame = useRef<HTMLDivElement>(null);
  const [room, setRoom] = useState(0);
  useLayoutEffect(() => {
    const watch = new ResizeObserver(([entry]) => setRoom(entry.contentRect.width));
    watch.observe(frame.current!);
    return () => watch.disconnect();
  }, []);

  const flows = join(hops);
  const places = arrange(hops, flows);
  const fits = Math.max(...places.map((p) => p.x)) + BOX.width + 2 <= room;
  const name = (key: string) => places.find((place) => place.key === key)!.name;
  return (
    <div ref={frame} className="p-4">
      {!hops.length && <p className="text-soft">No movement of money has been traced in this case.</p>}
      {hops.length > 0 && room > 0 && (
        <div role="img" aria-label={flows.map((f) => `${taka(f.amount)} from ${name(f.from)} to ${name(f.to)}`).join("; ")}>
          {fits ? <Across places={places} flows={flows} /> : <Down places={places} flows={flows} width={Math.min(room, TREE.widest)} />}
        </div>
      )}
    </div>
  );
}

function Across({ places, flows }: { places: Place[]; flows: Flow[] }) {
  const at = new Map(places.map((place) => [place.key, place]));
  const largest = Math.max(...flows.map((f) => f.amount));
  const lines = flows.map((flow) => {
    const from = at.get(flow.from)!;
    const to = at.get(flow.to)!;
    return { flow, x1: from.x + BOX.width, y1: from.y + BOX.height / 2, x2: to.x, y2: to.y + BOX.height / 2 };
  });
  return (
    <svg width={Math.max(...places.map((p) => p.x)) + BOX.width + 2} height={Math.max(...places.map((p) => p.y)) + BOX.height + 2}>
      {lines.map(({ flow, x1, y1, x2, y2 }) => {
        const bend = Math.max(36, (x2 - x1) / 2);
        return (
          <path key={`${flow.from}-${flow.to}`} d={`M${x1} ${y1} C${x1 + bend} ${y1} ${x2 - bend} ${y2} ${x2} ${y2}`} fill="none" stroke="var(--color-rest)" strokeWidth={2 + 8 * (flow.amount / largest)}>
            <title>{flow.hops.map((hop) => `${time(hop.at)}  ${taka(hop.amount)}  ${hop.ref}`).join("\n")}</title>
          </path>
        );
      })}
      {lines.map(({ flow, x1, y1, x2, y2 }) => {
        // Lines lie apart where they start or end alone, so the amount stands there.
        const joins = flows.filter((f) => f.to === flow.to).length > 1;
        const spot = joins ? { x: x1 + 8, y: y1 - 10 } : { x: x2 - 8, y: y2 - 10, textAnchor: "end" as const };
        return <text key={`${flow.from}-${flow.to}`} {...spot} paintOrder="stroke" stroke="white" strokeWidth={5} className="fill-ink text-[13px]">{taka(flow.amount)}</text>;
      })}
      {places.map((place) => <Account key={place.key} place={place} width={BOX.width} />)}
    </svg>
  );
}

/** For narrow screens: one account per row, set in under the account that paid it. */
function Down({ places, flows, width }: { places: Place[]; flows: Flow[]; width: number }) {
  const rows = inOrder(places, flows).map((place, row) => ({ ...place, x: place.column * TREE.indent, y: row * TREE.down }));
  const at = new Map(rows.map((place) => [place.key, place]));
  return (
    <svg width={width} height={(rows.length - 1) * TREE.down + BOX.height + 2}>
      {flows.map((flow) => {
        const from = at.get(flow.from)!;
        const to = at.get(flow.to)!;
        return <path key={`${flow.from}-${flow.to}`} d={`M${from.x + TREE.indent / 2} ${from.y + BOX.height} V${to.y + BOX.height / 2} H${to.x}`} fill="none" stroke="var(--color-rest)" strokeWidth={3} />;
      })}
      {rows.map((place) => <Account key={place.key} place={place} width={width - place.x - 2} received={flows.reduce((sum, f) => sum + (f.to === place.key ? f.amount : 0), 0)} />)}
    </svg>
  );
}

function Account({ place, width, received = 0 }: { place: Place; width: number; received?: number }) {
  const cash = place.name === "CASH";
  const color = cash ? "var(--color-bad)" : place.frozen ? "var(--color-good)" : "var(--color-line)";
  const note = cash ? "× Taken out" : place.frozen ? `✓ ${taka(place.frozen)} frozen` : place.column === 0 ? "Victim" : place.name.startsWith("an account") ? "Another bank's account" : place.bank;
  return (
    <g transform={`translate(${place.x + 1} ${place.y + 1})`}>
      <rect width={width} height={BOX.height} rx={6} fill="white" stroke={color} strokeWidth={cash || place.frozen ? 2 : 1} />
      <text x={12} y={24} className={`fill-ink text-sm font-medium ${/^\w+-\d/.test(place.name) ? "font-mono" : ""}`}>{cash ? "Cash" : place.name.replace("an account at ", "Account at ")}</text>
      <text x={12} y={44} className="fill-soft text-[13px]">{note}</text>
      {received > 0 && <text x={width - 12} y={24} textAnchor="end" className="fill-ink text-[13px]">{taka(received)}</text>}
    </g>
  );
}

/** Every account after the accounts that paid it. Accounts that paid each other in a circle come last. */
function inOrder(places: Place[], flows: Flow[]): Place[] {
  const order: Place[] = [];
  const placed = (key: string) => order.some((place) => place.key === key);
  const add = (place: Place) => {
    if (placed(place.key) || flows.some((f) => f.to === place.key && !placed(f.from))) return;
    order.push(place);
    for (const flow of flows) if (flow.from === place.key) add(places.find((p) => p.key === flow.to)!);
  };
  places.forEach(add);
  return [...order, ...places.filter((place) => !placed(place.key))];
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
