// Live view of one scale: big Dispensed number, weights, chart of the last 5 minutes, last sessions.
// Used by the QR monitor page (/d/<token>) and by the Monitor pop-up on the admin dashboard.
import { fmtDuration, fmtG, fmtNum } from "../lib/format";
import type { DevicePayload, HistoryPoint, ResultRow } from "../types";
import { OnlineBadge } from "./Badges";
import { Icon } from "./Icon";
import { LiveChart } from "./LiveChart";
import { ResultsTable } from "./ResultsTable";

const WINDOW_S = 300; // chart shows the last 5 minutes

interface Props {
  device: DevicePayload | null;
  /** Chart window from the first load; null while loading. */
  history: HistoryPoint[] | null;
  results: ResultRow[];
  /** id of the title element, for aria-labelledby of a dialog */
  titleId?: string;
}

export function MonitorView({ device: d, history, results, titleId = "devName" }: Props) {
  const running = !!d && d.online && d.status === "progress";
  const lastSeen = d?.last_seen ? new Date(d.last_seen * 1000).toLocaleTimeString("en-GB") : null;
  const elapsed = running && d!.session_started ? d!.server_time - d!.session_started : null;

  return (
    <>
      <section className="card hero-card" aria-labelledby={titleId}>
        <div className="mon-head">
          <div>
            <h2 id={titleId}>{d ? d.name : <span className="skeleton w-40" />}</h2>
            <div className="updated">
              {d ? `SN ${d.serial_number}${d.location ? ` · ${d.location}` : ""} · ` : ""}
              {lastSeen ? `Last update ${lastSeen}` : "Waiting for data…"}
            </div>
          </div>
          <OnlineBadge online={!!d?.online} />
        </div>

        <div className={`offline-note${d && !d.online ? " show" : ""}`} role="status">
          <Icon name="wifiOff" size={16} />
          The scale is not sending data. Press its button to wake it up.
        </div>

        <div className={`big-weight${running ? " is-running" : ""}`}>
          <div className="label">Dispensed (start − current)</div>
          <div className="big-line">
            <span className="value">{d ? fmtNum(d.dispensed) : "--"}</span>
            <span className="unit">g</span>
          </div>
        </div>

        <div className="stats stats-4">
          <div className="stat"><div className="k">User ID</div><div className="v mono">{d?.user_id ?? "--"}</div></div>
          <div className="stat"><div className="k">Start weight</div><div className="v">{fmtG(d?.start_weight)}</div></div>
          <div className="stat"><div className="k">Current weight</div><div className="v">{fmtG(d?.current_weight)}</div></div>
          <div className="stat"><div className="k">Elapsed</div><div className="v">{fmtDuration(elapsed)}</div></div>
        </div>
      </section>

      <h2 className="section-title">Last 5 minutes</h2>
      <div className="card">
        {history ? <LiveChart history={history} latest={d} windowS={WINDOW_S} /> : <div className="chart-box skeleton-box" />}
      </div>

      <h2 className="section-title">Finished sessions</h2>
      <ResultsTable rows={results} showName={false} />
    </>
  );
}
