/** The signs behind a score, one per line with its points. Other text stays as it is. */
export function Reasons({ text }: { text: string }) {
  const signs = text.split("; ").map((sign) => sign.match(/^(.+) \(([+-]\d+)\)\.?$/));
  if (signs.some((sign) => !sign)) return <p className="text-sm text-soft first-letter:uppercase">{text}</p>;
  return (
    <ul className="mt-1.5 space-y-0.5 text-sm text-soft">
      {signs.map((sign, index) => (
        <li key={index} className="flex gap-3">
          <span className="w-6 shrink-0 text-right font-medium text-ink tabular-nums">{sign![2]}</span>
          <span className="first-letter:uppercase">{sign![1]}</span>
        </li>
      ))}
    </ul>
  );
}
