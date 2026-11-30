/**
 * Frontend state. The BACKEND is the source of truth (backend/app.py + SQLite): every action below is sent to
 * POST /api/action/<name>, the server applies the business rules (backend/workflow.py) and returns the new state,
 * which replaces the lists here. Only the login token and the user are kept in the browser (localStorage).
 *
 * Action names and arguments are the same as in the original mock store, so the pages stayed almost unchanged;
 * they now return Promises (await them).
 */
import { create } from "zustand";
import { persist } from "zustand/middleware";
import { api, ApiError, setToken } from "./api";
import { syncClock } from "./clock";
import { toast } from "@/components/ui";
import type { Assignment, DiagnosticRecord, Fault, FaultStatus, GeneratorAsset, HistoryEvent, Inspection, Label, NewInspection, NewWorkOrder, Notification, Part, PartRequest, TaskOutcome, TaskStatus, Technician, User, WorkOrder } from "./types";

export interface Data {
  generators: GeneratorAsset[]; technicians: Technician[]; diagnostics: DiagnosticRecord[]; faults: Fault[]; workOrders: WorkOrder[];
  parts: Part[]; partRequests: PartRequest[]; notifications: Notification[]; assignments: Assignment[]; history: HistoryEvent[];
  techNotifications: Notification[]; inspections: Inspection[]; labels: Label[];
}
const EMPTY: Data = { generators: [], technicians: [], diagnostics: [], faults: [], workOrders: [], parts: [], partRequests: [], notifications: [], assignments: [], history: [], techNotifications: [], inspections: [], labels: [] };
type ServerState = Data & { serverNow: string; me: User };

interface Actions {
  login: (email: string, password: string) => Promise<{ user?: User; error?: string }>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
  saveGenerator: (g: GeneratorAsset) => Promise<string | null>;
  toggleGenerator: (id: string) => Promise<void>;
  saveTechnician: (t: Technician) => Promise<string | null>;
  toggleTechnician: (id: string) => Promise<void>;
  runDiagnostic: (assetId: string) => Promise<DiagnosticRecord | null>;
  reportManualFault: (i: { assetId: string; faultType: string; description: string }) => Promise<string | null>;
  setFaultStatus: (id: string, status: FaultStatus, note?: string) => Promise<void>;
  createWorkOrder: (i: NewWorkOrder) => Promise<string | null>;
  assignWorkOrder: (woId: string, techId: string, meta: { recommendedId?: string; score?: number; overrideReason?: string }) => Promise<void>;
  setTaskStatus: (id: string, status: TaskStatus, note: string) => Promise<void>;
  addTaskNote: (id: string, text: string) => Promise<void>;
  allocatePart: (woId: string, partId: string, qty: number) => Promise<string | null>;
  savePart: (p: Part) => Promise<void>;
  decidePartRequest: (id: string, status: "Approved" | "Partially Approved" | "Rejected", approvedQty: number, note: string) => Promise<string | null>;
  markRead: (id: string) => Promise<void>;
  markAllRead: () => Promise<void>;
  simulateTechnician: (woId: string, action: "accept" | "start" | "hold" | "complete") => Promise<void>;
  resetDemo: () => Promise<void>;
  advanceClock: (hours: number) => Promise<{ readings: number; newFaults: number; clock: string } | null>;
  startSimFault: (assetId: string, fault: string, days: number, shape: "steady" | "speeding", sensTarget?: string) => Promise<string | null>;

  /* ----- Technician module (all return an error message, or null on success) ----- */
  acceptTask: (woId: string) => Promise<string | null>;
  declineTask: (woId: string, reason: string) => Promise<string | null>;
  startWork: (woId: string) => Promise<string | null>;
  holdTask: (woId: string, reason: string) => Promise<string | null>;
  resumeTask: (woId: string) => Promise<string | null>;
  addProgressNote: (woId: string, i: { text: string; diagnosis: "Not assessed" | "Confirmed" | "Changed"; newFaultType?: string; readings?: Record<string, number> }) => Promise<string | null>;
  recordPartUsage: (woId: string, partId: string, qty: number) => Promise<string | null>;
  removePartUsage: (woId: string, partId: string) => Promise<void>;
  submitPartRequest: (i: { workOrderId: string; partId: string; qty: number; reason: string }) => Promise<string | null>;
  submitInspection: (i: NewInspection) => Promise<string | null>;
  completeTask: (woId: string, i: { summary: string; outcome: TaskOutcome; recommendations: string }) => Promise<string | null>;
  markTechRead: (id: string) => Promise<void>;
  markAllTechRead: (recipientId: string) => Promise<void>;
}
type State = { user: User | null; token: string | null; serverNow: string | null; loaded: boolean; backendError: string | null } & Data & Actions;

export const useStore = create<State>()(
  persist(
    (set, get) => {
      const apply = (s: ServerState) => { syncClock(s.serverNow); set({ ...pickData(s, get()), serverNow: s.serverNow, loaded: true, backendError: null }); };
      const signedOut = () => { setToken(null); set({ user: null, token: null, ...EMPTY, loaded: false }); };

      /** Send one action; returns {result} or {error}. A refused action shows its message as a toast unless quiet. */
      async function run<R>(name: string, args: unknown[], quiet = false): Promise<{ result?: R; error?: string }> {
        try {
          const r = await api.action<ServerState, R>(name, args);
          apply(r.state);
          if (r.error && !quiet) toast(r.error, "error");
          return r.error ? { error: r.error } : { result: r.result };
        } catch (e) {
          const msg = e instanceof Error ? e.message : String(e);
          if (e instanceof ApiError && e.status === 401) signedOut();
          set({ backendError: msg });
          if (!quiet) toast(msg, "error");
          return { error: msg };
        }
      }
      const err = async (name: string, args: unknown[]) => (await run(name, args, true)).error ?? null;
      const id = async (name: string, args: unknown[]) => ((await run<string>(name, args)).result ?? null);
      const fire = async (name: string, args: unknown[]) => { await run(name, args); };

      return {
        user: null, token: null, serverNow: null, loaded: false, backendError: null, ...EMPTY,

        login: async (email, password) => {
          try {
            const r = await api.login(email.trim(), password);
            setToken(r.token);
            set({ user: r.user, token: r.token });
            await get().refresh();
            return { user: r.user };
          } catch (e) {
            return { error: e instanceof Error ? e.message : String(e) };
          }
        },
        logout: async () => { try { await api.logout(); } catch { /* signed out locally anyway */ } signedOut(); },
        refresh: async () => {
          if (!get().token) return;
          setToken(get().token);
          try { apply(await api.state<ServerState>()); } catch (e) {
            if (e instanceof ApiError && e.status === 401) signedOut();
            else set({ backendError: e instanceof Error ? e.message : String(e) });
          }
        },

        saveGenerator: (g) => id("saveGenerator", [g]),
        toggleGenerator: (gid) => fire("toggleGenerator", [gid]),
        saveTechnician: (t) => id("saveTechnician", [t]),
        toggleTechnician: (tid) => fire("toggleTechnician", [tid]),
        runDiagnostic: async (assetId) => (await run<DiagnosticRecord>("runDiagnostic", [assetId])).result ?? null,
        reportManualFault: (i) => id("reportManualFault", [i.assetId, i.faultType, i.description]),
        setFaultStatus: (fid, status, n) => fire("setFaultStatus", [fid, status, n ?? null]),
        createWorkOrder: (i) => id("createWorkOrder", [i]),
        assignWorkOrder: (woId, techId, meta) => fire("assignWorkOrder", [woId, techId, meta]),
        setTaskStatus: (wid, status, n) => fire("setTaskStatus", [wid, status, n]),
        addTaskNote: (wid, text) => fire("addTaskNote", [wid, text]),
        allocatePart: (woId, partId, qty) => err("allocatePart", [woId, partId, qty]),
        savePart: (p) => fire("savePart", [p]),
        decidePartRequest: (rid, status, qty, n) => err("decidePartRequest", [rid, status, qty, n]),
        markRead: (nid) => fire("markRead", [nid]),
        markAllRead: () => fire("markAllRead", []),
        simulateTechnician: (woId, action) => fire("simulateTechnician", [woId, action]),
        resetDemo: async () => { try { await api.reset(); await get().refresh(); } catch (e) { toast(e instanceof Error ? e.message : String(e), "error"); } },
        advanceClock: async (h) => (await run<{ readings: number; newFaults: number; clock: string }>("advanceClock", [h])).result ?? null,
        startSimFault: (assetId, fault, days, shape, sensTarget) => err("startSimFault", [assetId, fault, days, shape, sensTarget ?? null]),

        acceptTask: (woId) => err("acceptTask", [woId]),
        declineTask: (woId, reason) => err("declineTask", [woId, reason]),
        startWork: (woId) => err("startWork", [woId]),
        holdTask: (woId, reason) => err("holdTask", [woId, reason]),
        resumeTask: (woId) => err("resumeTask", [woId]),
        addProgressNote: (woId, i) => err("addProgressNote", [woId, i]),
        recordPartUsage: (woId, partId, qty) => err("recordPartUsage", [woId, partId, qty]),
        removePartUsage: (woId, partId) => fire("removePartUsage", [woId, partId]),
        submitPartRequest: (i) => err("submitPartRequest", [i]),
        submitInspection: (i) => id("submitInspection", [i]),
        completeTask: (woId, i) => err("completeTask", [woId, i]),
        markTechRead: (nid) => fire("markTechRead", [nid]),
        markAllTechRead: (rid) => fire("markAllTechRead", [rid]),
      };
    },
    {
      name: "gentwin-session", version: 2,
      partialize: (s) => ({ token: s.token, user: s.user }),
      onRehydrateStorage: () => (s) => { if (s?.token) setToken(s.token); },
    },
  ),
);

/**
 * The lists of a new server state, keeping the OLD objects wherever nothing changed (structural sharing). The live
 * refresh every 8 s usually brings identical data; without this every list would be new and every page would
 * re-render. Unchanged items keep their identity, so only what really changed is redrawn.
 */
function pickData(s: ServerState, prev: Data): Data {
  const out = { ...EMPTY };
  for (const k of Object.keys(EMPTY) as (keyof Data)[]) {
    const next = (s[k] ?? []) as { id?: string }[];
    const old = prev[k] as { id?: string }[];
    if (JSON.stringify(next) === JSON.stringify(old)) { (out as Record<string, unknown>)[k] = old; continue; }
    const byId = new Map(old.map((x) => [x.id, x]));
    (out as Record<string, unknown>)[k] = next.map((x) => {
      const o = x.id === undefined ? undefined : byId.get(x.id);
      return o && JSON.stringify(o) === JSON.stringify(x) ? o : x;
    });
  }
  return out;
}

export type { Subsystem } from "./types";
