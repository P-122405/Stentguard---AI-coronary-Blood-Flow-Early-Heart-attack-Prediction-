"""Tests for ml/stentguard_ml/evaluation/importance.py (Phase 4 Step
6: native + validation-permutation importance for the fixed Random
Forest baseline).

Heavy (permutation_importance-driving) calls are kept to a minimum:
a module-scoped fixture computes the real report once and most tests
reuse it; only determinism, val-only-usage, and test-split-isolation
checks require an additional independent call.
"""
from __future__ import annotations

import dataclasses
import subprocess
from pathlib import Path

import pytest

from datasets.stentguard_datasets.schema import LEAKAGE_COLUMNS
from ml.stentguard_ml.evaluation.importance import (
    PERMUTATION_N_REPEATS,
    PERMUTATION_RANDOM_STATE,
    PERMUTATION_SCORING,
    FeatureImportance,
    ImportanceReport,
    _validate_feature_names,
    _validate_native_importances,
    _validate_permutation_importances,
    _validate_ranks,
    analyze_random_forest_importance,
    cumulative_native_importance,
    cumulative_permutation_importance,
)
from ml.stentguard_ml.features.loader import (
    BOOKKEEPING_COLUMNS,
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
def importance_report(trained_medium_random_forest, medium_dataset) -> ImportanceReport:
    return analyze_random_forest_importance(trained_medium_random_forest, medium_dataset)


# --------------------------------------------------------------------------
# Exact feature count / name alignment.
# --------------------------------------------------------------------------


def test_exactly_17_features_reported(importance_report):
    assert len(importance_report.feature_names) == 17
    assert len(importance_report.features) == 17


def test_feature_names_match_canonical_model_feature_columns(importance_report, trained_medium_random_forest):
    assert importance_report.feature_names == MODEL_FEATURE_COLUMNS
    assert importance_report.feature_names == trained_medium_random_forest.feature_names


def test_features_are_in_canonical_order_internally(importance_report):
    assert tuple(f.feature_name for f in importance_report.features) == MODEL_FEATURE_COLUMNS


def test_no_duplicate_feature_names(importance_report):
    names = [f.feature_name for f in importance_report.features]
    assert len(names) == len(set(names)) == 17


# --------------------------------------------------------------------------
# native_rank: 1-indexed, deterministic, covers 1..17 exactly once.
# --------------------------------------------------------------------------


def test_every_feature_has_a_native_rank(importance_report):
    for feature in importance_report.features:
        assert isinstance(feature.native_rank, int)


def test_native_ranks_are_exactly_a_permutation_of_1_through_17(importance_report):
    ranks = sorted(f.native_rank for f in importance_report.features)
    assert ranks == list(range(1, 18))


def test_native_rank_1_is_the_highest_native_importance(importance_report):
    rank_1_feature = next(f for f in importance_report.features if f.native_rank == 1)
    max_importance = max(f.native_importance for f in importance_report.features)
    assert rank_1_feature.native_importance == pytest.approx(max_importance)


def test_native_rank_17_is_the_lowest_native_importance(importance_report):
    rank_17_feature = next(f for f in importance_report.features if f.native_rank == 17)
    min_importance = min(f.native_importance for f in importance_report.features)
    assert rank_17_feature.native_importance == pytest.approx(min_importance)


def test_ranked_by_native_importance_order_matches_native_rank_field(importance_report):
    ranked = importance_report.ranked_by_native_importance()
    assert [f.native_rank for f in ranked] == list(range(1, 18))


def test_native_rank_is_consistent_with_descending_native_importance(importance_report):
    ranked = importance_report.ranked_by_native_importance()
    importances = [f.native_importance for f in ranked]
    assert importances == sorted(importances, reverse=True)


def test_validate_ranks_accepts_a_valid_permutation():
    features = tuple(
        FeatureImportance(
            feature_name=f"f{i}",
            native_importance=1.0 / 17,
            native_rank=i,
            permutation_importance_mean=0.0,
            permutation_importance_std=0.0,
        )
        for i in range(1, 18)
    )
    _validate_ranks(features)  # must not raise


def test_validate_ranks_rejects_a_duplicate_rank():
    features = tuple(
        FeatureImportance(
            feature_name=f"f{i}",
            native_importance=1.0 / 17,
            native_rank=1,  # every feature claims rank 1
            permutation_importance_mean=0.0,
            permutation_importance_std=0.0,
        )
        for i in range(1, 18)
    )
    with pytest.raises(ValueError, match="permutation of"):
        _validate_ranks(features)


def test_validate_ranks_rejects_a_missing_rank():
    features = tuple(
        FeatureImportance(
            feature_name=f"f{i}",
            native_importance=1.0 / 17,
            native_rank=i + 1,  # ranks 2..18, never 1
            permutation_importance_mean=0.0,
            permutation_importance_std=0.0,
        )
        for i in range(1, 18)
    )
    with pytest.raises(ValueError, match="permutation of"):
        _validate_ranks(features)


# --------------------------------------------------------------------------
# Native importance extraction / normalization.
# --------------------------------------------------------------------------


def test_native_importance_matches_model_feature_importances_exactly(
    importance_report, trained_medium_random_forest
):
    native_from_model = trained_medium_random_forest.model.feature_importances_
    for index, feature in enumerate(importance_report.features):
        assert feature.native_importance == pytest.approx(float(native_from_model[index]))


def test_native_importances_are_finite_and_non_negative(importance_report):
    for feature in importance_report.features:
        assert feature.native_importance >= 0.0


def test_native_importances_sum_to_approximately_one(importance_report):
    total = sum(f.native_importance for f in importance_report.features)
    assert total == pytest.approx(1.0, abs=1e-6)


# --------------------------------------------------------------------------
# Permutation importance shape/finiteness.
# --------------------------------------------------------------------------


def test_permutation_importance_has_17_features(importance_report):
    assert len(importance_report.features) == 17


def test_permutation_importance_values_are_finite(importance_report):
    import math

    for feature in importance_report.features:
        assert math.isfinite(feature.permutation_importance_mean)
        assert math.isfinite(feature.permutation_importance_std)


def test_permutation_configuration_is_the_fixed_deterministic_values():
    assert PERMUTATION_SCORING == "f1_macro"
    assert PERMUTATION_N_REPEATS == 10
    assert PERMUTATION_RANDOM_STATE == 0
    assert dataclasses.fields  # smoke-check imports resolved


# --------------------------------------------------------------------------
# No leakage/bookkeeping columns present.
# --------------------------------------------------------------------------


def test_no_leakage_columns_present(importance_report):
    assert not (set(importance_report.feature_names) & set(LEAKAGE_COLUMNS))


def test_no_bookkeeping_columns_present(importance_report):
    assert not (set(importance_report.feature_names) & set(BOOKKEEPING_COLUMNS))


# --------------------------------------------------------------------------
# Ranking utilities.
# --------------------------------------------------------------------------


def test_ranked_by_native_importance_is_sorted_descending(importance_report):
    ranked = importance_report.ranked_by_native_importance()
    values = [f.native_importance for f in ranked]
    assert values == sorted(values, reverse=True)
    assert set(f.feature_name for f in ranked) == set(MODEL_FEATURE_COLUMNS)


def test_ranked_by_permutation_importance_is_sorted_descending(importance_report):
    ranked = importance_report.ranked_by_permutation_importance()
    values = [f.permutation_importance_mean for f in ranked]
    assert values == sorted(values, reverse=True)


def test_cumulative_native_importance_is_monotonic_and_bounded(importance_report):
    top3 = cumulative_native_importance(importance_report, 3)
    top5 = cumulative_native_importance(importance_report, 5)
    top10 = cumulative_native_importance(importance_report, 10)
    assert 0.0 <= top3 <= top5 <= top10 <= 1.0 + 1e-9


def test_cumulative_permutation_importance_top3_is_sum_of_top3_ranked(importance_report):
    ranked = importance_report.ranked_by_permutation_importance()
    expected = sum(f.permutation_importance_mean for f in ranked[:3])
    assert cumulative_permutation_importance(importance_report, 3) == pytest.approx(expected)


# --------------------------------------------------------------------------
# Determinism: repeated analysis gives identical results.
# --------------------------------------------------------------------------


def test_repeated_analysis_gives_identical_results(trained_medium_random_forest, medium_dataset):
    first = analyze_random_forest_importance(trained_medium_random_forest, medium_dataset)
    second = analyze_random_forest_importance(trained_medium_random_forest, medium_dataset)
    assert first == second


# --------------------------------------------------------------------------
# Validation split is used for permutation importance (not train/test).
# --------------------------------------------------------------------------


def test_permutation_importance_is_computed_on_the_validation_split(
    trained_medium_random_forest, medium_dataset, monkeypatch
):
    import ml.stentguard_ml.evaluation.importance as importance_module

    original_permutation_importance = importance_module.permutation_importance
    captured = {}

    def _spy(estimator, X, y, **kwargs):
        captured["X"] = X
        captured["y"] = y
        captured["kwargs"] = kwargs
        return original_permutation_importance(estimator, X, y, **kwargs)

    monkeypatch.setattr(importance_module, "permutation_importance", _spy)
    analyze_random_forest_importance(trained_medium_random_forest, medium_dataset)

    assert captured["X"] is medium_dataset.X_val
    assert captured["y"] is medium_dataset.y_val
    assert len(captured["X"]) == len(medium_dataset.X_val)
    assert len(captured["X"]) != len(medium_dataset.X_train)
    assert len(captured["X"]) != len(medium_dataset.X_test)
    assert captured["kwargs"]["scoring"] == "f1_macro"
    assert captured["kwargs"]["n_repeats"] == 10
    assert captured["kwargs"]["random_state"] == 0
    assert captured["kwargs"]["n_jobs"] == -1


# --------------------------------------------------------------------------
# Test split is never accessed (poisoned-split technique, as in
# test_loader.py / test_baseline.py / test_random_forest.py).
# --------------------------------------------------------------------------


class _PoisonedSequence(list):
    def __iter__(self):
        raise AssertionError("test split must never be accessed during importance analysis")

    def __getitem__(self, item):
        raise AssertionError("test split must never be accessed during importance analysis")


def test_train_and_test_splits_never_accessed_during_importance_analysis(
    trained_medium_random_forest, medium_dataset
):
    # Poison train AND test simultaneously (one heavy permutation_importance
    # call instead of two) -- proves neither is ever touched, only val is.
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
    report = analyze_random_forest_importance(trained_medium_random_forest, poisoned_dataset)
    assert isinstance(report, ImportanceReport)


# --------------------------------------------------------------------------
# Model parameters/tree structure remain unchanged after analysis.
# --------------------------------------------------------------------------


def test_model_unchanged_after_importance_analysis(trained_medium_random_forest, medium_dataset):
    model = trained_medium_random_forest.model
    importances_before = model.feature_importances_.copy()
    first_tree_node_count_before = model.estimators_[0].tree_.node_count
    n_estimators_before = len(model.estimators_)
    classes_before = tuple(model.classes_)

    analyze_random_forest_importance(trained_medium_random_forest, medium_dataset)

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

    analyze_random_forest_importance(trained_medium_random_forest, medium_dataset)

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


def test_validate_native_importances_rejects_length_mismatch():
    with pytest.raises(ValueError, match="length"):
        _validate_native_importances([0.5, 0.5], MODEL_FEATURE_COLUMNS)


def test_validate_native_importances_rejects_negative_value():
    values = [0.0] * 17
    values[0] = -0.1
    values[1] = 1.1
    with pytest.raises(ValueError, match="negative"):
        _validate_native_importances(values, MODEL_FEATURE_COLUMNS)


def test_validate_native_importances_rejects_non_finite_value():
    values = [1.0 / 17] * 17
    values[0] = float("nan")
    with pytest.raises(ValueError, match="non-finite"):
        _validate_native_importances(values, MODEL_FEATURE_COLUMNS)


def test_validate_native_importances_rejects_sum_far_from_one():
    values = [0.01] * 17  # sums to 0.17, not ~1.0
    with pytest.raises(ValueError, match="sum"):
        _validate_native_importances(values, MODEL_FEATURE_COLUMNS)


def test_validate_permutation_importances_rejects_length_mismatch():
    class _FakePermResult:
        importances_mean = [0.1, 0.2]
        importances_std = [0.01, 0.02]

    with pytest.raises(ValueError, match="length"):
        _validate_permutation_importances(_FakePermResult(), MODEL_FEATURE_COLUMNS)


def test_validate_permutation_importances_rejects_non_finite_mean():
    class _FakePermResult:
        importances_mean = [float("inf")] + [0.0] * 16
        importances_std = [0.0] * 17

    with pytest.raises(ValueError, match="non-finite"):
        _validate_permutation_importances(_FakePermResult(), MODEL_FEATURE_COLUMNS)
