/**
 * Core Phase 1: typed representations of the new patient/procedure/
 * vessel/monitoring-session backend contracts. Mirrors
 * backend/app/schemas/{patient,procedure,vessel,monitoring}.py
 * field-for-field, the same convention api/types.ts already
 * establishes for the MVP schemas -- kept in a separate file so the
 * frozen MVP `types.ts` stays untouched (see git history: Core Phase
 * 1 only ever adds files under this directory, never edits existing
 * MVP type definitions).
 *
 * RESEARCH-PROTOTYPE SAFETY NOTE (mirrors
 * backend/app/schemas/patient.py's own docstring): every `Patient`
 * here is a synthetic, locally-entered research/demo record -- never
 * real Protected Health Information.
 */
import type { ProgressionShape } from "../progression";
import type { ComparisonStatus } from "./types";


export interface Patient {
  patient_id: string;
  label: string;
  age_years: number | null;
  sex: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface PatientCreateRequest {
  label: string;
  age_years?: number | null;
  sex?: string | null;
  notes?: string | null;
}

export interface PatientListResponse {
  patients: Patient[];
}

export interface Procedure {
  procedure_id: string;
  patient_id: string;
  procedure_type: string;
  performed_at: string;
  target_vessel: string;
  status: string;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProcedureCreateRequest {
  patient_id: string;
  procedure_type: string;
  performed_at: string;
  target_vessel: string;
  status?: string;
  notes?: string | null;
}

export interface ProcedureListResponse {
  procedures: Procedure[];
}

export interface Lesion {
  lesion_id: string;
  vessel_id: string;
  location_frac: number | null;
  severity_pct: number;
  length_mm: number;
  created_at: string;
  updated_at: string;
}

export interface Stent {
  stent_id: string;
  vessel_id: string;
  model_name: string | null;
  location_frac: number | null;
  deployment_state: string;
  effectiveness: number | null;
  /** Simulated progression (time-compressed, synthetic); all null when none. */
  progression_final_effectiveness?: number | null;
  progression_duration_s?: number | null;
  progression_shape?: ProgressionShape | null;
  created_at: string;
  updated_at: string;
}

export interface Vessel {
  vessel_id: string;
  patient_id: string;
  procedure_id: string | null;
  name: string;
  vessel_type: string | null;
  baseline_radius_mm: number;
  baseline_length_mm: number;
  created_at: string;
  updated_at: string;
}

/** Sprint fix: request bodies for the now-wired POST /vessels,
 * POST /vessels/{id}/lesions, POST /vessels/{id}/stents endpoints --
 * mirrors backend/app/schemas/vessel.py's VesselCreateRequest/
 * LesionCreateRequest/StentCreateRequest field-for-field. */
export interface VesselCreateRequest {
  patient_id: string;
  procedure_id?: string | null;
  name: string;
  vessel_type?: string | null;
  baseline_radius_mm: number;
  baseline_length_mm: number;
}

export interface LesionCreateRequest {
  location_frac?: number | null;
  severity_pct: number;
  length_mm: number;
}

export interface StentCreateRequest {
  model_name?: string | null;
  location_frac?: number | null;
  deployment_state?: string;
  effectiveness?: number | null;
  /** Simulated progression (time-compressed, synthetic): give final
   * effectiveness and duration together, or neither. */
  progression_final_effectiveness?: number | null;
  progression_duration_s?: number | null;
  progression_shape?: ProgressionShape | null;
}

/** Core Phase 2H, Requirement 2 ("a Procedure must identify its
 * Vessel"): `GET /procedures/{id}/vessels`. */
export interface VesselListResponse {
  vessels: Vessel[];
}

/** Core Phase 2H, Requirement 7 ("which patient/procedure/vessel does
 * this live simulation belong to"): `GET /monitoring/sessions/by-
 * simulation/{simulation_session_id}`. Mirrors
 * `backend/app/schemas/monitoring.py`'s `SimulationClinicalContextResponse`
 * field-for-field -- see that class's own docstring for what
 * `simulation_session_live: false` means (a real, found clinical link
 * whose simulation runtime is no longer live -- the "stale monitoring
 * session" case, not an error). */
export interface SimulationClinicalContext {
  monitoring_session_id: string;
  patient_id: string;
  procedure_id: string | null;
  scenario_id: string | null;
  monitoring_status: string;
  simulation_session_id: string;
  simulation_session_live: boolean;
}

/** `GET /vessels/{id}/state`: the vessel plus its current lesion(s)
 * and stent(s) in one response. */
export interface VesselState {
  vessel: Vessel;
  lesions: Lesion[];
  stents: Stent[];
}

/** A `created`/`running`/`stopped` lifecycle, distinct from the MVP's
 * `SessionStatus` (`api/types.ts`) -- see
 * backend/app/schemas/monitoring.py's module docstring for why a
 * `MonitoringSession` is a separate concept from the MVP's
 * immediately-started `SimulationSession`. */
export type MonitoringSessionStatus = "created" | "running" | "stopped";

export interface MonitoringSession {
  session_id: string;
  patient_id: string;
  procedure_id: string | null;
  /** Core Phase 2I: set for a patient-specific clinical monitoring
   * session (mutually exclusive with scenario_id -- see
   * backend/app/schemas/monitoring.py's module docstring). When set,
   * starting this session derives its simulation configuration from
   * this vessel's recorded lesion/stent data instead of a preset. */
  vessel_id: string | null;
  simulation_session_id: string | null;
  scenario_id: string | null;
  status: MonitoringSessionStatus;
  started_at: string | null;
  ended_at: string | null;
  created_at: string;
  updated_at: string;
  /** Sprint fix: populated once simulation_session_id is set (starting a
   * scenario-bearing session now links a real simulation session -- see
   * backend/app/schemas/monitoring.py's module docstring). Resolve
   * against the same API base URL api/wsUrl.ts uses for every stream
   * URL. */
  ws_url: string | null;
}

export interface MonitoringSessionCreateRequest {
  patient_id: string;
  procedure_id?: string | null;
  /** Core Phase 2I: mutually exclusive with scenario_id -- the backend
   * rejects a request carrying both with a 422. */
  vessel_id?: string | null;
  scenario_id?: string | null;
  simulation_session_id?: string | null;
}

export interface MonitoringSessionListResponse {
  sessions: MonitoringSession[];
}

export interface Measurement {
  measurement_id: string;
  session_id: string;
  recorded_at: string;
  sim_time_s: number | null;
  pressure_mmhg: number | null;
  flow_ml_s: number | null;
  velocity_m_s: number | null;
  geometry: Record<string, unknown> | null;
}

export interface MeasurementListResponse {
  measurements: Measurement[];
}

/** `disclaimer` is always populated -- the same
 * `NON_CLINICAL_DISCLAIMER` constant every other prediction-carrying
 * response in this system uses (Phase 10 Step 2, Section 6/38). */
export interface Prediction {
  prediction_id: string;
  session_id: string;
  recorded_at: string;
  flow_state: string;
  confidence: number;
  model_version: string | null;
  disclaimer: string;
}

export interface PredictionListResponse {
  predictions: Prediction[];
}

export interface MonitoringEvent {
  event_id: string;
  session_id: string;
  recorded_at: string;
  event_type: string;
  severity: string;
  message: string;
  resolved: boolean;
}

export interface EventListResponse {
  events: MonitoringEvent[];
}

/** Monitoring redesign: one row of `GET /monitoring/patient-overview` --
 * mirrors `backend/app/schemas/monitoring.py::PatientOverviewEntry`. The
 * vessel/lesion/stent fields describe the patient's most recent vessel,
 * its latest lesion and its latest deployed stent (or latest stent if
 * none is deployed) -- the values Start Monitoring simulates. */
export interface PatientOverviewEntry {
  patient_id: string;
  label: string;
  procedure_id: string | null;
  vessel_id: string | null;
  vessel_name: string | null;
  baseline_radius_mm: number | null;
  baseline_length_mm: number | null;
  lesion_severity_pct: number | null;
  stent_model: string | null;
  stent_effectiveness: number | null;
  stent_deployment_state: string | null;
  /** Simulated progression (time-compressed, synthetic) of the shown stent; null when none. */
  progression_final_effectiveness: number | null;
  progression_duration_s: number | null;
  progression_shape: string | null;
  /** Narrowing left after the stent -- the stenosis % monitoring will
   * simulate (backend: clinical scenario + the simulator's apply_stent).
   * null when the patient cannot be monitored. */
  residual_stenosis_pct: number | null;
  /** The physics comparison status this patient's current configuration
   * produces against the healthy reference (the status monitoring shows,
   * constant over a session), computed in the backend. null when the
   * patient cannot be monitored. */
  comparison_status: ComparisonStatus | null;
  /** Peak patient / reference pressure drop behind `comparison_status`. */
  pressure_drop_ratio: number | null;
  monitorable: boolean;
  not_monitorable_reason: string | null;
}

export interface PatientOverviewResponse {
  patients: PatientOverviewEntry[];
}
