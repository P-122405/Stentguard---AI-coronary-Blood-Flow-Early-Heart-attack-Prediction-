/**
 * Typed representations of the Phase 5 FastAPI backend's response
 * contracts (Section 26: API design). Every field here mirrors a
 * real, already-implemented Pydantic schema field-for-field --
 * nothing is invented:
 *
 *   - HealthResponse            <- backend/app/schemas/health.py
 *   - ModelInfo/ModelsResponse  <- backend/app/schemas/model.py
 *   - DatasetInfo/DatasetsResponse <- backend/app/schemas/dataset.py
 *   - SimulationStopResponse/SessionStatus
 *                               <- backend/app/schemas/simulation.py
 *   - SessionMetrics            <- backend/app/schemas/metrics.py
 *
 * Phase 6 Step 3 adds the WS /simulation/{id}/stream payload types
 * below (StreamFrame/StreamControlMessage and their nested shapes),
 * mirrored field-for-field from backend/app/schemas/simulation.py.
 * The /ml/predict request/response shape is still deliberately NOT
 * included -- nothing in the frontend calls that endpoint directly
 * (the streaming loop's own internal use of it is a backend concern),
 * so typing it here would still be speculative.
 */

import type { BeatPoint } from "./historyTypes";

export interface HealthResponse {
  status: string;
  model_service_loaded: boolean;
  /** Why the model could not be loaded at startup; null when it is loaded. */
  model_error?: string | null;
}

export interface ModelInfo {
  model_version: string;
  model_type: string;
  dataset_version: string;
  class_labels: string[];
  feature_names: string[];
  n_features: number;
  hyperparameters: Record<string, unknown>;
  final_test_metrics: Record<string, unknown>;
  software_versions: Record<string, string>;
  created_at: string;
}

export interface ModelsResponse {
  models: ModelInfo[];
}

export interface DatasetInfo {
  dataset_version: string;
  size: string;
  class_balance: Record<string, number>;
  total_runs: number;
  feature_rows: number;
  split_case_counts: Record<string, number>;
  sim_engine_version: string;
  generator_version: string;
  created_at: string;
}

export interface DatasetsResponse {
  datasets: DatasetInfo[];
}

/** Matches backend.app.schemas.simulation.SessionStatus exactly --
 * only these two values exist on the REST-visible session lifecycle
 * (pause/resume is a WS-runtime-only concept, Phase 6 Step 3's concern). */
export type SessionStatus = "running" | "stopped";

export interface SimulationStopResponse {
  session_id: string;
  status: SessionStatus;
}

export interface SessionMetrics {
  session_id: string;
  scenario_id: string;
  status: SessionStatus;
  mean_flow: number;
  peak_flow: number;
  min_flow: number;
  mean_pressure: number;
  min_pressure: number;
  max_pressure: number;
  mean_velocity_baseline: number;
  peak_velocity_baseline: number;
  mean_velocity_stenosis: number;
  peak_velocity_stenosis: number;
  mean_pressure_drop: number;
  max_pressure_drop: number;
  mean_pressure_drop_baseline: number;
  mean_pressure_drop_stenosis_extra: number;
  stenosis_percentage: number;
  resistance_total_pa_s_m3: number;
  units: Record<string, string>;
  /** Monitoring redesign: the same summary for the session's healthy
   * reference (same vessel, 0% stenosis, no stent). Its own `reference`
   * is always null; absent from an older backend. */
  reference?: SessionMetrics | null;
}

/**
 * Client-side error shape. Distinguishes the three failure modes
 * Section 10 of the Step 2 brief calls for: a request that never
 * reached the server ("network"), a server response with a non-2xx
 * status ("http"), and a 2xx response whose body wasn't valid/expected
 * JSON ("parse"). `message` is always safe to render directly -- it is
 * either the backend's own already-sanitized error message (Step 1's
 * exception handler never leaks a stack trace or filesystem path) or a
 * generic, hand-authored fallback string; it is never a raw caught
 * exception's message forwarded verbatim from a JSON-parse failure.
 */
export type ApiErrorKind = "network" | "http" | "parse";

export interface ApiError {
  kind: ApiErrorKind;
  message: string;
  status?: number;
  code?: string;
}

export type ApiResult<T> = { ok: true; data: T } | { ok: false; error: ApiError };

// --------------------------------------------------------------------------
// WebSocket stream payload (Phase 6 Step 3; Section 24). Mirrors
// backend/app/schemas/simulation.py's PressureReading/FlowReading/
// GeometrySummary/MLPredictionFrame/StreamFrame/StreamControlMessage
// field-for-field -- see that module's docstrings for why the shapes
// differ from Section 24's illustrative example (e.g. `geometry` is
// lumped scalars, not a spatial node mesh; `flow.distal` always equals
// `flow.proximal` for this single-segment, non-branching model).
// --------------------------------------------------------------------------

export interface PressureReading {
  /** Inlet pressure, mmHg (the model's own time-varying output). */
  proximal: number;
  /** Outlet pressure, mmHg (fixed reference/outlet boundary condition). */
  distal: number;
}

export interface FlowReading {
  /** Flow rate, mL/s. */
  proximal: number;
  /** Flow rate, mL/s. Identical to `proximal` (see module docstring above). */
  distal: number;
}

/** Adapted from Section 24's `geometry: {"nodes": [...]}`: the real
 * model has no spatial node mesh (0D lumped-parameter), so this
 * reports the real lumped geometric scalars instead of fabricating
 * node coordinates. */
export interface GeometrySummary {
  baseline_radius_mm: number;
  effective_radius_mm: number;
  vessel_length_mm: number;
  stenosis_length_mm: number;
}

/** `confidence` is a model confidence signal, never a diagnostic
 * probability (Section 21/44). `flow_state` is a plain string on the
 * backend (validated against the model's own class labels at
 * inference time, not a fixed literal union in the schema itself).
 * `disclaimer` (Phase 10 Step 2, Section 6/38) is the backend's
 * `NON_CLINICAL_DISCLAIMER` constant -- always populated, identical to
 * `POST /ml/predict`'s own `MLPredictResponse.disclaimer`. */
export interface MLPredictionFrame {
  flow_state: string;
  confidence: number;
  disclaimer: string;
}

/**
 * Core Phase 2F: one rendering sample along the vessel's canonical,
 * backend-derived shape. Mirrors `backend/app/schemas/simulation.py`'s
 * `VesselGeometryPoint` field-for-field. Carries ONLY position -- the
 * frontend must never derive a second, competing radius/location from
 * these coordinates; the upper/lower offset already encodes the real
 * radius at this `s_frac`.
 */
export interface VesselGeometryPoint {
  s_frac: number;
  upper_x_mm: number;
  upper_y_mm: number;
  lower_x_mm: number;
  lower_y_mm: number;
}

/**
 * Core Phase 2F: the canonical vessel SHAPE for rendering, additive to
 * (and distinct from) `GeometrySummary`'s existing lumped scalars.
 * Mirrors `VesselGeometryPayload` field-for-field. `stenosis_s_start
 * _frac`/`stenosis_s_end_frac` are `null` for a healthy vessel -- the
 * real, backend-derived lesion interval, never a value this frontend
 * invents. `points` is ordered by non-decreasing `s_frac`, always
 * spanning `0.0` to `1.0`.
 *
 * `stent_present`/`stent_effectiveness` (sprint fix): the ONE real
 * stent-presence signal for this session, sourced from the canonical
 * `VesselState.StentRegion`. A caller must read this field, never a
 * separately-fetched `GET /scenarios/{id}` value -- see
 * `SimulationSession.stent_effectiveness`'s backend docstring for the
 * bug this closes (that second signal could silently disagree with
 * this one).
 */
export interface VesselGeometryPayload {
  points: VesselGeometryPoint[];
  stenosis_s_start_frac: number | null;
  stenosis_s_end_frac: number | null;
  stent_present: boolean;
  stent_effectiveness: number | null;
}

/** One server->client WebSocket push (Section 24). `ml_prediction` is
 * `null` until the first complete post-warmup feature window exists
 * for this session's trajectory. `vessel_geometry` (Core Phase 2F) is
 * optional/nullable purely for backward compatibility with an older
 * backend or a test fixture that predates this field -- a real,
 * current backend always populates it identically on every frame of a
 * session (see that module's own docstring for why "every frame", not
 * a separate one-time message). */
export interface StreamFrame {
  t: number;
  /** The backend's publish time for this frame (ISO 8601). Live points, history and alarms share this clock. */
  published_at?: string | null;
  /** The most recently completed cardiac cycle (see BeatPoint); the same beat repeats on frames until the next finishes. */
  beat?: BeatPoint | null;
  pressure: PressureReading;
  flow: FlowReading;
  geometry: GeometrySummary;
  ml_prediction: MLPredictionFrame | null;
  /** Core ML integration: `false` when the inference subsystem itself
   * is unavailable (the frozen model failed to load, or a scoring
   * attempt raised) -- distinct from `ml_prediction === null` while
   * this stays `true`, which simply means "no window has completed
   * yet." `ml_prediction` is always `null` whenever this is `false`.
   * Optional/defaults to `true` when absent, matching an older backend
   * or fixture that predates this field (the same backward-
   * compatibility convention `vessel_geometry` already uses) -- never
   * misread as "unavailable" just because a fixture omitted it. */
  ml_available?: boolean;
  vessel_geometry?: VesselGeometryPayload | null;
  /** Monitoring redesign: the patient run's velocity at this `t`. */
  velocity?: VelocityReading | null;
  /** Monitoring redesign: the "Healthy reference (simulated)" values at
   * the same `t` -- the same vessel with 0% stenosis and no stent. */
  reference?: ReferenceFrame | null;
  /** Monitoring redesign: patient-vs-reference differences and overall
   * status, computed in the backend. `null` exactly when `reference` is. */
  comparison?: ComparisonFrame | null;
  /** Monitoring redesign: session-wide index of the feature window the
   * current `ml_prediction` was scored on; `null` before the first one. */
  ml_window_index?: number | null;
}

/** Mirrors `VelocityReading`: mean velocity, m/s, in the unnarrowed
 * (baseline) segment and in the stenosis segment. */
export interface VelocityReading {
  baseline_m_s: number;
  stenosis_m_s: number;
}

/** Mirrors `ReferenceFrame`: the healthy reference run at the same `t`.
 * `label` is always "Healthy reference (simulated)" -- a simulated
 * comparator, never a real patient. */
export interface ReferenceFrame {
  label: string;
  pressure: PressureReading;
  flow: FlowReading;
  velocity: VelocityReading;
  geometry: GeometrySummary;
  vessel_geometry?: VesselGeometryPayload | null;
}

/** The three overall-status levels, from synthetic, non-clinical
 * thresholds on the pressure-drop ratio (backend/app/services/comparison.py). */
export type ComparisonStatus = "within healthy range" | "deviating" | "significantly deviating";

export const COMPARISON_STATUSES: readonly ComparisonStatus[] = [
  "within healthy range",
  "deviating",
  "significantly deviating",
];

/** Mirrors `ComparisonFrame`: patient minus reference; percentages are
 * relative to the reference value. */
export interface ComparisonFrame {
  pressure_difference_mmhg: number;
  pressure_difference_pct: number;
  flow_difference_ml_s: number;
  flow_difference_pct: number;
  patient_pressure_drop_mmhg: number;
  reference_pressure_drop_mmhg: number;
  pressure_drop_ratio: number;
  ml_flow_state: string | null;
  ml_confidence: number | null;
  status: ComparisonStatus;
  /** Patient minus reference total pressure drop at this `t`, mmHg. */
  pressure_drop_difference_mmhg: number;
  /** Patient minus reference velocity at the narrowest section at this `t`, m/s. */
  stenosis_velocity_difference_m_s: number;
  /** Patient / reference velocity at the narrowest section at this `t`. */
  stenosis_velocity_ratio: number;
  /** Whether the ML class is in the same band as `status`; `null` before the first prediction. */
  ml_agrees_with_status: boolean | null;
  summary: ComparisonSummary;
  /** Simulated progression (time-compressed, synthetic) state; null when the stent has none. */
  progression?: ProgressionFrame | null;
  /** Trend of `pressure_drop_ratio` over the last 10 simulated seconds, computed in the backend. */
  trend?: TrendFrame | null;
}

/** Mirrors `ProgressionFrame`: the step currently streamed. A prescribed,
 * time-compressed synthetic schedule -- not a biological model. */
export interface ProgressionFrame {
  label: string;
  effectiveness: number;
  residual_stenosis_pct: number;
  fraction_complete: number;
  active: boolean;
  start_effectiveness: number;
  final_effectiveness: number;
  duration_s: number;
  shape: "linear" | "sigmoid";
}

export type TrendDirection = "rising" | "stable" | "falling";
export const TREND_DIRECTIONS: readonly TrendDirection[] = ["rising", "stable", "falling"];

/** Mirrors `TrendFrame`. `seconds_to_next_threshold` is a linear
 * extrapolation, not a prediction; null unless rising below the top band. */
export interface TrendFrame {
  direction: TrendDirection;
  rate_per_s: number;
  window_s: number;
  next_threshold: number | null;
  seconds_to_next_threshold: number | null;
}

/** Mirrors `ComparisonSummary`: per-session patient vs. reference values,
 * all computed in the backend. Differences are patient minus reference;
 * ratios are patient / reference. */
export interface ComparisonSummary {
  patient_stenosis_pct: number;
  reference_stenosis_pct: number;
  stenosis_difference_pct_points: number;
  patient_min_lumen_diameter_mm: number;
  reference_min_lumen_diameter_mm: number;
  min_lumen_diameter_difference_mm: number;
  patient_lumen_area_mm2: number;
  reference_lumen_area_mm2: number;
  lumen_area_difference_mm2: number;
  lumen_area_pct_of_reference: number;
  patient_peak_pressure_drop_mmhg: number;
  reference_peak_pressure_drop_mmhg: number;
  peak_pressure_drop_difference_mmhg: number;
  peak_pressure_drop_ratio: number;
  patient_peak_stenosis_velocity_m_s: number;
  reference_peak_stenosis_velocity_m_s: number;
  peak_stenosis_velocity_difference_m_s: number;
  peak_stenosis_velocity_ratio: number;
  patient_resistance_pa_s_m3: number;
  reference_resistance_pa_s_m3: number;
  resistance_ratio: number;
  within_healthy_range_max_ratio: number;
  deviating_max_ratio: number;
}

/** Client->server WebSocket control message (Section 24): exactly the
 * three actions the backend's `StreamControlMessage` accepts (extra
 * fields are rejected server-side, `extra="forbid"`) -- nothing else
 * is invented here. */
export interface StreamControlMessage {
  action: "pause" | "resume" | "stop";
}
