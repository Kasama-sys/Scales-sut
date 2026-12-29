// Monitor page for one scale (opened from its QR code). Read-only: the scale runs the session.
import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";
import { useLiveSocket } from "../lib/useLiveSocket";
import { Icon } from "../components/Icon";
import { MonitorView } from "../components/MonitorView";
import { Topbar } from "../components/Topbar";
import type { DevicePayload, HistoryPoint, MonitorResponse, ResultRow, UpdateMessage } from "../types";

export function MonitorPage({ token }: { token: string }) {
  const [device, setDevice] = useState<DevicePayload | null>(null);
  const [history, setHistory] = useState<HistoryPoint[] | null>(null); // null until loaded
  const [results, setResults] = useState<ResultRow[]>([]);
  const [error, setError] = useState("");
  const [ready, setReady] = useState(false);

  const enc = encodeURIComponent(token);

  const loadResults = useCallback(async () => {
    setResults(await api<ResultRow[]>("GET", `/api/d/${enc}/results`));
  }, [enc]);

  useEffect(() => {
    api<MonitorResponse>("GET", `/api/d/${enc}`)
      .then((d) => {
        setHistory(d.history ?? []);
        setDevice(d);
        setResults(d.results ?? []);
        setReady(true);
      })
      .catch((ex: Error) => {
        setError(ex.message);
        document.title = "Scale not found · Scale Monitor";
      });
  }, [enc]);

  const deviceName = device?.name;
  useEffect(() => {
    if (deviceName) document.title = `${deviceName} · Scale Monitor`;
  }, [deviceName]);

  const onMessage = useCallback(
    (msg: UpdateMessage) => {
      if (msg.type !== "update") return;
      setDevice(msg.device);
      if (msg.new_result) loadResults().catch(() => {});
    },
    [loadResults],
  );

  // Connect only after the first load succeeded.
  useLiveSocket(ready ? `/ws/d/${enc}` : null, onMessage);

  if (error && !device) {
    return (
      <>
        <Topbar />
        <main className="container narrow">
          <div className="card not-found" role="alert">
            <span className="not-found-icon"><Icon name="alert" size={28} /></span>
            <h2 id="devName">Scale not found</h2>
            <p className="muted">This QR code is no longer valid, or the scale was removed. Ask staff for a new code.</p>
            <div className="error" id="pageError">{error}</div>
          </div>
        </main>
      </>
    );
  }

  return (
    <>
      <Topbar subtitle="Live monitor" />
      <main className="container narrow">
        <MonitorView device={device} history={history} results={results} />
        <div className="error" id="pageError" role="alert">{error}</div>
      </main>
    </>
  );
}
