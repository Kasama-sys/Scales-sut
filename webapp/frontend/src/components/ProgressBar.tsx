import { fmtNum } from "../lib/format";

interface Props {
  /** 0–100 */
  value: number;
  /** Accessible name, e.g. "Bed 1 dispensed". */
  label: string;
  /** Text after the percentage, e.g. "of Input". */
  caption?: string;
  compact?: boolean;
}

/** Dispensing progress (Value / Input) with an ARIA progressbar role. */
export function ProgressBar({ value, label, caption, compact = false }: Props) {
  const pct = Math.max(0, Math.min(100, value));
  return (
    <div className={`progress-wrap${compact ? " compact" : ""}`} id={compact ? undefined : "progressWrap"}>
      <div
        className="progress"
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(pct)}
      >
        <div id={compact ? undefined : "progressBar"} style={{ width: `${pct}%` }} />
      </div>
      <div className="progress-caption">
        <b id={compact ? undefined : "pct"}>{fmtNum(value, 0)}%</b>
        {caption && <span>{caption}</span>}
      </div>
    </div>
  );
}
