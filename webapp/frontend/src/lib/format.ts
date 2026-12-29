// Number / label helpers shared by every page.
import type { ResultFilter } from "../types";

export function fmtNum(n: number | null | undefined, digits = 1): string {
  if (n == null || Number.isNaN(n)) return "--";
  return Number(n).toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

/** Every amount from the scale is in g. */
export const fmtG = (v: number | null | undefined, digits = 1): string =>
  v == null ? "--" : `${fmtNum(v, digits)} g`;

export function fmtDuration(sec: number | null | undefined): string {
  if (sec == null || sec < 0) return "--";
  const total = Math.floor(sec);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const pad = (x: number) => String(x).padStart(2, "0");
  return h ? `${h}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`;
}

/** Query string for /api/results and /api/results.csv, e.g. "?serial_number=90000001&from=2026-12-13T09:00". */
export function filterQuery(f: ResultFilter, extra: Record<string, string> = {}): string {
  const q = new URLSearchParams(extra);
  if (f.serial_number) q.set("serial_number", f.serial_number);
  if (f.user_id.trim()) q.set("user_id", f.user_id.trim());
  if (f.from) q.set("from", f.from);
  if (f.to) q.set("to", f.to);
  const s = q.toString();
  return s ? `?${s}` : "";
}

export const EMPTY_FILTER: ResultFilter = { serial_number: "", user_id: "", from: "", to: "" };
