import "../taskChain.css";

export function TheaterMask({ favorite, score, busy, onToggle, onRate }: {
  favorite: boolean; score?: number; busy?: boolean; onToggle?: () => void; onRate?: (score: number) => void;
}) {
  const mask = score === 2 ? "extra" : favorite ? "comedy" : "tragedy";
  const next = mask === "tragedy" ? 1 : mask === "comedy" && onRate ? 2 : -1;
  const label = mask === "extra" ? "Extra Comedy" : mask === "comedy" ? "Comedy" : "Tragedy";
  const nextLabel = next === 2 ? "Extra Comedy" : next === 1 ? "Comedy" : "Tragedy";
  return <div className="cl-mask-rating" data-compact="true">
    <button type="button" className="cl-mask-button" data-selected="true" data-mask={mask}
      aria-label={label + " / " + nextLabel} title={label + " / " + nextLabel} disabled={busy}
      onClick={() => onRate ? onRate(next) : onToggle?.()}>
      <img className="cl-mask-face cl-mask-comedy" src="/images/comedy.webp" alt="" draggable={false} />
      <img className="cl-mask-face cl-mask-tragedy" src="/images/tragedy.webp" alt="" draggable={false} />
      {onRate && <img className="cl-mask-face cl-mask-extra" src="/images/extra-comedy.webp" alt="" draggable={false} />}
    </button>
  </div>;
}
