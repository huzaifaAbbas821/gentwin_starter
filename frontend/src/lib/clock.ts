/**
 * The platform runs on the backend's DEMO CLOCK (the time of the replayed logbook / simulated readings, e.g. July 2025),
 * not on this computer's clock. Every "now" in the frontend comes from here, so "2 hours ago", overdue tasks and
 * the dashboard period all agree with the server.
 */
let offsetMs = 0;

/** Called with the server's demo time each time the state arrives. */
export function syncClock(serverNowIso: string) {
  const t = new Date(serverNowIso).getTime();
  if (Number.isFinite(t)) offsetMs = t - Date.now();
}
export const nowMs = () => Date.now() + offsetMs;
export const nowDate = () => new Date(nowMs());
/** Local demo time as "YYYY-MM-DDTHH:MM:SS" (the backend's format: no time zone). */
export const nowIso = () => {
  const d = nowDate(), p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
};
export const todayIso = () => nowIso().slice(0, 10);
export const daysAheadIso = (days: number) => {
  const d = new Date(nowMs() + days * 864e5), p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
};
