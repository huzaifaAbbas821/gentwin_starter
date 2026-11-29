import { format, formatDistance } from "date-fns";
import { nowDate } from "./clock";

export const fmt = (iso?: string | null) => (iso ? format(new Date(iso), "dd MMM yyyy, HH:mm") : "—");
export const fmtDate = (iso?: string | null) => (iso ? format(new Date(iso), "dd MMM yyyy") : "—");
/** "3 hours ago" measured against the platform's demo clock. */
export const ago = (iso?: string | null) => (iso ? formatDistance(new Date(iso), nowDate(), { addSuffix: true }) : "—");
export const pct = (p?: number | null) => (p == null ? "—" : p > 0.99 ? ">99%" : `${Math.round(p * 100)}%`);
export const hours = (h?: number | null) => (h == null ? "—" : h < 36 ? `about ${Math.max(1, Math.round(h))} h` : `about ${(h / 24).toFixed(1)} days`);

export function downloadCsv(filename: string, rows: Record<string, string | number>[]) {
  if (!rows.length) return;
  const headers = Object.keys(rows[0]);
  const esc = (v: string | number) => `"${String(v).replace(/"/g, '""')}"`;
  const csv = [headers.join(","), ...rows.map((r) => headers.map((h) => esc(r[h] ?? "")).join(","))].join("\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8;" }));
  const a = document.createElement("a");
  a.href = url; a.download = filename; a.click();
  URL.revokeObjectURL(url);
}
