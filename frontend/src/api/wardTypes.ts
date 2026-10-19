/**
 * Ward monitor types. They mirror backend/app/schemas/ward.py field for field;
 * tests/backend/test_ward_schema_parity.py checks the names against it.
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
  metric: string;
  value_pct: number | null;
  acknowledged: boolean;
  acknowledged_at: string | null;
  doctor_notified_at: string | null;
  cleared_at: string | null;
  clear_reason: string | null;
}

export interface WardPatient {
  patient_id: string;
  name: string;
  monitoring_session_id: string;
  simulation_session_id: string;
  stent_model: string | null;
  elapsed_s: number | null;
  status: string | null;
  pressure_drop_ratio: number | null;
  narrowing_pct: number | null;
  ml: WardMLClass | null;
  trend: WardTrend | null;
  alarm: WardAlarmView | null;
  ratio_history: WardRatioPoint[];
}

export interface WardThresholds {
  warning_deviation_pct: number;
  critical_deviation_pct: number;
  /** Narrowing equivalent of the warning threshold, for labels only (the simulator's synthetic bins). */
  warning_narrowing_pct: number;
  critical_narrowing_pct: number;
  clear_after_s: number;
}

export interface WardSnapshot {
  running: boolean;
  disclaimer: string;
  generated_at: string;
  thresholds: WardThresholds;
  patients: WardPatient[];
  alarms: WardAlarmView[];
  log: WardAlarmView[];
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

export interface WardNotifyDoctorResponse {
  alarm: WardAlarmView;
}
