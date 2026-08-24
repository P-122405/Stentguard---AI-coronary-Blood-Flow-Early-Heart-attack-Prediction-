"""Column schema definitions for the three future dataset layers (Phase
3): raw per-timestep trajectories, windowed features, and per-run
metadata.

This module defines *column contracts only* -- no dataset generation,
windowing, or feature computation happens here (later Phase 3 steps).
Column order below is the canonical column order for each layer.

Leakage prevention: the columns listed in LEAKAGE_COLUMNS describe the
ground-truth stenosis/stent configuration (or quantities derived
directly from it) and are retained as METADATA_COLUMNS only, for
auditing/reproducibility -- never as FEATURE_COLUMNS. Only signals a
plausible external observer could measure (pressure/flow/velocity
statistics, the operating parameters used to run the scenario) are
feature columns.
"""
from __future__ import annotations

RAW_COLUMNS: tuple[str, ...] = (
    "run_id",
    "t",
    "flow_ml_s",
    "pressure_mmhg",
    "pressure_drop_total_mmhg",
    "pressure_drop_baseline_mmhg",
    "pressure_drop_stenosis_extra_mmhg",
    "velocity_baseline_m_s",
    "velocity_stenosis_m_s",
)

RAW_DTYPES: dict[str, str] = {
    "run_id": "string",
    "t": "float64",
    "flow_ml_s": "float64",
    "pressure_mmhg": "float64",
    "pressure_drop_total_mmhg": "float64",
    "pressure_drop_baseline_mmhg": "float64",
    "pressure_drop_stenosis_extra_mmhg": "float64",
    "velocity_baseline_m_s": "float64",
    "velocity_stenosis_m_s": "float64",
}

FEATURE_COLUMNS: tuple[str, ...] = (
    "run_id",
    "window_index",
    "flow_mean",
    "flow_std",
    "flow_pulsatility_index",
    "pressure_mean",
    "pressure_std",
    "pressure_pulsatility_index",
    "pressure_drop_total_mean",
    "pressure_drop_total_std",
    "pressure_drop_total_max",
    "velocity_baseline_mean",
    "velocity_stenosis_mean",
    "velocity_stenosis_max",
    "velocity_stenosis_std",
    "heart_rate_bpm",
    "baseline_radius_mm",
    "mean_flow_ml_s",
    "waveform_amplitude",
    "window_start_s",
    "window_end_s",
    "n_cycles_in_window",
)

FEATURE_DTYPES: dict[str, str] = {
    "run_id": "string",
    "window_index": "int64",
    "flow_mean": "float64",
    "flow_std": "float64",
    "flow_pulsatility_index": "float64",
    "pressure_mean": "float64",
    "pressure_std": "float64",
    "pressure_pulsatility_index": "float64",
    "pressure_drop_total_mean": "float64",
    "pressure_drop_total_std": "float64",
    "pressure_drop_total_max": "float64",
    "velocity_baseline_mean": "float64",
    "velocity_stenosis_mean": "float64",
    "velocity_stenosis_max": "float64",
    "velocity_stenosis_std": "float64",
    "heart_rate_bpm": "float64",
    "baseline_radius_mm": "float64",
    "mean_flow_ml_s": "float64",
    "waveform_amplitude": "float64",
    "window_start_s": "float64",
    "window_end_s": "float64",
    "n_cycles_in_window": "float64",
}

METADATA_COLUMNS: tuple[str, ...] = (
    "run_id",
    "case_id",
    "stent_state",
    "stenosis_percentage",
    "severity_class",
    "pre_stent_stenosis_percentage",
    "stent_effectiveness",
    "resistance_total_pa_s_m3",
    "effective_radius_m",
    "effective_area_m2",
    "heart_rate_bpm",
    "mean_flow_ml_s",
    "baseline_radius_mm",
    "waveform_amplitude",
    "vessel_length_mm",
    "stenosis_length_mm",
    "blood_viscosity_pa_s",
    "reference_pressure_mmhg",
    "sim_engine_version",
    "generator_version",
    "dataset_version",
    "seed",
    "sampling_index",
    "generated_at",
    "split",
)

METADATA_DTYPES: dict[str, str] = {
    "run_id": "string",
    "case_id": "string",
    "stent_state": "string",
    "stenosis_percentage": "float64",
    "severity_class": "string",
    "pre_stent_stenosis_percentage": "float64",
    "stent_effectiveness": "float64",
    "resistance_total_pa_s_m3": "float64",
    "effective_radius_m": "float64",
    "effective_area_m2": "float64",
    "heart_rate_bpm": "float64",
    "mean_flow_ml_s": "float64",
    "baseline_radius_mm": "float64",
    "waveform_amplitude": "float64",
    "vessel_length_mm": "float64",
    "stenosis_length_mm": "float64",
    "blood_viscosity_pa_s": "float64",
    "reference_pressure_mmhg": "float64",
    "sim_engine_version": "string",
    "generator_version": "string",
    "dataset_version": "string",
    "seed": "int64",
    "sampling_index": "int64",
    "generated_at": "string",
    "split": "string",
}

# Ground-truth-derived columns that must never leak into FEATURE_COLUMNS.
# These live in METADATA_COLUMNS only (auditing/reproducibility).
LEAKAGE_COLUMNS: tuple[str, ...] = (
    "stenosis_percentage",
    "resistance_total_pa_s_m3",
    "effective_radius_m",
    "effective_area_m2",
    "stent_effectiveness",
    "pre_stent_stenosis_percentage",
    "stent_state",
)
