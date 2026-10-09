/**
 * Comparison-view test fixtures: the real backend values for the four
 * seeded patients (80% lesion, 2.0 mm x 40 mm vessel, 6 mm lesion;
 * stent effectiveness 0.95 / 0.85 / 0.60 / 0.30), taken from the
 * simulator runs a monitoring session makes (patient and healthy
 * reference through `_run_scenario`) -- the same numbers
 * tests/backend/test_healthy_reference_and_comparison.py checks. The
 * per-frame values are one instant at peak flow.
 */
import type { ComparisonFrame, ComparisonStatus, ComparisonSummary } from "../api/types";

const REFERENCE = {
  min_lumen_diameter_mm: 4.0,
  lumen_area_mm2: 12.5664,
  peak_pressure_drop_mmhg: 0.467955,
  peak_stenosis_velocity_m_s: 0.222817,
  resistance_pa_s_m3: 2.22817e7,
};

interface PatientValues {
  stenosis_pct: number;
  min_lumen_diameter_mm: number;
  lumen_area_mm2: number;
  peak_pressure_drop_mmhg: number;
  peak_stenosis_velocity_m_s: number;
  resistance_pa_s_m3: number;
  status: ComparisonStatus;
  ml_flow_state: string;
  ml_confidence: number;
  ml_agrees_with_status: boolean;
}

export const SEEDED_PATIENTS: Record<"A" | "B" | "C" | "D", PatientValues> = {
  A: {
    stenosis_pct: 4,
    min_lumen_diameter_mm: 3.84,
    lumen_area_mm2: 11.5812,
    peak_pressure_drop_mmhg: 0.480406,
    peak_stenosis_velocity_m_s: 0.241772,
    resistance_pa_s_m3: 2.28745e7,
    status: "within healthy range",
    ml_flow_state: "healthy",
    ml_confidence: 0.89,
    ml_agrees_with_status: true,
  },
  B: {
    stenosis_pct: 12,
    min_lumen_diameter_mm: 3.52,
    lumen_area_mm2: 9.7314,
    peak_pressure_drop_mmhg: 0.51481,
    peak_stenosis_velocity_m_s: 0.287728,
    resistance_pa_s_m3: 2.45127e7,
    status: "deviating",
    ml_flow_state: "healthy",
    ml_confidence: 0.68,
    ml_agrees_with_status: false,
  },
  C: {
    stenosis_pct: 32,
    min_lumen_diameter_mm: 2.72,
    lumen_area_mm2: 5.81069,
    peak_pressure_drop_mmhg: 0.726054,
    peak_stenosis_velocity_m_s: 0.481871,
    resistance_pa_s_m3: 3.45711e7,
    status: "deviating",
    ml_flow_state: "mild",
    ml_confidence: 0.98,
    ml_agrees_with_status: true,
  },
  D: {
    stenosis_pct: 56,
    min_lumen_diameter_mm: 1.76,
    lumen_area_mm2: 2.43285,
    peak_pressure_drop_mmhg: 2.27053,
    peak_stenosis_velocity_m_s: 1.15091,
    resistance_pa_s_m3: 1.08111e8,
    status: "significantly deviating",
    ml_flow_state: "moderate",
    ml_confidence: 1.0,
    ml_agrees_with_status: true,
  },
};

export function summaryFor(patient: keyof typeof SEEDED_PATIENTS): ComparisonSummary {
  const p = SEEDED_PATIENTS[patient];
  return {
    patient_stenosis_pct: p.stenosis_pct,
    reference_stenosis_pct: 0,
    stenosis_difference_pct_points: p.stenosis_pct,
    patient_min_lumen_diameter_mm: p.min_lumen_diameter_mm,
    reference_min_lumen_diameter_mm: REFERENCE.min_lumen_diameter_mm,
    min_lumen_diameter_difference_mm: p.min_lumen_diameter_mm - REFERENCE.min_lumen_diameter_mm,
    patient_lumen_area_mm2: p.lumen_area_mm2,
    reference_lumen_area_mm2: REFERENCE.lumen_area_mm2,
    lumen_area_difference_mm2: p.lumen_area_mm2 - REFERENCE.lumen_area_mm2,
    lumen_area_pct_of_reference: (p.lumen_area_mm2 / REFERENCE.lumen_area_mm2) * 100,
    patient_peak_pressure_drop_mmhg: p.peak_pressure_drop_mmhg,
    reference_peak_pressure_drop_mmhg: REFERENCE.peak_pressure_drop_mmhg,
    peak_pressure_drop_difference_mmhg: p.peak_pressure_drop_mmhg - REFERENCE.peak_pressure_drop_mmhg,
    peak_pressure_drop_ratio: p.peak_pressure_drop_mmhg / REFERENCE.peak_pressure_drop_mmhg,
    patient_peak_stenosis_velocity_m_s: p.peak_stenosis_velocity_m_s,
    reference_peak_stenosis_velocity_m_s: REFERENCE.peak_stenosis_velocity_m_s,
    peak_stenosis_velocity_difference_m_s: p.peak_stenosis_velocity_m_s - REFERENCE.peak_stenosis_velocity_m_s,
    peak_stenosis_velocity_ratio: p.peak_stenosis_velocity_m_s / REFERENCE.peak_stenosis_velocity_m_s,
    patient_resistance_pa_s_m3: p.resistance_pa_s_m3,
    reference_resistance_pa_s_m3: REFERENCE.resistance_pa_s_m3,
    resistance_ratio: p.resistance_pa_s_m3 / REFERENCE.resistance_pa_s_m3,
    within_healthy_range_max_ratio: 1.08,
    deviating_max_ratio: 3.25,
  };
}

/** A comparison block at peak flow for one seeded patient, with its ML result. */
export function comparisonFor(
  patient: keyof typeof SEEDED_PATIENTS,
  overrides: Partial<ComparisonFrame> = {}
): ComparisonFrame {
  const p = SEEDED_PATIENTS[patient];
  const s = summaryFor(patient);
  return {
    pressure_difference_mmhg: s.peak_pressure_drop_difference_mmhg,
    pressure_difference_pct: (s.peak_pressure_drop_difference_mmhg / (60 + REFERENCE.peak_pressure_drop_mmhg)) * 100,
    flow_difference_ml_s: 0,
    flow_difference_pct: 0,
    patient_pressure_drop_mmhg: p.peak_pressure_drop_mmhg,
    reference_pressure_drop_mmhg: REFERENCE.peak_pressure_drop_mmhg,
    pressure_drop_ratio: s.peak_pressure_drop_ratio,
    ml_flow_state: p.ml_flow_state,
    ml_confidence: p.ml_confidence,
    status: p.status,
    pressure_drop_difference_mmhg: s.peak_pressure_drop_difference_mmhg,
    stenosis_velocity_difference_m_s: s.peak_stenosis_velocity_difference_m_s,
    stenosis_velocity_ratio: s.peak_stenosis_velocity_ratio,
    ml_agrees_with_status: p.ml_agrees_with_status,
    summary: s,
    ...overrides,
  };
}
