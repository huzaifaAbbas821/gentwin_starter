/**
 * Client of the GenTwin backend (backend/app.py, Flask). The Next.js dev server forwards /api/* to
 * http://127.0.0.1:8000 (next.config.ts), so the browser only talks to this site.
 */
import type { AiSummary, Severity, Signal, SensorSet } from "./types";

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

let token: string | null = null;
export const setToken = (t: string | null) => { token = t; };

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  let res: Response;
  try {
    res = await fetch(`/api${path}`, { ...init, headers: { ...headers, ...(init.headers as Record<string, string>) }, cache: "no-store" });
  } catch {
    throw new ApiError("The backend is not reachable. Start it with START_GENTWIN.bat (or python scripts/13_run_backend.py).", 0);
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(body.error ?? `Request failed (${res.status})`, res.status);
  return body as T;
}

export const api = {
  login: (email: string, password: string) => call<{ token: string; user: { id: string; name: string; email: string; role: "manager" | "technician" } }>("/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  logout: () => call("/logout", { method: "POST" }),
  state: <S>() => call<S>("/state"),
  action: <S, R = unknown>(name: string, args: unknown[]) => call<{ result?: R; error?: string; state: S }>(`/action/${name}`, { method: "POST", body: JSON.stringify({ args }) }),
  reset: () => call("/reset", { method: "POST" }),
  series: (id: string, days: number) => call<Series>(`/generators/${encodeURIComponent(id)}/series?days=${days}`),
  aiDetail: (id: string) => call<AiDetail>(`/generators/${encodeURIComponent(id)}/ai`),
  sim: () => call<SimOverview>("/sim"),
  model: () => call<ModelInfo>("/model"),
};
export const figureUrl = (name: string) => `/api/figures/${name}`;

/* ---------- response shapes ---------- */
export interface GaugeSeries { label: string; unit: string; reading: (number | null)[]; expected: (number | null)[] | null }
export interface Series { ts: string[]; health: (Severity | null)[]; pAlarm: number[]; resets: string[]; gauges: Record<string, GaugeSeries> }
export interface Truth { fault: string; faultName: string; severity: number; onset: string; critical_at: string }
export interface AiDetail {
  status: { health: Severity; learning: boolean; n: number; fault: string | null; faultName: string | null; fault_prob?: number | null;
    to_critical: number | null; signals: Signal[]; last_ts: string | null; kW: number | null; p: Partial<Record<Severity, number>> };
  model: string; modelVersion: string; sensorSet: SensorSet; alarmRule: { threshold: number | null; run: number };
  baselineFrom: string | null; invisible: { code: string; name: string; logbook: number; extra: number; fixed_by_extra: boolean }[];
  dataSource: string; truth?: Truth | null;
}
export interface SimOverview {
  clock: string; demoStart: string;
  generators: { assetId: string; source: string; sensorSet: SensorSet; truth: Truth | null; aiHealth: Severity }[];
  faults: { code: string; name: string; effect: string }[];
}
export interface ModelInfo {
  generatorModel: string; models: Record<string, string>; version: string; alarmRules: Record<string, { threshold: number | null; run: number }>;
  results?: Record<string, number | string | null>[];
  earlyWarning?: { system: string; episodes: number; before: number; dayAhead: number; medianLead: number; healthyFalse: number; healthy: number; preOnset: number; faulty: number }[];
  comparison?: { sensors: string; model: string; cv_balanced_accuracy_mean: number; cv_balanced_accuracy_std: number; cv_critical_recall_mean: number; test_balanced_accuracy: number; test_macro_F1: number; test_critical_recall: number; train_minutes: number; test_infer_ms_per_1000: number }[];
  perClass?: { sensors: string; class: string; precision: number; recall: number; f1: number; support: number }[];
  confusion?: { sensors: string; true: string; predicted: string; count: number }[];
  detectability?: Record<string, number | string>[];
  figures: string[];
}
export type { AiSummary };
