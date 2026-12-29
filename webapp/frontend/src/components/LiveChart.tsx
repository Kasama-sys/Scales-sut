import { useEffect, useRef } from "react";
import Chart from "chart.js/auto";
import type { DevicePayload, HistoryPoint } from "../types";

type XY = { x: number; y: number | null };

interface Props {
  /** Chart window from GET /api/d/<token> (used once, when the chart is created). */
  history: HistoryPoint[];
  /** Latest live snapshot; a point is added each time its last_seen changes. */
  latest: DevicePayload | null;
  /** Seconds kept on the chart (default 5 minutes). */
  windowS?: number;
}

/** Current weight and Dispensed over time (Chart.js line chart). */
export function LiveChart({ history, latest, windowS = 300 }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const chartRef = useRef<Chart<"line", XY[]> | null>(null);
  const lastSeenRef = useRef<number | null>(null);

  // Create the chart once from the initial history.
  useEffect(() => {
    if (!canvasRef.current) return;
    const raw: XY[] = [];
    const value: XY[] = [];
    for (const [t, c, v] of history) {
      if (c != null) raw.push({ x: t, y: c });
      value.push({ x: t, y: v });
    }
    lastSeenRef.current = latest?.last_seen ?? null; // already in the history

    // Colours follow the palette tokens in styles.css (--navy, --orange).
    const css = getComputedStyle(document.documentElement);
    const tok = (name: string, fallback: string) => css.getPropertyValue(name).trim() || fallback;
    const navy = tok("--navy", "#143D60");
    const orange = tok("--orange", "#EB5B00");
    const grid = tok("--chart-grid", "#E7EDDA");
    const muted = tok("--muted", "#56677A");
    Chart.defaults.font.family = tok("--font-sans", "system-ui, sans-serif");
    Chart.defaults.color = muted;

    const chart = new Chart<"line", XY[]>(canvasRef.current, {
      type: "line",
      data: {
        datasets: [
          {
            label: "Current weight (g)", data: raw, borderColor: navy, backgroundColor: navy,
            borderWidth: 2, pointRadius: 0, tension: 0.25,
          },
          {
            label: "Dispensed (g)", data: value, borderColor: orange, backgroundColor: orange,
            borderWidth: 2.5, pointRadius: 0, tension: 0.25, spanGaps: false,
          },
        ],
      },
      options: {
        animation: false,
        maintainAspectRatio: false,
        interaction: { intersect: false, mode: "index" },
        plugins: {
          legend: { position: "top", align: "end", labels: { boxWidth: 10, boxHeight: 10, usePointStyle: true, pointStyle: "circle" } },
          tooltip: {
            backgroundColor: navy,
            padding: 10,
            cornerRadius: 8,
            callbacks: {
              title: (items) => new Date(Number(items[0]?.parsed.x) * 1000).toLocaleTimeString("en-GB"),
            },
          },
        },
        scales: {
          x: {
            type: "linear",
            grid: { color: grid },
            border: { display: false },
            ticks: {
              maxTicksLimit: 6,
              callback: (v) => new Date(Number(v) * 1000).toLocaleTimeString("en-GB"),
            },
          },
          y: {
            grid: { color: grid },
            border: { display: false },
            title: { display: true, text: "g" },
          },
        },
      },
    });
    chartRef.current = chart;
    return () => {
      chart.destroy();
      chartRef.current = null;
    };
    // Runs once: history is only the starting data, later points come from `latest`.
  }, []);

  // Append a point for every new message from the scale, drop points older than the window.
  useEffect(() => {
    const chart = chartRef.current;
    const d = latest;
    if (!chart || !d?.last_seen || d.last_seen === lastSeenRef.current) return;
    lastSeenRef.current = d.last_seen;

    const [rawSet, valueSet] = chart.data.datasets;
    if (d.current_weight != null) rawSet.data.push({ x: d.last_seen, y: d.current_weight });
    valueSet.data.push({ x: d.last_seen, y: d.dispensed });

    const now = d.server_time; // server clock, same as the original browser-offset calculation
    for (const set of chart.data.datasets) {
      while (set.data.length && now - set.data[0].x > windowS) set.data.shift();
    }
    chart.update("none");
  }, [latest, windowS]);

  return (
    <div className="chart-box">
      <canvas id="chart" ref={canvasRef} role="img" aria-label="Line chart of current weight and dispensed amount over the last minutes" />
    </div>
  );
}
