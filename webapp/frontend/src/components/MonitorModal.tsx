// Monitor pop-up on the admin dashboard: same live view as the QR page, without leaving the dashboard.
// Live values come from the dashboard's own WebSocket (prop `device`); the chart window and the
// last sessions are loaded once from GET /api/devices/<id>/live when the pop-up opens.
import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import type { AdminDevice, HistoryPoint, MonitorResponse, ResultRow } from "../types";
import { Icon } from "./Icon";
import { MonitorView } from "./MonitorView";

interface Props {
  /** The scale to show (kept up to date by the dashboard), or null = closed. */
  device: AdminDevice | null;
  /** Goes up by one when any scale saved a new session: the table is reloaded. */
  resultsVersion: number;
  onClose: () => void;
}

export function MonitorModal({ device, resultsVersion, onClose }: Props) {
  const [history, setHistory] = useState<HistoryPoint[] | null>(null);
  const [results, setResults] = useState<ResultRow[]>([]);
  const [error, setError] = useState("");
  const closeBtn = useRef<HTMLButtonElement>(null);
  const closeRef = useRef(onClose);
  closeRef.current = onClose;

  const id = device?.serial_number ?? null;

  // On open: load the chart window, focus the close button, Esc closes, focus goes back on close.
  useEffect(() => {
    if (!id) return;
    setHistory(null);
    setResults([]);
    setError("");
    api<MonitorResponse>("GET", `/api/devices/${encodeURIComponent(id)}/live`)
      .then((d) => {
        setHistory(d.history ?? []);
        setResults(d.results ?? []);
      })
      .catch((ex: Error) => setError(ex.message));

    const before = document.activeElement as HTMLElement | null;
    closeBtn.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && closeRef.current();
    window.addEventListener("keydown", onKey);
    document.body.classList.add("no-scroll");
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.classList.remove("no-scroll");
      before?.focus?.();
    };
  }, [id]);

  // A new session was saved somewhere: refresh this scale's table.
  useEffect(() => {
    if (!id || resultsVersion === 0) return;
    api<ResultRow[]>("GET", `/api/results?serial_number=${encodeURIComponent(id)}&limit=10`)
      .then(setResults)
      .catch(() => {});
  }, [id, resultsVersion]);

  return (
    <div className={`modal${device ? " open" : ""}`} id="monitorModal" onClick={(e) => e.target === e.currentTarget && onClose()}>
      {device && (
        <div className="card modal-card monitor-modal" role="dialog" aria-modal="true" aria-labelledby="monTitle">
          <div className="monitor-modal-head">
            <span className="muted">Live monitor</span>
            <button
              type="button" className="btn-ghost-danger btn-small btn-icon" onClick={onClose}
              ref={closeBtn} aria-label="Close" title="Close (Esc)"
            >
              <Icon name="x" size={16} />
            </button>
          </div>
          <MonitorView device={device} history={history} results={results} titleId="monTitle" />
          {error && <div className="error" role="alert">{error}</div>}
        </div>
      )}
    </div>
  );
}
