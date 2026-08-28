"""Tests for ml/stentguard_ml/evaluation/metrics.py (Phase 4 Step 3:
baseline evaluation).

Split into two groups, same convention as test_loader.py/test_baseline.py:
- Hand-computed small examples (exact-value checks against
  independently worked-out precision/recall/F1/confusion matrix).
- Behavioral tests against the real trained baseline + persisted
  Medium dataset (val AND test), loaded/trained once via
  module-scoped fixtures and reused.

No test here retrains, refits, or mutates the trained pipeline, and
none mutates the loaded dataset.
"""
from __future__ import annotations

import copy

import pytest

from ml.stentguard_ml.evaluation.metrics import (
    CANONICAL_CLASS_LABELS,
    EvaluationResult,
    PerClassMetrics,
    evaluate_baseline_on_split,
    evaluate_baseline_on_val_and_test,
    evaluate_predictions,
)
from ml.stentguard_ml.features.loader import load_medium_dataset
from ml.stentguard_ml.training.baseline import train_baseline

# --------------------------------------------------------------------------
# Module-scoped fixtures: load + train once, reused by every real-data test.
# --------------------------------------------------------------------------


@pytest.fixture(scope="module")
def medium_dataset():
    return load_medium_dataset()


@pytest.fixture(scope="module")
def trained_medium_baseline(medium_dataset):
    return train_baseline(medium_dataset)


@pytest.fixture(scope="module")
def medium_val_and_test_results(trained_medium_baseline, medium_dataset):
    return evaluate_baseline_on_val_and_test(trained_medium_baseline, medium_dataset)


# --------------------------------------------------------------------------
# Canonical class ordering.
# --------------------------------------------------------------------------


def test_canonical_class_labels_are_healthy_mild_moderate_severe_in_order():
    assert CANONICAL_CLASS_LABELS == ("healthy", "mild", "moderate", "severe")


# --------------------------------------------------------------------------
# Hand-computed small example.
#
# y_true = [healthy, healthy, mild, mild, moderate, moderate, severe, severe]
# y_pred = [healthy, mild,    mild, mild, moderate, severe,   severe, severe]
#
# Confusion matrix (rows=true, cols=pred, canonical order):
#            healthy mild moderate severe
# healthy   [   1      1      0       0  ]
# mild      [   0      2      0       0  ]
# moderate  [   0      0      1       1  ]
# severe    [   0      0      0       2  ]
#
# Per-class (canonical order):
#   healthy:  TP=1 FP=0 FN=1 -> precision=1/1=1.0, recall=1/2=0.5, f1=2*1*0.5/1.5=0.6667
#   mild:     TP=2 FP=1 FN=0 -> precision=2/3=0.6667, recall=2/2=1.0, f1=2*(2/3)*1/(2/3+1)=0.8
#   moderate: TP=1 FP=0 FN=1 -> precision=1/1=1.0, recall=1/2=0.5, f1=0.6667
#   severe:   TP=2 FP=1 FN=0 -> precision=2/3=0.6667, recall=2/2=1.0, f1=0.8
#
# accuracy = (1+2+1+2)/8 = 6/8 = 0.75
# macro precision = (1.0 + 0.6667 + 1.0 + 0.6667)/4 = 0.8333
# macro recall = (0.5 + 1.0 + 0.5 + 1.0)/4 = 0.75
# macro f1 = (0.6667 + 0.8 + 0.6667 + 0.8)/4 = 0.7333
# --------------------------------------------------------------------------

_HAND_Y_TRUE = ["healthy", "healthy", "mild", "mild", "moderate", "moderate", "severe", "severe"]
_HAND_Y_PRED = ["healthy", "mild", "mild", "mild", "moderate", "severe", "severe", "severe"]


def test_hand_computed_accuracy():
    result = evaluate_predictions(_HAND_Y_TRUE, _HAND_Y_PRED, split_name="hand")
    assert result.accuracy == pytest.approx(0.75)


def test_hand_computed_macro_precision_recall_f1():
    result = evaluate_predictions(_HAND_Y_TRUE, _HAND_Y_PRED, split_name="hand")
    assert result.macro_precision == pytest.approx(0.8333333333, abs=1e-6)
    assert result.macro_recall == pytest.approx(0.75, abs=1e-6)
    assert result.macro_f1 == pytest.approx(0.7333333333, abs=1e-6)


def test_hand_computed_per_class_metrics():
    result = evaluate_predictions(_HAND_Y_TRUE, _HAND_Y_PRED, split_name="hand")
    by_label = {pc.label: pc for pc in result.per_class}

    assert by_label["healthy"].precision == pytest.approx(1.0)
    assert by_label["healthy"].recall == pytest.approx(0.5)
    assert by_label["healthy"].f1 == pytest.approx(0.6666666667, abs=1e-6)
    assert by_label["healthy"].support == 2

    assert by_label["mild"].precision == pytest.approx(0.6666666667, abs=1e-6)
    assert by_label["mild"].recall == pytest.approx(1.0)
    assert by_label["mild"].f1 == pytest.approx(0.8, abs=1e-6)
    assert by_label["mild"].support == 2

    assert by_label["moderate"].precision == pytest.approx(1.0)
    assert by_label["moderate"].recall == pytest.approx(0.5)
    assert by_label["moderate"].support == 2

    assert by_label["severe"].precision == pytest.approx(0.6666666667, abs=1e-6)
    assert by_label["severe"].recall == pytest.approx(1.0)
    assert by_label["severe"].support == 2


def test_hand_computed_confusion_matrix():
    result = evaluate_predictions(_HAND_Y_TRUE, _HAND_Y_PRED, split_name="hand")
    assert result.confusion_matrix == (
        (1, 1, 0, 0),
        (0, 2, 0, 0),
        (0, 0, 1, 1),
        (0, 0, 0, 2),
    )


def test_hand_computed_per_class_order_matches_canonical_labels():
    result = evaluate_predictions(_HAND_Y_TRUE, _HAND_Y_PRED, split_name="hand")
    assert tuple(pc.label for pc in result.per_class) == CANONICAL_CLASS_LABELS
    assert result.class_labels == CANONICAL_CLASS_LABELS


def test_perfect_predictions_give_all_ones():
    y = ["healthy", "mild", "moderate", "severe"] * 3
    result = evaluate_predictions(y, y, split_name="perfect")
    assert result.accuracy == pytest.approx(1.0)
    assert result.macro_precision == pytest.approx(1.0)
    assert result.macro_recall == pytest.approx(1.0)
    assert result.macro_f1 == pytest.approx(1.0)
    for pc in result.per_class:
        assert pc.precision == pytest.approx(1.0)
        assert pc.recall == pytest.approx(1.0)
        assert pc.f1 == pytest.approx(1.0)


# --------------------------------------------------------------------------
# Canonical ordering preserved even with an unusual/skewed distribution.
# --------------------------------------------------------------------------


def test_class_absent_from_split_still_appears_with_zero_metrics():
    # No "severe" at all in this split -- canonical ordering, and a
    # zero row/column for severe, must still be preserved rather than
    # the result silently shrinking to 3 classes.
    y_true = ["healthy", "healthy", "mild", "moderate"]
    y_pred = ["healthy", "mild", "mild", "moderate"]
    result = evaluate_predictions(y_true, y_pred, split_name="skewed")

    assert result.class_labels == CANONICAL_CLASS_LABELS
    assert len(result.per_class) == 4
    severe_metrics = result.per_class[3]
    assert severe_metrics.label == "severe"
    assert severe_metrics.support == 0
    assert severe_metrics.precision == 0.0
    assert severe_metrics.recall == 0.0
    assert result.confusion_matrix[3] == (0, 0, 0, 0)
    assert all(row[3] == 0 for row in result.confusion_matrix)


# --------------------------------------------------------------------------
# Confusion matrix shape.
# --------------------------------------------------------------------------


def test_confusion_matrix_is_always_4x4():
    result = evaluate_predictions(["healthy"], ["healthy"], split_name="single")
    assert len(result.confusion_matrix) == 4
    assert all(len(row) == 4 for row in result.confusion_matrix)


# --------------------------------------------------------------------------
# Input validation.
# --------------------------------------------------------------------------


def test_length_mismatch_is_rejected():
    with pytest.raises(ValueError, match="length mismatch"):
        evaluate_predictions(["healthy", "mild"], ["healthy"], split_name="bad")


def test_empty_input_is_rejected():
    with pytest.raises(ValueError, match="empty"):
        evaluate_predictions([], [], split_name="empty")


def test_invalid_true_label_is_rejected():
    with pytest.raises(ValueError, match="not in canonical severity classes"):
        evaluate_predictions(["critical"], ["healthy"], split_name="bad")


def test_invalid_predicted_label_is_rejected():
    with pytest.raises(ValueError, match="not in canonical severity classes"):
        evaluate_predictions(["healthy"], ["critical"], split_name="bad")


# --------------------------------------------------------------------------
# Real trained baseline + real persisted Medium dataset: val AND test.
# --------------------------------------------------------------------------


def test_val_and_test_evaluation_both_succeed_on_medium_dataset(medium_val_and_test_results):
    assert set(medium_val_and_test_results) == {"val", "test"}
    for split_name, result in medium_val_and_test_results.items():
        assert isinstance(result, EvaluationResult)
        assert result.split_name == split_name
        assert result.class_labels == CANONICAL_CLASS_LABELS
        assert 0.0 <= result.accuracy <= 1.0
        assert 0.0 <= result.macro_precision <= 1.0
        assert 0.0 <= result.macro_recall <= 1.0
        assert 0.0 <= result.macro_f1 <= 1.0
        assert len(result.per_class) == 4
        assert len(result.confusion_matrix) == 4
        assert all(len(row) == 4 for row in result.confusion_matrix)


def test_val_and_test_sample_counts_match_loader_split_sizes(
    medium_val_and_test_results, medium_dataset
):
    assert medium_val_and_test_results["val"].n_samples == len(medium_dataset.X_val)
    assert medium_val_and_test_results["test"].n_samples == len(medium_dataset.X_test)


def test_val_and_test_confusion_matrix_totals_match_sample_counts(medium_val_and_test_results):
    for result in medium_val_and_test_results.values():
        total = sum(sum(row) for row in result.confusion_matrix)
        assert total == result.n_samples


def test_val_and_test_per_class_support_sums_to_sample_count(medium_val_and_test_results):
    for result in medium_val_and_test_results.values():
        assert sum(pc.support for pc in result.per_class) == result.n_samples


# --------------------------------------------------------------------------
# Evaluation must not mutate the dataset or the trained pipeline.
# --------------------------------------------------------------------------


def test_evaluation_does_not_mutate_the_dataset(trained_medium_baseline, medium_dataset):
    x_val_before = copy.deepcopy(medium_dataset.X_val)
    y_val_before = copy.deepcopy(medium_dataset.y_val)
    x_test_before = copy.deepcopy(medium_dataset.X_test)
    y_test_before = copy.deepcopy(medium_dataset.y_test)

    evaluate_baseline_on_val_and_test(trained_medium_baseline, medium_dataset)

    assert medium_dataset.X_val == x_val_before
    assert medium_dataset.y_val == y_val_before
    assert medium_dataset.X_test == x_test_before
    assert medium_dataset.y_test == y_test_before


def test_evaluation_does_not_refit_or_modify_the_trained_pipeline(
    trained_medium_baseline, medium_dataset
):
    classifier = trained_medium_baseline.pipeline.named_steps["classifier"]
    scaler = trained_medium_baseline.pipeline.named_steps["scaler"]
    coef_before = classifier.coef_.copy()
    mean_before = scaler.mean_.copy()

    evaluate_baseline_on_val_and_test(trained_medium_baseline, medium_dataset)

    assert (classifier.coef_ == coef_before).all()
    assert (scaler.mean_ == mean_before).all()


def test_evaluate_baseline_on_split_calls_predict_not_fit(trained_medium_baseline, medium_dataset, monkeypatch):
    pipeline = trained_medium_baseline.pipeline
    original_fit = pipeline.fit

    def _fail_if_called(*args, **kwargs):
        raise AssertionError("evaluation must never call pipeline.fit()")

    monkeypatch.setattr(pipeline, "fit", _fail_if_called)
    try:
        evaluate_baseline_on_split(
            trained_medium_baseline, medium_dataset.X_val, medium_dataset.y_val, split_name="val"
        )
    finally:
        monkeypatch.setattr(pipeline, "fit", original_fit)


def test_repeated_evaluation_is_deterministic(trained_medium_baseline, medium_dataset):
    first = evaluate_baseline_on_val_and_test(trained_medium_baseline, medium_dataset)
    second = evaluate_baseline_on_val_and_test(trained_medium_baseline, medium_dataset)
    assert first["val"] == second["val"]
    assert first["test"] == second["test"]
