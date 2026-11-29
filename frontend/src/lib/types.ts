export type Role = "manager" | "technician";
export type Severity = "Normal" | "Warning" | "High" | "Critical";
export type OperationalStatus = "Running" | "Stopped" | "Under Maintenance" | "Unknown";
export type Availability = "Available" | "Busy" | "Unavailable" | "On Leave";
/** Engine faults, the battery-charging circuit (Electrical) and gauge drift (Instrumentation). */
export type Subsystem = "Engine" | "Electrical" | "Instrumentation";
export type FaultSource = "ML Diagnostic" | "Manual Report";
export type FaultStatus = "Open" | "Acknowledged" | "Under Maintenance" | "Resolved";
export type TaskStatus = "Draft" | "Pending Assignment" | "Assigned" | "Accepted" | "In Progress" | "On Hold" | "Completed" | "Cancelled";
export type Priority = "Low" | "Medium" | "High" | "Urgent";
export type RequestStatus = "Pending" | "Approved" | "Rejected" | "Partially Approved" | "Fulfilled";
/** Where a generator's readings come from: the real ARC Gloria logbook, the digital twin, or typed/uploaded readings. */
export type DataSource = "LOGBOOK_REPLAY" | "DIGITAL_TWIN" | "MANUAL";
export type SensorSet = "logbook" | "logbook+3";
export type NotificationType = "fault" | "assignment" | "acceptance" | "progress" | "part_request" | "completion" | "system";
export type HistoryType = "Diagnostic" | "Fault" | "Task" | "Parts" | "Assignment" | "Generator";

export interface User { id: string; name: string; email: string; role: Role }

export interface GeneratorAsset {
  id: string; // unique asset ID, e.g. DG-10189
  model: string; serialNumber: string; ratedCapacityKva: number;
  siteName: string; address: string; lat: number; lng: number; installDate: string;
  operationalStatus: OperationalStatus; health: Severity; active: boolean; notes: string;
  lastDiagnosticAt: string | null; latestReadings: Record<string, number>;
  /** from the backend: which gauges the unit has, where readings come from, and what the AI says now */
  sensorSet?: SensorSet; dataSource?: DataSource; aiHealth?: Severity; ai?: AiSummary;
}
export interface AiSummary {
  health: Severity; learning: boolean; readings: number; suggestedFault: string | null;
  toCriticalHours: number | null; probabilities: Partial<Record<Severity, number>>;
}
export interface Signal { gauge: string; change: number; z: number }
export interface Technician {
  id: string; name: string; phone: string; email: string; skills: string[]; certifications: string[];
  experienceYears: number; availability: Availability; maxConcurrent: number;
  baseLocation: string; lat: number; lng: number; active: boolean;
}
export interface DiagnosticRecord {
  id: string; assetId: string; timestamp: string; subsystem: Subsystem; predictedClass: string;
  confidence: number; severity: Severity; dataSource: DataSource; modelName: string; modelVersion: string;
  validation: "Valid" | "Valid with warnings" | "Invalid"; inputSummary: Record<string, number>;
  /** XGBoost class probabilities, hours to Critical, the gauges that moved most, and why the record was made */
  probabilities?: Partial<Record<Severity, number>>; toCriticalHours?: number | null; signals?: Signal[];
  learning?: boolean; trigger?: string;
}
/** A technician's final finding, kept as a label for retraining (closed loop). */
export interface Label {
  id: string; at: string; workOrderId: string; assetId: string; faultId: string; aiFault?: string | null; finalFault: string;
  diagnosisChanged: boolean; source: FaultSource; outcome: string; technicianId?: string;
}
export interface AuditEntry { id: string; at: string; by: string; action: string }
export interface Fault {
  id: string; assetId: string; faultType: string; subsystem: Subsystem; severity: Severity;
  source: FaultSource; status: FaultStatus; reportedAt: string; reportedBy: string; description: string;
  diagnosticId?: string; workOrderId?: string; audit: AuditEntry[];
  alertId?: number; aiFault?: string; diagnosisByTechnician?: boolean;
}
export interface TimelineEntry { id: string; at: string; by: string; text: string; status?: TaskStatus }
export interface PartAllocation { partId: string; qty: number }
export interface WorkOrder {
  id: string; assetId: string; faultId?: string; title: string; description: string; severity: Severity;
  priority: Priority; status: TaskStatus; requiredSkills: string[]; assignedTo?: string | null; dueDate: string;
  createdAt: string; completedAt?: string; notes: string; allocations: PartAllocation[];
  usedParts: PartAllocation[]; workSummary?: string; timeline: TimelineEntry[];
}
export type NewWorkOrder = Pick<WorkOrder, "assetId" | "faultId" | "title" | "description" | "severity" | "priority" | "requiredSkills" | "dueDate" | "notes">;
export interface Part { id: string; name: string; code: string; component: string; quantity: number; minStock: number; unit: string; location: string; notes: string }
export interface PartRequest {
  id: string; workOrderId: string; partId: string; technicianId: string; qty: number; reason: string;
  status: RequestStatus; requestedAt: string; approvedQty?: number; decisionNote?: string; decidedAt?: string;
}
export interface Notification { id: string; type: NotificationType; title: string; message: string; severity?: Severity; at: string; read: boolean; link?: string; recipientId?: string }
export interface Assignment {
  id: string; workOrderId: string; assetId: string; technicianId: string; recommendedId?: string;
  score?: number; overridden: boolean; reason?: string; at: string; by: string;
}
export interface HistoryEvent {
  id: string; at: string; type: HistoryType; assetId: string; title: string; detail: string;
  subsystem?: Subsystem; faultType?: string; severity?: Severity; technicianId?: string;
}

/* ---------- Technician module additions ---------- */
export type InspectionCondition = "Good" | "Fair" | "Poor";
export type ChecklistState = "OK" | "Needs attention" | "N/A";
export type TaskOutcome = "Fault rectified" | "Partially rectified" | "Not rectified – follow-up needed";
export interface ChecklistEntry { item: string; state: ChecklistState }
export interface Inspection {
  id: string; assetId: string; workOrderId?: string; technicianId: string; at: string;
  condition: InspectionCondition; notes: string; checklist: ChecklistEntry[]; photos: string[];
}
export type NewInspection = Omit<Inspection, "id" | "at">;