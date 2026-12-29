// Monitor page for one scale (opened from its QR code). Read-only: the scale runs the session.

const token = decodeURIComponent(location.pathname.split("/").pop());
const WINDOW_S = 300;   // chart shows the last 5 minutes

let device = null;
let serverOffset = 0;   // server clock - browser clock (seconds)
let chart = null;

const $ = (id) => document.getElementById(id);

// ---------- chart: Raw and Value over time ----------
function setupChart(history) {
  const raw = [];
  const value = [];
  (history || []).forEach(([t, c, v]) => {
    if (c != null) raw.push({ x: t, y: c });
    value.push({ x: t, y: v });
  });
  chart = new Chart($("chart"), {
    type: "line",
    data: {
      datasets: [
        { label: "Current weight (g)", data: raw, borderColor: "#143D60", borderWidth: 2, pointRadius: 0, tension: 0.2 },
        { label: "Dispensed (g)", data: value, borderColor: "#EB5B00", borderWidth: 2, pointRadius: 0, tension: 0.2, spanGaps: false },
      ],
    },
    options: {
      animation: false,
      maintainAspectRatio: false,
      interaction: { intersect: false, mode: "index" },
      plugins: { legend: { labels: { boxWidth: 12 } } },
      scales: {
        x: {
          type: "linear",
          ticks: { maxTicksLimit: 6, callback: (v) => new Date(v * 1000).toLocaleTimeString("en-GB") },
        },
        y: { title: { display: true, text: "g" } },
      },
    },
  });
}

function addChartPoint(d) {
  if (!chart || !d.last_seen) return;
  const [rawSet, valueSet] = chart.data.datasets;
  if (d.current_weight != null) rawSet.data.push({ x: d.last_seen, y: d.current_weight });
  valueSet.data.push({ x: d.last_seen, y: d.dispensed });
  const now = Date.now() / 1000 + serverOffset;
  for (const set of chart.data.datasets) {
    while (set.data.length && now - set.data[0].x > WINDOW_S) set.data.shift();
  }
  chart.update("none");
}

// ---------- render ----------
function render() {
  const d = device;
  $("devName").textContent = d.name;
  document.title = `${d.name} · Scale Monitor`;
  const ob = $("onlineBadge");
  const asleep = !d.online && d.status === "success";
  ob.className = `badge ${d.online ? "online" : "offline"}`;
  ob.textContent = asleep ? "Asleep" : d.online ? "Online" : "Offline";
  $("offlineNote").classList.toggle("show", !d.online && !asleep);
  $("stateBadge").innerHTML = statusBadge(d.status);

  $("value").textContent = fmtNum(d.dispensed);
  $("tag").textContent = d.device_id;
  $("start").textContent = fmtG(d.start_weight);
  $("current").textContent = fmtG(d.current_weight);

  const banner = $("resultBanner");
  if (d.status === "success") {
    banner.className = "result-banner show normal";
    $("resultStatus").textContent = "Success";
    $("resultText").textContent = `Dispensed ${fmtG(d.dispensed)} · the scale is now asleep`;
  } else {
    banner.className = "result-banner";
  }
}

// ---------- data ----------
function applyUpdate(d) {
  serverOffset = d.server_time - Date.now() / 1000;
  const prevSeen = device && device.last_seen;
  device = d;
  if (d.last_seen && d.last_seen !== prevSeen) addChartPoint(d);
  render();
}

async function loadResults() {
  const rows = await api("GET", `/api/d/${encodeURIComponent(token)}/results`);
  $("results").innerHTML = resultRowsHtml(rows, false);
}

async function init() {
  const d = await api("GET", `/api/d/${encodeURIComponent(token)}`);
  setupChart(d.history);
  device = d;
  render();
  $("results").innerHTML = resultRowsHtml(d.results || [], false);

  connectWS(`/ws/d/${encodeURIComponent(token)}`, (msg) => {
    if (msg.type !== "update") return;
    applyUpdate(msg.device);
    if (msg.new_result) loadResults().catch(() => {});
  }, (up) => {
    $("liveBadge").className = `badge ${up ? "online" : "offline"}`;
    $("liveBadge").textContent = up ? "Live" : "Reconnecting";
  });
}

init().catch((ex) => {
  $("devName").textContent = "Scale not found";
  $("pageError").textContent = ex.message;
});
