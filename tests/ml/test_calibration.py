"""Tests for ml/stentguard_ml/evaluation/calibration.py (Phase 4 Step
9: one-vs-rest calibration curves + Brier score for the fixed Random
Forest baseline).

Heavy (predict_proba-driving) calls are kept to a minimum: a
module-scoped fixture computes the real report once and most tests
reuse it; only determinism, val-only-usage, and test-split-isolation
checks require an additional independent call. Mirrors
test_importance.py's own structure/conventions exactly.
"""
from __future__ import annotations

import dataclasses
import math
import subprocess
from pathlib import Path

import pytest

from ml.stentguard_ml.evaluation.calibration import (
    CALIBRATION_N_BINS,
    CALIBRATION_STRATEGY,
    CANONICAL_CLASS_LABELS,
    CalibrationReport,
    ClassCalibration,
    _validate_classes,
    _validate_feature_names,
    _validate_probabilities,
    analyze_random_forest_calibration,
)
from ml.stentguard_ml.features.loader import (
    MODEL_FEATURE_COLUMNS,
    LoadedMLDataset,
    SplitMatrix,
    load_medium_dataset,
)
from ml.stentguard_ml.training.random_forest import train_random_forest

_REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def medium_dataset() -> LoadedMLDataset:
    return load_medium_dataset()


@pytest.fixture(scope="module")
def trained_medium_random_forest(medium_dataset):
    return train_random_forest(medium_dataset)


@pytest.fixture(scope="module")
def calibration_report(trained_medium_random_forest, medium_dataset) -> CalibrationReport:
    return analyze_random_forest_calibration(trained_medium_random_forest, medium_dataset)


# --------------------------------------------------------------------------
# Shape / canonical class coverage.
# --------------------------------------------------------------------------


def test_exactly_4_classes_reported(calibration_report):
    assert len(calibration_report.class_labels) == 4
    assert len(calibration_report.per_class) == 4


def test_class_labels_match_canonical_order(calibration_report):
    assert calibration_report.class_labels == CANONICAL_CLASS_LABELS
    assert tuple(c.label for c in calibration_report.per_class) == CANONICAL_CLASS_LABELS


def test_configuration_is_the_fixed_deterministic_values(calibration_report):
    assert CALIBRATION_N_BINS == 10
    assert CALIBRATION_STRATEGY == "uniform"
    assert calibration_report.n_bins == CALIBRATION_N_BINS
    assert calibration_report.strategy == CALIBRATION_STRATEGY


# --------------------------------------------------------------------------
# Per-class curve shape / finiteness.
# --------------------------------------------------------------------------


def test_prob_true_and_prob_pred_are_parallel_and_populated(calibration_report):
    for class_calibration in calibration_report.per_class:
        assert len(class_calibration.prob_true) == len(class_calibration.prob_pred)
        assert len(class_calibration.prob_true) == class_calibration.n_bins_populated
        assert 0 <= class_calibration.n_bins_populated <= CALIBRATION_N_BINS


def test_prob_true_and_prob_pred_values_are_within_unit_interval(calibration_report):
    for class_calibration in calibration_report.per_class:
        for value in (*class_calibration.prob_true, *class_calibration.prob_pred):
            assert math.isfinite(value)
            assert 0.0 <= value <= 1.0


def test_brier_scores_are_finite_and_within_0_1(calibration_report):
    for class_calibration in calibration_report.per_class:
        assert math.isfinite(class_calibration.brier_score)
        assert 0.0 <= class_calibration.brier_score <= 1.0


def test_support_sums_to_validation_split_size(calibration_report, medium_dataset):
    total_support = sum(c.support for c in calibration_report.per_class)
    assert total_support == len(medium_dataset.y_val)


def test_each_class_support_matches_its_own_validation_count(calibration_report, medium_dataset):
    for class_calibration in calibration_report.per_class:
        expected = sum(1 for label in medium_dataset.y_val if label == class_calibration.label)
        assert class_calibration.support == expected


# --------------------------------------------------------------------------
# Mean Brier score.
# --------------------------------------------------------------------------


def test_mean_brier_score_is_macro_average_of_per_class_scores(calibration_report):
    expected = sum(c.brier_score for c in calibration_report.per_class) / 4
    assert calibration_report.mean_brier_score == pytest.approx(expected)


def test_mean_brier_score_is_finite_and_within_0_1(calibration_report):
    assert math.isfinite(calibration_report.mean_brier_score)
    assert 0.0 <= calibration_report.mean_brier_score <= 1.0


# --------------------------------------------------------------------------
# Determinism: repeated analysis gives identical results.
# --------------------------------------------------------------------------


def test_repeated_analysis_gives_identical_results(trained_medium_random_forest, medium_dataset):
    first = analyze_random_forest_calibration(trained_medium_random_forest, medium_dataset)
    second = analyze_random_forest_calibration(trained_medium_random_forest, medium_dataset)
    assert first == second


# --------------------------------------------------------------------------
# Validation split is used for predict_proba (not train/test).
# --------------------------------------------------------------------------


def test_calibration_is_computed_on_the_validation_split(
    trained_medium_random_forest, medium_dataset, monkeypatch
):
    original_predict_proba = trained_medium_random_forest.model.predict_proba
    captured = {}

    def _spy(X):
        captured.setdefault("calls", []).append(X)
        return original_predict_proba(X)

    monkeypatch.setattr(trained_medium_random_forest.model, "predict_proba", _spy)
    analyze_random_forest_calibration(trained_medium_random_forest, medium_dataset)

    assert len(captured["calls"]) == 1
    called_with = captured["calls"][0]
    assert called_with is medium_dataset.X_val
    assert len(called_with) == len(medium_dataset.X_val)
    assert len(called_with) != len(medium_dataset.X_train)
    assert len(called_with) != len(medium_dataset.X_test)


# --------------------------------------------------------------------------
# Test split is never accessed (poisoned-split technique, as in
# test_importance.py / test_loader.py / test_baseline.py).
# --------------------------------------------------------------------------


class _PoisonedSequence(list):
    def __iter__(self):
        raise AssertionError("test split must never be accessed during calibration analysis")

    def __getitem__(self, item):
        raise AssertionError("test split must never be accessed during calibration analysis")


def test_train_and_test_splits_never_accessed_during_calibration_analysis(
    trained_medium_random_forest, medium_dataset
):
    poisoned_train = SplitMatrix(
        X=_PoisonedSequence(medium_dataset.train.X),
        y=_PoisonedSequence(medium_dataset.train.y),
        run_ids=list(medium_dataset.train.run_ids),
        case_ids=list(medium_dataset.train.case_ids),
        window_indices=list(medium_dataset.train.window_indices),
    )
    poisoned_test = SplitMatrix(
        X=_PoisonedSequence(medium_dataset.test.X),
        y=_PoisonedSequence(medium_dataset.test.y),
        run_ids=list(medium_dataset.test.run_ids),
        case_ids=list(medium_dataset.test.case_ids),
        window_indices=list(medium_dataset.test.window_indices),
    )
    poisoned_dataset = dataclasses.replace(medium_dataset, train=poisoned_train, test=poisoned_test)
    report = analyze_random_forest_calibration(trained_medium_random_forest, poisoned_dataset)
    assert isinstance(report, CalibrationReport)


# --------------------------------------------------------------------------
# Model parameters/tree structure remain unchanged after analysis.
# --------------------------------------------------------------------------


def test_model_unchanged_after_calibration_analysis(trained_medium_random_forest, medium_dataset):
    model = trained_medium_random_forest.model
    importances_before = model.feature_importances_.copy()
    first_tree_node_count_before = model.estimators_[0].tree_.node_count
    n_estimators_before = len(model.estimators_)
    classes_before = tuple(model.classes_)

    analyze_random_forest_calibration(trained_medium_random_forest, medium_dataset)

    assert (model.feature_importances_ == importances_before).all()
    assert model.estimators_[0].tree_.node_count == first_tree_node_count_before
    assert len(model.estimators_) == n_estimators_before
    assert tuple(model.classes_) == classes_before


# --------------------------------------------------------------------------
# No dataset files / Phase 2-3 source files modified.
# --------------------------------------------------------------------------


def _sha256_of(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_analysis_does_not_modify_persisted_medium_artifacts(
    trained_medium_random_forest, medium_dataset
):
    from ml.stentguard_ml.features.loader import DEFAULT_FEATURES_PARQUET, DEFAULT_METADATA_JSON

    features_before = _sha256_of(DEFAULT_FEATURES_PARQUET)
    metadata_before = _sha256_of(DEFAULT_METADATA_JSON)

    analyze_random_forest_calibration(trained_medium_random_forest, medium_dataset)

    assert _sha256_of(DEFAULT_FEATURES_PARQUET) == features_before
    assert _sha256_of(DEFAULT_METADATA_JSON) == metadata_before


def test_phase2_and_phase3_source_are_untouched():
    result = subprocess.run(
        ["git", "diff", "--quiet", "--", "simulation/", "datasets/stentguard_datasets/"],
        cwd=_REPO_ROOT,
    )
    assert result.returncode == 0, "simulation/ or datasets/stentguard_datasets/ has uncommitted changes"


# --------------------------------------------------------------------------
# Validation-check failure modes (fast, targeted, no full RF retraining).
# --------------------------------------------------------------------------


def test_validate_feature_names_rejects_wrong_count():
    with pytest.raises(ValueError, match="exactly 17"):
        _validate_feature_names(("flow_mean", "flow_std"))


def test_validate_feature_names_rejects_wrong_order_or_names():
    wrong_order = tuple(reversed(MODEL_FEATURE_COLUMNS))
    with pytest.raises(ValueError, match="canonical"):
        _validate_feature_names(wrong_order)


def test_validate_feature_names_rejects_leakage_column():
    tampered = ("stenosis_percentage",) + MODEL_FEATURE_COLUMNS[1:]
    with pytest.raises(ValueError, match="leakage"):
        _validate_feature_names(tampered)


def test_validate_feature_names_rejects_bookkeeping_column():
    tampered = ("run_id",) + MODEL_FEATURE_COLUMNS[1:]
    with pytest.raises(ValueError, match="bookkeeping"):
        _validate_feature_names(tampered)


def test_validate_classes_rejects_missing_canonical_class():
    with pytest.raises(ValueError, match="missing canonical"):
        _validate_classes(("healthy", "mild", "moderate"))


def test_validate_classes_rejects_unknown_class():
    with pytest.raises(ValueError, match="unexpected class label"):
        _validate_classes(("healthy", "mild", "moderate", "severe", "critical"))


def test_validate_classes_accepts_exact_canonical_set():
    _validate_classes(("healthy", "mild", "moderate", "severe"))  # must not raise


def test_validate_probabilities_rejects_empty_input():
    with pytest.raises(ValueError, match="no rows"):
        _validate_probabilities([], ("healthy", "mild", "moderate", "severe"))


def test_validate_probabilities_rejects_wrong_row_length():
    with pytest.raises(ValueError, match="row length"):
        _validate_probabilities([[0.5, 0.5]], ("healthy", "mild", "moderate", "severe"))


def test_validate_probabilities_rejects_non_finite_value():
    with pytest.raises(ValueError, match="non-finite"):
        _validate_probabilities(
            [[float("nan"), 0.3, 0.3, 0.4]], ("healthy", "mild", "moderate", "severe")
        )


def test_validate_probabilities_rejects_out_of_range_value():
    with pytest.raises(ValueError, match="out of \\[0, 1\\]"):
        _validate_probabilities(
            [[1.5, 0.3, 0.3, -1.1]], ("healthy", "mild", "moderate", "severe")
        )


def test_validate_probabilities_rejects_row_not_summing_to_one():
    with pytest.raises(ValueError, match="sum to ~1.0"):
        _validate_probabilities(
            [[0.1, 0.1, 0.1, 0.1]], ("healthy", "mild", "moderate", "severe")
        )


def test_analyze_rejects_n_bins_below_1(trained_medium_random_forest, medium_dataset):
    with pytest.raises(ValueError, match="n_bins"):
        analyze_random_forest_calibration(trained_medium_random_forest, medium_dataset, n_bins=0)


# --------------------------------------------------------------------------
# ClassCalibration / CalibrationReport are plain frozen dataclasses.
# --------------------------------------------------------------------------


def test_class_calibration_and_report_are_frozen(calibration_report):
    assert dataclasses.is_dataclass(calibration_report)
    with pytest.raises(dataclasses.FrozenInstanceError):
        calibration_report.mean_brier_score = 0.0  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        calibration_report.per_class[0].brier_score = 0.0  # type: ignore[misc]
