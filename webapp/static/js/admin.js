// Admin dashboard: every registered scale, updated live over WebSocket, plus the results table.

const devices = new Map();     // device_id -> payload (+ token, qr_url)
const discovered = new Set();  // device ids sending data but not registered

const grid = document.getElementById("grid");
const discoveredWrap = document.getElementById("discoveredWrap");
const discoveredEl = document.getElementById("discovered");

function cardHtml(d) {
  return `
    <div class="dev-head">
      <div>
        <div class="dev-name">${escapeHtml(d.name)}</div>
        <div class="dev-id">Tag ${escapeHtml(d.device_id)}</div>
      </div>
      ${onlineBadge(d.online, d.status)}
    </div>
    <div>${statusBadge(d.status)}</div>
    <div class="kv">
      <div><span>Dispensed</span><b>${fmtG(d.dispensed)}</b></div>
      <div><span>Start weight</span><b>${fmtG(d.start_weight)}</b></div>
      <div><span>Current weight</span><b>${fmtG(d.current_weight)}</b></div>
    </div>
    <div class="dev-actions">
      <a class="btn btn-small" href="/d/${encodeURIComponent(d.token)}" target="_blank">Open monitor</a>
      <button class="btn-light btn-small" data-qr="${escapeHtml(d.device_id)}">QR code</button>
      <button class="btn-light btn-small" data-del="${escapeHtml(d.device_id)}">Delete</button>
    </div>`;
}

function renderCard(d) {
  let el = document.getElementById(`card-${d.device_id}`);
  if (!el) {
    el = document.createElement("div");
    el.id = `card-${d.device_id}`;
    grid.appendChild(el);
  }
  const status = d.status === "success" ? " status-normal" : "";
  el.className = `card dev-card${status}`;
  el.innerHTML = cardHtml(d);
}

function renderAll() {
  grid.innerHTML = "";
  if (devices.size === 0) {
    grid.innerHTML = '<div class="card empty">No scales yet. Register one below.</div>';
  }
  [...devices.values()]
    .sort((a, b) => a.device_id.localeCompare(b.device_id))
    .forEach(renderCard);
  renderDiscovered();
}

function renderDiscovered() {
  discoveredWrap.style.display = discovered.size ? "" : "none";
  discoveredEl.innerHTML = [...discovered].sort().map((id) => `
    <div class="item">${escapeHtml(id)}
      <button class="btn-small" data-register="${escapeHtml(id)}">Register</button>
    </div>`).join("");
}

async function loadResults() {
  const rows = await api("GET", "/api/results?limit=50");
  document.getElementById("results").innerHTML = resultRowsHtml(rows, true);
}

async function load() {
  const data = await api("GET", "/api/devices");
  devices.clear();
  discovered.clear();
  data.devices.forEach((d) => devices.set(d.device_id, d));
  data.discovered.forEach((id) => discovered.add(id));
  document.getElementById("mqttStatus").textContent = data.mqtt_connected
    ? `MQTT broker ${data.mqtt_broker}: connected · topic ${data.mqtt_topic}`
    : `MQTT broker ${data.mqtt_broker}: NOT connected — check MQTT_* in .env`;
  renderAll();
  await loadResults();
}

// ----- live updates -----
connectWS("/ws/admin", (msg) => {
  if (msg.type !== "update") return;
  const d = msg.device;
  if (d.registered) {
    const prev = devices.get(d.device_id);
    if (!prev) { load(); return; }     // newly registered: reload to get token
    devices.set(d.device_id, { ...prev, ...d });
    renderCard(devices.get(d.device_id));
  } else if (!discovered.has(d.device_id)) {
    discovered.add(d.device_id);
    renderDiscovered();
  }
  if (msg.new_result) loadResults().catch(() => {});
}, (up) => {
  const b = document.getElementById("liveBadge");
  b.className = `badge ${up ? "online" : "offline"}`;
  b.textContent = up ? "Live" : "Reconnecting";
  if (up) load().catch(() => {});
});

// ----- actions -----
document.getElementById("addForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errEl = document.getElementById("addError");
  errEl.textContent = "";
  try {
    await api("POST", "/api/devices", {
      device_id: document.getElementById("devId").value.trim(),
      name: document.getElementById("devName").value.trim(),
    });
    e.target.reset();
    await load();
  } catch (ex) {
    errEl.textContent = ex.message;
  }
});

document.addEventListener("click", async (e) => {
  const t = e.target;
  if (t.dataset.qr) {
    const d = devices.get(t.dataset.qr);
    document.getElementById("qrTitle").textContent = `${d.name} (${d.device_id})`;
    document.getElementById("qrImg").src = `/api/devices/${encodeURIComponent(d.device_id)}/qr.svg`;
    document.getElementById("qrUrl").textContent = d.qr_url;
    document.getElementById("qrModal").classList.add("open");
  } else if (t.dataset.del) {
    if (!confirm(`Delete scale "${t.dataset.del}"? Its QR code will stop working.`)) return;
    await api("DELETE", `/api/devices/${encodeURIComponent(t.dataset.del)}`);
    await load();
  } else if (t.dataset.register) {
    document.getElementById("devId").value = t.dataset.register;
    document.getElementById("devName").focus();
  }
});

document.getElementById("qrClose").onclick = () => document.getElementById("qrModal").classList.remove("open");
document.getElementById("qrPrint").onclick = () => window.print();
document.getElementById("logoutBtn").onclick = async () => {
  await api("POST", "/api/logout");
  location.href = "/login";
};
