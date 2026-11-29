import type { Availability, FaultStatus, OperationalStatus, Priority, Severity, Subsystem, TaskOutcome, TaskStatus } from "./types";
export { FAULT_CATALOG, GENERATOR_MODEL, NORMAL_CLASS, RATED_KVA, READING_META, SKILLS } from "./catalog.generated";

export const APP_NAME = "GenTwin";

export const SEVERITIES: Severity[] = ["Normal", "Warning", "High", "Critical"];
export const SEV_RANK: Record<Severity, number> = { Normal: 0, Warning: 1, High: 2, Critical: 3 };
export const SUBSYSTEMS: Subsystem[] = ["Engine", "Electrical", "Instrumentation"];
export const TASK_STATUSES: TaskStatus[] = ["Draft", "Pending Assignment", "Assigned", "Accepted", "In Progress", "On Hold", "Completed", "Cancelled"];
export const PRIORITIES: Priority[] = ["Low", "Medium", "High", "Urgent"];
export const AVAILABILITIES: Availability[] = ["Available", "Busy", "Unavailable", "On Leave"];
export const OP_STATUSES: OperationalStatus[] = ["Running", "Stopped", "Under Maintenance", "Unknown"];
export const FAULT_STATUSES: FaultStatus[] = ["Open", "Acknowledged", "Under Maintenance", "Resolved"];

/** Human labels of where a generator's readings come from. */
export const SOURCE_LABEL: Record<string, string> = {
  LOGBOOK_REPLAY: "Real ARC Gloria logbook (replayed)", DIGITAL_TWIN: "Digital twin (simulated)", MANUAL: "Typed / uploaded readings",
};

/* ---------- Technician module settings ---------- */
/** Requirement 7.2: "Accept or decline assignment with a reason if declining is enabled by the manager workflow". */
export const ALLOW_DECLINE = true;
/** Password of technician accounts created by the manager (demo). */
export const TECH_DEFAULT_PASSWORD = "tech123";
export const TASK_OUTCOMES: TaskOutcome[] = ["Fault rectified", "Partially rectified", "Not rectified – follow-up needed"];
export const URGENCY_LEVELS = ["Can wait for scheduled service", "Should be fixed within days", "Fix within 24 hours", "Unit unsafe – immediate attention"];
export const OPERATIONAL_IMPACTS = ["No impact on supply", "Reduced capacity / derated", "Intermittent outages", "Unit cannot run"];
/** Walk-around checklist for a Caterpillar 3406C generator set. */
export const INSPECTION_CHECKLIST = [
  "Engine oil level & leaks", "Coolant level, hoses & heat exchanger", "Fuel supply, filters & water separator", "Air-filter restriction indicator & intake",
  "Turbocharger: oil leaks, noise", "Belts, mounts & fasteners", "Exhaust system & joints", "Battery, charging alternator & belt",
  "Gauges agree with a test instrument", "Abnormal noise, vibration or smell",
];
