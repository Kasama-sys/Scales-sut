// Admin dashboard: every registered scale, updated live over WebSocket, plus the results table.
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { EMPTY_FILTER, filterQuery } from "../lib/format";
import { useLiveSocket } from "../lib/useLiveSocket";
import { AddScaleModal } from "../components/AddScaleModal";
import { DeviceCard } from "../components/DeviceCard";
import { EditScaleModal } from "../components/EditScaleModal";
import { Icon, type IconName } from "../components/Icon";
import { MonitorModal } from "../components/MonitorModal";
import { QrModal } from "../components/QrModal";
import { ResultsFilter } from "../components/ResultsFilter";
import { ResultsTable } from "../components/ResultsTable";
import { Topbar } from "../components/Topbar";
import type { AdminDevice, DevicesResponse, ResultFilter, ResultRow, UpdateMessage } from "../types";

type DeviceMap = Record<string, AdminDevice>;

interface MqttInfo {
  connected: boolean;
  broker: string;
  topic: string;
}

function Kpi({ icon, label, value, tone }: { icon: IconName; label: string; value: number; tone: string }) {
  return (
    <div className={`kpi kpi-${tone}`}>
      <span className="kpi-icon"><Icon name={icon} size={18} /></span>
      <div>
        <div className="kpi-value">{value}</div>
        <div className="kpi-label">{label}</div>
      </div>
    </div>
  );
}

export function AdminPage() {
  const [devices, setDevices] = useState<DeviceMap>({});
  const [error, setError] = useState("");   // e.g. PostgreSQL not running
  const [username, setUsername] = useState("");
  const [results, setResults] = useState<ResultRow[]>([]);
  const [mqtt, setMqtt] = useState<MqttInfo | null>(null);
  const [qrDevice, setQrDevice] = useState<AdminDevice | null>(null);
  const [monitorId, setMonitorId] = useState<string | null>(null);   // Monitor pop-up
  const [editId, setEditId] = useState<string | null>(null);         // Edit pop-up
  const [filter, setFilter] = useState<ResultFilter>(EMPTY_FILTER);  // finished-sessions filter
  const [resultsVersion, setResultsVersion] = useState(0);           // +1 on every new session
  const [sessionsToday, setSessionsToday] = useState(0);

  // add-a-scale pop-up: null = closed, otherwise the serial number to pre-fill ("" = empty form)
  const [addId, setAddId] = useState<string | null>(null);

  // the WebSocket handler needs the current list without re-subscribing
  const devicesRef = useRef<DeviceMap>({});
  devicesRef.current = devices;

  useEffect(() => {
    document.title = "Dashboard · Scale Monitor";
    api<{ username: string } | null>("GET", "/api/me")
      .then((u) => setUsername(u?.username ?? ""))
      .catch(() => {});
  }, []);

  // the WebSocket handler must use the filter in force, without re-subscribing
  const filterRef = useRef<ResultFilter>(filter);
  filterRef.current = filter;

  const loadResults = useCallback(async () => {
    setResults(await api<ResultRow[]>("GET", `/api/results${filterQuery(filterRef.current, { limit: "500" })}`));
  }, []);

  // reload the table whenever the filter changes
  useEffect(() => {
    loadResults().catch(() => {});
  }, [filter, loadResults]);

  const load = useCallback(async () => {
    const data = await api<DevicesResponse>("GET", "/api/devices");
    const map: DeviceMap = {};
    data.devices.forEach((d) => (map[d.serial_number] = d));
    setDevices(map);
    setMqtt({ connected: data.mqtt_connected, broker: data.mqtt_broker, topic: data.mqtt_topic });
    setSessionsToday(data.sessions_today ?? 0);
    await loadResults();
    setError("");
  }, [loadResults]);

  const reload = useCallback(() => {
    load().catch((ex: Error) => setError(ex.message));
  }, [load]);

  useEffect(() => {
    reload();
    // Node-RED saves to PostgreSQL every 5 minutes per scale: refresh the sessions now and then
    const t = window.setInterval(reload, 30000);
    return () => window.clearInterval(t);
  }, [reload]);

  // ----- live updates -----
  const onMessage = useCallback(
    (msg: UpdateMessage) => {
      if (msg.type !== "update") return;
      const d = msg.device;
      if (!devicesRef.current[d.serial_number]) {
        reload(); // a scale that was just added to webcard: reload to get its QR token
        return;
      }
      setDevices((cur) => ({ ...cur, [d.serial_number]: { ...cur[d.serial_number], ...d } }));
      // a session just finished: show it now (marked "saving" until Node-RED puts it in PostgreSQL)
      if (msg.new_result) {
        reload();
        setResultsVersion((v) => v + 1);
      }
    },
    [reload],
  );

  const onStatus = useCallback(
    (up: boolean) => {
      if (up) reload();
    },
    [reload],
  );

  useLiveSocket("/ws/admin", onMessage, onStatus);

  // ----- actions -----
  async function deleteDevice(d: AdminDevice) {
    const msg =
      `Delete scale ${d.serial_number} (${d.name})?\n\n` +
      `This also deletes its ${d.rows} row(s) in PostgreSQL scale_data, and its QR code stops working.\n` +
      `If the scale sends data again, it comes back as a new card.`;
    if (!window.confirm(msg)) return;
    try {
      await api("DELETE", `/api/devices/${encodeURIComponent(d.serial_number)}`);
      await load();
    } catch (ex) {
      setError((ex as Error).message);
    }
  }

  const closeAdd = useCallback(() => setAddId(null), []);

  async function logout() {
    await api("POST", "/api/logout");
    window.location.href = "/login";
  }

  const closeQr = useCallback(() => setQrDevice(null), []);
  const closeMonitor = useCallback(() => setMonitorId(null), []);
  const closeEdit = useCallback(() => setEditId(null), []);

  const sorted = Object.values(devices).sort((a, b) => a.serial_number.localeCompare(b.serial_number));

  const online = sorted.filter((d) => d.online).length;
  const offline = sorted.length - online;
  const filtered = !!(filter.serial_number || filter.user_id || filter.from || filter.to);

  return (
    <div className="app-shell">
      <Topbar subtitle={username ? `Admin / ${username}` : "Admin"}>
        <button type="button" className="btn-on-dark" id="logoutBtn" onClick={logout}>
          <Icon name="logout" size={15} /> <span className="hide-sm">Sign out</span>
        </button>
      </Topbar>

      {/* On a tall enough window the page fits the screen and only the results table scrolls. */}
      <main className="container admin-layout">
        {error && (
          <div className="card page-error" role="alert">
            <Icon name="alert" size={18} /> {error}
          </div>
        )}
        <section className="kpis" aria-label="Summary">
          <Kpi icon="scale" label="Scales" value={sorted.length} tone="navy" />
          <Kpi icon="activity" label="Online" value={online} tone="green" />
          <Kpi icon="wifiOff" label="Offline" value={offline} tone="neutral" />
          <Kpi icon="check" label="Sessions today" value={sessionsToday} tone="lime" />
        </section>

        <div className="section-head scales-head">
          <h2 className="section-title">All scales</h2>
          {mqtt && (
            <span
              className={`mqtt-chip ${mqtt.connected ? "ok" : "bad"}`}
              id="mqttStatus"
              title={mqtt.connected ? "Connected to the MQTT broker" : "Check MQTT_* in .env"}
            >
              {mqtt.connected ? <Icon name="activity" size={14} /> : <Icon name="wifiOff" size={14} />}
              MQTT broker · {mqtt.connected ? "connected" : "NOT connected"}
            </span>
          )}
          <button type="button" className="btn-small" id="addBtn" onClick={() => setAddId("")}>
            <Icon name="plus" size={14} /> Add scale
          </button>
        </div>
        <div className="grid" id="grid">
          {sorted.length === 0 ? (
            <div className="card empty">
              <Icon name="scale" size={22} />
              <div>No scales yet. A scale appears here by itself when it sends data, or click "Add scale".</div>
            </div>
          ) : (
            sorted.map((d) => (
              <DeviceCard
                key={d.serial_number} device={d}
                onMonitor={(x) => setMonitorId(x.serial_number)} onEdit={(x) => setEditId(x.serial_number)}
                onShowQr={setQrDevice} onDelete={deleteDevice}
              />
            ))
          )}
        </div>


        <div className="section-head">
          <h2 className="section-title">
            Finished sessions <span className="muted">({results.length}{results.length >= 500 ? "+" : ""}{filtered ? " matching" : ""})</span>
          </h2>
          <a
            className="btn btn-light btn-small" href={`/api/results.csv${filterQuery(filter)}`}
            title={filtered ? "Download only the sessions that match the filter" : "Download every session"}
          >
            <Icon name="download" size={14} /> Download CSV{filtered ? " (filtered)" : ""}
          </a>
        </div>
        <ResultsFilter value={filter} onChange={setFilter} devices={sorted} />
        <ResultsTable rows={results} showName fill emptyText={filtered ? "No sessions match the filter" : undefined} />
      </main>

      <QrModal device={qrDevice} onClose={closeQr} />
      <MonitorModal device={monitorId ? devices[monitorId] ?? null : null} resultsVersion={resultsVersion} onClose={closeMonitor} />
      <EditScaleModal device={editId ? devices[editId] ?? null : null} onClose={closeEdit} onSaved={load} />
      <AddScaleModal open={addId !== null} initialId={addId ?? ""} onClose={closeAdd} onAdded={load} />
    </div>
  );
}
