// Shared helpers for all pages.

const fmtNum = (n, digits = 1) =>
  n == null || Number.isNaN(n)
    ? "--"
    : Number(n).toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });

// Every amount from the scale is in g.
const fmtG = (v, digits = 1) => (v == null ? "--" : `${fmtNum(v, digits)} g`);
const fmtSignedG = (v) => (v == null ? "--" : `${v > 0 ? "+" : ""}${fmtNum(v, 1)} g`);

function fmtDuration(sec) {
  if (sec == null || sec < 0) return "--";
  sec = Math.floor(sec);
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  const pad = (x) => String(x).padStart(2, "0");
  return h ? `${h}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`;
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// The "status" field from MQTT: progress while dispensing, success once at the end (then the scale sleeps).
const STATUS_LABEL = { progress: "Dispensing", success: "Success" };

function statusBadge(status) {
  if (!status) return '<span class="badge">No data</span>';
  return status === "success"
    ? '<span class="badge normal">Success</span>'
    : `<span class="badge st-running">${STATUS_LABEL[status] || status}</span>`;
}

function onlineBadge(online, status) {
  if (!online && status === "success") return '<span class="badge offline">Asleep</span>';
  return online ? '<span class="badge online">Online</span>' : '<span class="badge offline">Offline</span>';
}

// Table rows for finished sessions (newest first).
function resultRowsHtml(rows, showName) {
  if (!rows.length) {
    return `<tr><td colspan="${showName ? 6 : 5}" class="empty">No finished sessions yet</td></tr>`;
  }
  return rows.map((r) => `<tr>
      <td>${escapeHtml(r.created_at)}</td>
      ${showName ? `<td>${escapeHtml(r.name)}</td>` : ""}
      <td class="num">${fmtG(r.start_weight)}</td>
      <td class="num">${fmtG(r.final_weight)}</td>
      <td class="num">${fmtG(r.dispensed)}</td>
      <td class="num">${fmtDuration(r.duration_s)}</td>
    </tr>`).join("");
}

async function api(method, url, body) {
  const res = await fetch(url, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
    credentials: "same-origin",
  });
  let data = null;
  try { data = await res.json(); } catch { /* empty body */ }
  if (res.status === 401 && url !== "/api/login") {
    location.href = "/login";
    throw new Error("Login required");
  }
  if (!res.ok) {
    let msg = res.statusText;
    if (data && data.detail) {
      msg = typeof data.detail === "string" ? data.detail : data.detail.map((d) => d.msg).join(", ");
    }
    throw new Error(msg);
  }
  return data;
}

// WebSocket with automatic reconnect.
function connectWS(path, onMessage, onStatus) {
  const url = (location.protocol === "https:" ? "wss://" : "ws://") + location.host + path;
  let retry = 1000;
  function open() {
    const ws = new WebSocket(url);
    ws.onopen = () => { retry = 1000; onStatus && onStatus(true); };
    ws.onmessage = (e) => { try { onMessage(JSON.parse(e.data)); } catch (err) { console.error(err); } };
    ws.onclose = () => {
      onStatus && onStatus(false);
      setTimeout(open, retry);
      retry = Math.min(retry * 2, 10000);
    };
  }
  open();
}
