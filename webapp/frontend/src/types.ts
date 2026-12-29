// Shapes of the data the FastAPI backend sends (see app/main.py and app/state.py).

/** What the scale reports on elex/<serial_number>: "progress" while dispensing, "success" once at the end. */
export type ScaleStatus = "progress" | "success";

/** One point of the chart window: [unix time (s), current weight g, dispensed g]. */
export type HistoryPoint = [number, number | null, number | null];

/** Live snapshot of one scale (StateStore.snapshot + name/registered). All amounts in g. */
export interface DevicePayload {
  serial_number: string;        // 8-digit serial number of the scale
  name: string;
  location: string;             // set with the edit button on the card ("" = none)
  registered: boolean;
  online: boolean;
  status: ScaleStatus | null;
  start_weight: number | null;  // bag weight from the load cell when START was pressed
  current_weight: number | null;// live load-cell reading
  dispensed: number | null;     // start_weight - current_weight
  user_id: string | null;       // typed on the scale before START (1-10 digits)
  session_started: number | null;
  last_seen: number | null;
  server_time: number;
  history?: HistoryPoint[];
}

/** A scale (PostgreSQL webcard) as returned by GET /api/devices. */
export interface AdminDevice extends DevicePayload {
  rows: number;                 // rows of this scale in PostgreSQL scale_data
  token: string;
  qr_url: string;
}

export interface DevicesResponse {
  devices: AdminDevice[];
  mqtt_connected: boolean;
  mqtt_broker: string;
  mqtt_topic: string;
  sessions_today: number;
}

/** Filter of the finished-sessions table and the CSV download ("" = no filter). */
export interface ResultFilter {
  serial_number: string;
  user_id: string;
  from: string;   // datetime-local value, e.g. "2026-12-13T09:00"
  to: string;
}

/** One finished session: a "success" row of PostgreSQL scale_data (saved by Node-RED every 5 minutes). */
export interface ResultRow {
  id?: number;
  received_at: string;
  serial_number: string;
  name: string;
  location?: string;
  user_id: string | null;
  start_weight: number | null;
  final_weight: number | null;
  dispensed: number | null;
  duration_s: number | null;
  /** true = seen live on MQTT, not saved to PostgreSQL by Node-RED yet (within 5 minutes) */
  pending?: boolean;
}

/** GET /api/d/<token> and GET /api/devices/<id>/live */
export interface MonitorResponse extends DevicePayload {
  results: ResultRow[];
}

/** Message pushed over /ws/admin and /ws/d/<token>. */
export interface UpdateMessage {
  type: "update";
  device: DevicePayload;
  new_result: boolean;
}

export interface LoginResponse {
  ok: boolean;
  user: { username: string; role: string };
}
