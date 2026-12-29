import { fmtDuration, fmtG } from "../lib/format";
import type { ResultRow } from "../types";
import { Icon } from "./Icon";

interface Props {
  rows: ResultRow[];
  /** Admin shows the scale name column; the monitor page does not. */
  showName: boolean;
  /** Fill the remaining height of a flex column and scroll inside (header row stays visible). */
  fill?: boolean;
  /** Text when there are no rows (e.g. "No sessions match the filter"). */
  emptyText?: string;
}

/** Finished sessions (one row per "success"), newest first. */
export function ResultsTable({ rows, showName, fill = false, emptyText = "No finished sessions yet" }: Props) {
  const cols = showName ? 7 : 6;
  return (
    <div className={`card table-wrap${fill ? " results-fill" : ""}`}>
      <table className="results">
        <thead>
          <tr>
            <th scope="col">Time</th>
            {showName && <th scope="col">Scale</th>}
            <th scope="col">User ID</th>
            <th scope="col" className="num">Start weight</th>
            <th scope="col" className="num">Final weight</th>
            <th scope="col" className="num">Dispensed</th>
            <th scope="col" className="num">Duration</th>
          </tr>
        </thead>
        <tbody id="results">
          {rows.length === 0 ? (
            <tr>
              <td colSpan={cols} className="empty">
                <Icon name="inbox" size={22} />
                <div>{emptyText}</div>
              </td>
            </tr>
          ) : (
            rows.map((r, i) => (
              <tr key={r.id ?? `${r.received_at}-${r.serial_number}-${i}`}>
                <td className="time">
                  {r.received_at}
                  {r.pending && (
                    <span className="saving-tag" title="Finished just now. Node-RED saves it to PostgreSQL within 5 minutes.">
                      saving…
                    </span>
                  )}
                </td>
                {showName && (
                  <td className="name">
                    {r.name}
                    <div className="dev-id">SN {r.serial_number}</div>
                  </td>
                )}
                <td className="mono">{r.user_id ?? "--"}</td>
                <td className="num">{fmtG(r.start_weight)}</td>
                <td className="num">{fmtG(r.final_weight)}</td>
                <td className="num diff">{fmtG(r.dispensed)}</td>
                <td className="num">{fmtDuration(r.duration_s)}</td>
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}
