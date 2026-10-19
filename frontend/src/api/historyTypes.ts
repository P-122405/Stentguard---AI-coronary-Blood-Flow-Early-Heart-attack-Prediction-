/**
 * Patient detail history types. They mirror backend/app/schemas/history.py field for field;
 * tests/backend/test_history_schema_parity.py checks the names against it.
 *
 * A `SeriesPoint` is the same shape whether it came from the history endpoint or was built from a
 * live stream frame (see detail/series.ts), so the chart draws both the same way.
 */
import type { ComparisonStatus } from "./types";

/**
 * One cardiac cycle, summarised: the mean, minimum and maximum of each quantity over the frames published in it.
 * Plotted as a line with a min-max band. Mirrors backend/app/schemas/history.py SimulationBeatPoint.
 */
export interface BeatPoint {
  index: number;
  t: number;
  at: string;
  period_s: number;
  sample_count: number;
  status: ComparisonStatus;
  pressure_drop_ratio_mean: number | null;
  patient_pressure_drop_mmhg_mean: number | null;
  patient_pressure_drop_mmhg_min: number | null;
  patient_pressure_drop_mmhg_max: number | null;
  reference_pressure_drop_mmhg_mean: number | null;
  reference_pressure_drop_mmhg_min: number | null;
  reference_pressure_drop_mmhg_max: number | null;
  patient_flow_ml_s_mean: number | null;
  patient_flow_ml_s_min: number | null;
  patient_flow_ml_s_max: number | null;
  reference_flow_ml_s_mean: number | null;
  reference_flow_ml_s_min: number | null;
  reference_flow_ml_s_max: number | null;
  patient_velocity_m_s_mean: number | null;
  patient_velocity_m_s_min: number | null;
  patient_velocity_m_s_max: number | null;
  reference_velocity_m_s_mean: number | null;
  reference_velocity_m_s_min: number | null;
  reference_velocity_m_s_max: number | null;
}

export interface SeriesPoint {
  /** Simulated seconds since the session started. */
  t: number;
  /** Wall-clock time the point was published (ISO 8601). Alarms are logged in wall-clock time. */
  at: string;
  patient_pressure_drop_mmhg: number;
  reference_pressure_drop_mmhg: number;
  pressure_drop_ratio: number;
  status: ComparisonStatus;
  ml_flow_state: string | null;
  /** Whether the ML class and the physics status are in the same band; null before the first prediction. */
  ml_agrees_with_status: boolean | null;
  patient_flow_ml_s: number;
  reference_flow_ml_s: number | null;
  patient_velocity_m_s: number | null;
  reference_velocity_m_s: number | null;
}

export interface SimulationHistoryResponse {
  session_id: string;
  sample_interval_s: number;
  window_s: number;
  points: SeriesPoint[];
  beats: BeatPoint[];
}
