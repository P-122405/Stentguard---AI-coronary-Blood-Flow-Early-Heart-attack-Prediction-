"""Column-contract tests for datasets/stentguard_datasets/schema.py."""
from datasets.stentguard_datasets.schema import (
    FEATURE_COLUMNS,
    FEATURE_DTYPES,
    LEAKAGE_COLUMNS,
    METADATA_COLUMNS,
    METADATA_DTYPES,
    RAW_COLUMNS,
    RAW_DTYPES,
)

REQUIRED_RAW_COLUMNS = {
    "run_id",
    "t",
    "flow_ml_s",
    "pressure_mmhg",
    "pressure_drop_total_mmhg",
    "pressure_drop_baseline_mmhg",
    "pressure_drop_stenosis_extra_mmhg",
    "velocity_baseline_m_s",
    "velocity_stenosis_m_s",
}

REQUIRED_FEATURE_COLUMNS = {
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
}

REQUIRED_METADATA_COLUMNS = {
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
}

REQUIRED_LEAKAGE_COLUMNS = {
    "stenosis_percentage",
    "resistance_total_pa_s_m3",
    "effective_radius_m",
    "effective_area_m2",
    "stent_effectiveness",
    "pre_stent_stenosis_percentage",
    "stent_state",
}


def test_all_required_raw_columns_exist():
    assert REQUIRED_RAW_COLUMNS <= set(RAW_COLUMNS)


def test_all_required_feature_columns_exist():
    assert REQUIRED_FEATURE_COLUMNS <= set(FEATURE_COLUMNS)


def test_all_required_metadata_columns_exist():
    assert REQUIRED_METADATA_COLUMNS <= set(METADATA_COLUMNS)


def test_leakage_columns_explicitly_excluded_from_features():
    assert set(LEAKAGE_COLUMNS) == REQUIRED_LEAKAGE_COLUMNS
    for column in LEAKAGE_COLUMNS:
        assert column not in FEATURE_COLUMNS


def test_no_duplicate_columns():
    assert len(RAW_COLUMNS) == len(set(RAW_COLUMNS))
    assert len(FEATURE_COLUMNS) == len(set(FEATURE_COLUMNS))
    assert len(METADATA_COLUMNS) == len(set(METADATA_COLUMNS))


def test_run_id_exists_where_required():
    assert "run_id" in RAW_COLUMNS
    assert "run_id" in FEATURE_COLUMNS
    assert "run_id" in METADATA_COLUMNS


def test_dtype_maps_cover_every_column():
    assert set(RAW_DTYPES) == set(RAW_COLUMNS)
    assert set(FEATURE_DTYPES) == set(FEATURE_COLUMNS)
    assert set(METADATA_DTYPES) == set(METADATA_COLUMNS)
