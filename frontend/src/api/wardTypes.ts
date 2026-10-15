/**
 * Ward monitor types. They mirror backend/app/schemas/ward.py field for field;
 * backend/tests/backend/test_ward_schema_parity.py checks the names against it.
 * Types only: the ward view itself is not built yet.
 */

export const WARD_DISCLAIMER =
  "Simulated ward: synthetic patients, simulated alarms, not a clinical alarm system.";

export type WardAlarmLevel = "warning" | "critical";

export interface WardRatioPoint {
  t: number;
  ratio: number;
}

export interface WardMLClass {
  flow_state: string | null;
  confidence: number | null;
}

export interface WardTrend {
  direction: string | null;
  seconds_to_next_threshold: number | null;
}

export interface WardAlarmView {
  id: string;
  patient_id: string;
  patient_name: string;
  level: WardAlarmLevel;
  raised_at: string;
  cause: string;
  acknowledged: boolean;
  acknowledged_at: string | null;
  cleared_at: string | null;
  clear_reason: string | null;
}

export interface WardPatient {
  patient_id: string;
  name: string;
  monitoring_session_id: string;
  simulation_session_id: string;
  elapsed_s: number | null;
  status: string | null;
  pressure_drop_ratio: number | null;
  narrowing_pct: number | null;
  ml: WardMLClass | null;
  trend: WardTrend | null;
  alarm: WardAlarmView | null;
  ratio_history: WardRatioPoint[];
}

export interface WardSnapshot {
  running: boolean;
  disclaimer: string;
  generated_at: string;
  patients: WardPatient[];
  alarms: WardAlarmView[];
}

export interface WardStatus {
  running: boolean;
  disclaimer: string;
  started_at: string | null;
  patient_count: number;
  viewers: number;
}

export interface WardAcknowledgeResponse {
  alarm: WardAlarmView;
}
