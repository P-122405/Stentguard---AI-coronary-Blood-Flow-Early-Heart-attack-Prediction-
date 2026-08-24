"""Tests for datasets/stentguard_datasets/validation.py."""
import copy

import pytest

from datasets.stentguard_datasets.features import extract_features_from_result
from datasets.stentguard_datasets.manifest import build_run_metadata, compute_case_id, compute_run_id
from datasets.stentguard_datasets.sampling import sample_standalone_run
from datasets.stentguard_datasets.schema import FEATURE_COLUMNS, RAW_COLUMNS
from datasets.stentguard_datasets.splitting import STENT_STATE_STANDALONE, assign_splits, with_split_column
from datasets.stentguard_datasets.validation import (
    DatasetValidationError,
    ValidationReport,
    assert_metadata_records_equivalent,
    assert_monotonic_relationship,
    check_class_balance,
    check_finite,
    check_leakage_columns,
    check_metadata_class_balance,
    check_parameter_ranges,
    check_referential_integrity,
    check_required_feature_columns,
    check_required_raw_columns,
    check_run_counts,
    check_severity_labels,
    check_split_integrity,
    compare_metadata_records,
    compare_numeric_rows,
    validate_dataset,
)
from simulation.stentguard_sim.scenarios import SEVERITY_CLASSES, classify_severity, simulate

# Small but real Phase 2 runs -- kept short (6s @ 0.1s) so every heart
# rate in the sampled 60-100bpm range still yields >=1 complete window
# after 2-cycle warm-up + 2-cycle window (worst case hr=60: 2s warm-up
# leaves 4s, which fits at least one 2s window).
_DURATION_S = 6.0
_TIMESTEP_S = 0.1


def _build_mini_dataset(seed, count):
    metadata_records = []
    raw_records = []
    feature_records = []
    for i in range(count):
        spec = sample_standalone_run(seed, i)
        kwargs = dict(spec.as_scenario_kwargs())
        kwargs["duration_s"] = _DURATION_S
        kwargs["timestep_s"] = _TIMESTEP_S
        run_id = compute_run_id(seed, i, kwargs)
        case_id = compute_case_id(run_id)
        result = simulate(name=f"run-{i}", **kwargs)

        metadata_records.append(
            build_run_metadata(
                run_id=run_id,
                case_id=case_id,
                stent_state=STENT_STATE_STANDALONE,
                stenosis_percentage=spec.stenosis_percentage,
                severity_class=spec.severity_class,
                pre_stent_stenosis_percentage=None,
                stent_effectiveness=None,
                resistance_total_pa_s_m3=result.parameters.resistance_total_pa_s_m3,
                effective_radius_m=result.parameters.effective_radius_m,
                effective_area_m2=result.parameters.effective_area_m2,
                heart_rate_bpm=kwargs["heart_rate_bpm"],
                mean_flow_ml_s=kwargs["mean_flow_ml_s"],
                baseline_radius_mm=kwargs["baseline_radius_mm"],
                waveform_amplitude=kwargs["waveform_amplitude"],
                vessel_length_mm=kwargs["vessel_length_mm"],
                stenosis_length_mm=kwargs["stenosis_length_mm"],
                blood_viscosity_pa_s=kwargs["blood_viscosity_pa_s"],
                reference_pressure_mmhg=kwargs["reference_pressure_mmhg"],
                seed=seed,
                sampling_index=i,
            )
        )
        for idx, t in enumerate(result.time):
            raw_records.append(
                {
                    "run_id": run_id,
                    "t": t,
                    "flow_ml_s": result.flow[idx],
                    "pressure_mmhg": result.pressure[idx],
                    "pressure_drop_total_mmhg": result.pressure_drop.total[idx],
                    "pressure_drop_baseline_mmhg": result.pressure_drop.baseline[idx],
                    "pressure_drop_stenosis_extra_mmhg": result.pressure_drop.stenosis_extra[idx],
                    "velocity_baseline_m_s": result.velocity.baseline[idx],
                    "velocity_stenosis_m_s": result.velocity.stenosis[idx],
                }
            )
        feature_records.extend(extract_features_from_result(result, run_id=run_id))
    return metadata_records, raw_records, feature_records


# --------------------------------------------------------------------------
# Full pipeline / happy path
# --------------------------------------------------------------------------


def test_valid_dataset_passes():
    metadata, raw, features = _build_mini_dataset(seed=1, count=6)
    # class_balance_tolerance=1.0: balance itself is unit-tested separately
    # with controlled label lists below; 6 randomly-sampled runs across 4
    # classes isn't a meaningful balance sample on its own.
    report = validate_dataset(metadata, raw, features, class_balance_tolerance=1.0, raise_on_error=False)
    assert isinstance(report, ValidationReport)
    assert report.is_valid, report.errors
    # Should not raise either.
    validate_dataset(metadata, raw, features, class_balance_tolerance=1.0)


def test_validate_dataset_reports_multiple_errors_without_raising():
    metadata, raw, features = _build_mini_dataset(seed=1, count=3)
    broken_metadata = copy.deepcopy(metadata)
    broken_metadata[0]["severity_class"] = "not-a-class"
    broken_metadata[0]["heart_rate_bpm"] = 500.0

    report = validate_dataset(broken_metadata, raw, features, class_balance_tolerance=1.0, raise_on_error=False)
    assert not report.is_valid
    assert len(report.errors) >= 2

    with pytest.raises(DatasetValidationError):
        validate_dataset(broken_metadata, raw, features, class_balance_tolerance=1.0)


# --------------------------------------------------------------------------
# 1. Finite numeric values
# --------------------------------------------------------------------------


def test_finite_rejects_nan():
    records = [{"a": 1.0, "b": float("nan")}]
    with pytest.raises(ValueError, match="non-finite"):
        check_finite(records, "records")


def test_finite_rejects_inf():
    records = [{"a": 1.0, "b": float("inf")}, {"a": float("-inf")}]
    with pytest.raises(ValueError, match="non-finite"):
        check_finite(records, "records")


def test_finite_ignores_none_and_non_numeric():
    records = [{"a": None, "b": "healthy", "c": 3.0}]
    check_finite(records, "records")  # should not raise


# --------------------------------------------------------------------------
# 2. Severity label validity
# --------------------------------------------------------------------------


def test_invalid_severity_class_rejected():
    records = [{"run_id": "r1", "severity_class": "critical", "stenosis_percentage": 5.0}]
    with pytest.raises(ValueError, match="not one of"):
        check_severity_labels(records)


def test_wrong_severity_percentage_relationship_rejected():
    records = [{"run_id": "r1", "severity_class": "healthy", "stenosis_percentage": 55.0}]
    with pytest.raises(ValueError, match="classify_severity"):
        check_severity_labels(records)


def test_correct_severity_percentage_relationship_accepted():
    records = [{"run_id": "r1", "severity_class": "moderate", "stenosis_percentage": 55.0}]
    check_severity_labels(records)  # should not raise


# --------------------------------------------------------------------------
# 3. Parameter range validation
# --------------------------------------------------------------------------


def test_out_of_range_heart_rate_rejected():
    records = [{"run_id": "r1", "severity_class": "mild", "stenosis_percentage": 25.0, "heart_rate_bpm": 200.0}]
    with pytest.raises(ValueError, match="heart_rate_bpm"):
        check_parameter_ranges(records)


def test_stenosis_outside_its_own_severity_class_rejected():
    records = [{"run_id": "r1", "severity_class": "healthy", "stenosis_percentage": 8.0, "heart_rate_bpm": 75.0}]
    # healthy is [0, 9] so 8.0 is fine -- flip to a genuinely-out-of-range case
    records[0]["stenosis_percentage"] = 40.0
    with pytest.raises(ValueError, match="stenosis_percentage"):
        check_parameter_ranges(records)


def test_fixed_parameter_mismatch_rejected():
    records = [{"run_id": "r1", "blood_viscosity_pa_s": 0.005}]
    with pytest.raises(ValueError, match="blood_viscosity_pa_s"):
        check_parameter_ranges(records)


def test_valid_parameters_accepted():
    spec = sample_standalone_run(seed=1, sampling_index=0)
    records = [
        {
            "run_id": "r1",
            "severity_class": spec.severity_class,
            "stenosis_percentage": spec.stenosis_percentage,
            "heart_rate_bpm": spec.heart_rate_bpm,
            "mean_flow_ml_s": spec.mean_flow_ml_s,
            "waveform_amplitude": spec.waveform_amplitude,
            "baseline_radius_mm": spec.baseline_radius_mm,
            "blood_viscosity_pa_s": spec.blood_viscosity_pa_s,
            "vessel_length_mm": spec.vessel_length_mm,
            "stenosis_length_mm": spec.stenosis_length_mm,
            "reference_pressure_mmhg": spec.reference_pressure_mmhg,
            "stent_effectiveness": None,
        }
    ]
    check_parameter_ranges(records)  # should not raise


# --------------------------------------------------------------------------
# 4. Referential integrity
# --------------------------------------------------------------------------


def test_duplicate_run_id_rejected():
    metadata = [
        {"run_id": "dup", "case_id": "c1"},
        {"run_id": "dup", "case_id": "c2"},
    ]
    with pytest.raises(ValueError, match="duplicate run_id"):
        check_referential_integrity(metadata)


def test_orphan_raw_row_rejected():
    metadata = [{"run_id": "r1", "case_id": "c1"}]
    raw = [{"run_id": "r1"}, {"run_id": "orphan"}]
    with pytest.raises(ValueError, match="orphan|no matching metadata"):
        check_referential_integrity(metadata, raw_records=raw)


def test_orphan_feature_row_rejected():
    metadata = [{"run_id": "r1", "case_id": "c1"}]
    features = [{"run_id": "r1", "window_index": 0}, {"run_id": "orphan", "window_index": 0}]
    with pytest.raises(ValueError, match="no matching metadata"):
        check_referential_integrity(metadata, feature_records=features)


def test_empty_run_id_rejected():
    metadata = [{"run_id": "", "case_id": "c1"}]
    with pytest.raises(ValueError, match="empty/missing run_id"):
        check_referential_integrity(metadata)


def test_valid_referential_integrity_accepted():
    metadata = [{"run_id": "r1", "case_id": "c1"}, {"run_id": "r2", "case_id": "c1"}]
    raw = [{"run_id": "r1"}, {"run_id": "r2"}]
    features = [{"run_id": "r1", "window_index": 0}, {"run_id": "r2", "window_index": 0}]
    check_referential_integrity(metadata, raw_records=raw, feature_records=features)


# --------------------------------------------------------------------------
# 5. Split integrity
# --------------------------------------------------------------------------


def test_split_overlap_rejected():
    metadata = [
        {"run_id": "r1", "case_id": "c1", "split": "train"},
        {"run_id": "r2", "case_id": "c1", "split": "val"},
    ]
    with pytest.raises(ValueError, match="multiple splits"):
        check_split_integrity(metadata)


def test_invalid_split_value_rejected():
    metadata = [{"run_id": "r1", "case_id": "c1", "split": "bogus"}]
    with pytest.raises(ValueError, match="split=.*not in"):
        check_split_integrity(metadata)


def test_pre_post_pair_same_split_accepted():
    metadata = [
        {"run_id": "r1", "case_id": "c1", "split": "test"},
        {"run_id": "r2", "case_id": "c1", "split": "test"},
    ]
    check_split_integrity(metadata)  # should not raise


def test_split_none_is_not_a_violation():
    metadata = [{"run_id": "r1", "case_id": "c1", "split": None}]
    check_split_integrity(metadata)


def test_real_assign_splits_output_passes_check_split_integrity():
    metadata, _, _ = _build_mini_dataset(seed=1, count=6)
    case_splits = assign_splits(metadata, seed=5)
    stamped = with_split_column(metadata, case_splits, key="case_id")
    check_split_integrity(stamped)


# --------------------------------------------------------------------------
# 6. Class balance
# --------------------------------------------------------------------------


def test_class_imbalance_rejected_outside_tolerance():
    labels = ["healthy"] * 20
    with pytest.raises(ValueError, match="class balance"):
        check_class_balance(labels, expected_classes=["healthy", "mild", "moderate", "severe"])


def test_valid_class_balance_accepted():
    labels = ["healthy"] * 10 + ["mild"] * 10 + ["moderate"] * 10 + ["severe"] * 10
    check_class_balance(labels, expected_classes=["healthy", "mild", "moderate", "severe"])


def test_class_balance_within_documented_tolerance_accepted():
    # 30/23/23/24 out of 100 -- max deviation 5pp, inside the documented 10pp default.
    labels = ["healthy"] * 30 + ["mild"] * 23 + ["moderate"] * 23 + ["severe"] * 24
    check_class_balance(labels, expected_classes=["healthy", "mild", "moderate", "severe"])


def test_check_metadata_class_balance_uses_real_severity_classes():
    records = [{"severity_class": c} for c in SEVERITY_CLASSES for _ in range(10)]
    check_metadata_class_balance(records)


# --------------------------------------------------------------------------
# 7. Leakage-column check
# --------------------------------------------------------------------------


def test_leakage_columns_rejected():
    features = [{"run_id": "r1", "stenosis_percentage": 55.0}]
    with pytest.raises(ValueError, match="leakage"):
        check_leakage_columns(features)


def test_no_leakage_columns_accepted():
    features = [{"run_id": "r1", "flow_mean": 2.0}]
    check_leakage_columns(features)


# --------------------------------------------------------------------------
# 8 / 9. Required feature / raw schema
# --------------------------------------------------------------------------


def test_missing_required_feature_columns_rejected():
    incomplete = {c: 0.0 for c in FEATURE_COLUMNS if c != "flow_mean"}
    with pytest.raises(ValueError, match="missing"):
        check_required_feature_columns([incomplete])


def test_missing_required_raw_columns_rejected():
    incomplete = {c: 0.0 for c in RAW_COLUMNS if c != "pressure_mmhg"}
    with pytest.raises(ValueError, match="missing"):
        check_required_raw_columns([incomplete])


def test_complete_feature_and_raw_columns_accepted():
    metadata, raw, features = _build_mini_dataset(seed=1, count=1)
    check_required_raw_columns(raw)
    check_required_feature_columns(features)


# --------------------------------------------------------------------------
# 10. Run counts
# --------------------------------------------------------------------------


def test_check_run_counts_expected_mismatch_rejected():
    metadata = [{"run_id": "r1"}, {"run_id": "r2"}]
    with pytest.raises(ValueError, match="expected_run_count"):
        check_run_counts(metadata, expected_run_count=5)


def test_check_run_counts_missing_from_raw_rejected():
    metadata = [{"run_id": "r1"}, {"run_id": "r2"}]
    raw = [{"run_id": "r1"}]
    with pytest.raises(ValueError, match="absent from raw"):
        check_run_counts(metadata, raw_records=raw)


def test_check_run_counts_consistent_accepted():
    metadata, raw, features = _build_mini_dataset(seed=1, count=2)
    check_run_counts(metadata, raw_records=raw, feature_records=features, expected_run_count=2)


# --------------------------------------------------------------------------
# 11. Monotonicity spot check
# --------------------------------------------------------------------------


def test_monotonicity_helper_catches_broken_ordering():
    records = [
        {"stenosis_percentage": 10.0, "pressure_drop_total_mean": 1.0, "hr": 75.0},
        {"stenosis_percentage": 30.0, "pressure_drop_total_mean": 0.5, "hr": 75.0},  # broken: decreased
        {"stenosis_percentage": 55.0, "pressure_drop_total_mean": 2.0, "hr": 75.0},
    ]
    with pytest.raises(ValueError, match="monotonicity"):
        assert_monotonic_relationship(
            records, x_key="stenosis_percentage", y_key="pressure_drop_total_mean", group_keys=("hr",)
        )


def test_monotonicity_helper_accepts_strictly_increasing():
    records = [
        {"stenosis_percentage": 10.0, "pressure_drop_total_mean": 1.0, "hr": 75.0},
        {"stenosis_percentage": 30.0, "pressure_drop_total_mean": 1.5, "hr": 75.0},
        {"stenosis_percentage": 55.0, "pressure_drop_total_mean": 3.0, "hr": 75.0},
    ]
    assert_monotonic_relationship(
        records, x_key="stenosis_percentage", y_key="pressure_drop_total_mean", group_keys=("hr",)
    )


def test_monotonicity_holds_for_actual_phase2_simulation():
    fixed = dict(
        heart_rate_bpm=75.0,
        mean_flow_ml_s=2.0,
        waveform_amplitude=0.4,
        baseline_radius_mm=2.0,
        duration_s=_DURATION_S,
        timestep_s=_TIMESTEP_S,
    )
    records = []
    for stenosis_percentage in (10.0, 30.0, 55.0, 80.0):
        result = simulate(stenosis_percentage=stenosis_percentage, **fixed)
        records.append(
            {
                "stenosis_percentage": stenosis_percentage,
                "pressure_drop_total_mean": result.summary_metrics["mean_pressure_drop"],
                "hr": fixed["heart_rate_bpm"],
            }
        )
    assert_monotonic_relationship(
        records, x_key="stenosis_percentage", y_key="pressure_drop_total_mean", group_keys=("hr",)
    )


# --------------------------------------------------------------------------
# 12. Reproducibility support
# --------------------------------------------------------------------------


def test_compare_metadata_records_identical_for_same_seed():
    metadata, _, _ = _build_mini_dataset(seed=7, count=1)
    metadata_again, _, _ = _build_mini_dataset(seed=7, count=1)
    mismatches = compare_metadata_records(metadata[0], metadata_again[0])
    assert mismatches == []
    assert_metadata_records_equivalent(metadata[0], metadata_again[0])  # should not raise


def test_compare_metadata_records_detects_difference():
    metadata, _, _ = _build_mini_dataset(seed=7, count=1)
    changed = dict(metadata[0], heart_rate_bpm=metadata[0]["heart_rate_bpm"] + 1.0)
    mismatches = compare_metadata_records(metadata[0], changed)
    assert any("heart_rate_bpm" in m for m in mismatches)
    with pytest.raises(DatasetValidationError):
        assert_metadata_records_equivalent(metadata[0], changed)


def test_compare_metadata_records_ignores_generated_at():
    a = {"run_id": "r1", "generated_at": "2026-01-01T00:00:00+00:00"}
    b = {"run_id": "r1", "generated_at": "2099-01-01T00:00:00+00:00"}
    assert compare_metadata_records(a, b) == []


def test_compare_numeric_rows_tolerance():
    a = {"flow_mean": 2.0000000001}
    b = {"flow_mean": 2.0000000002}
    assert compare_numeric_rows(a, b, tolerance=1e-6) == []
    assert compare_numeric_rows(a, b, tolerance=1e-15) != []
