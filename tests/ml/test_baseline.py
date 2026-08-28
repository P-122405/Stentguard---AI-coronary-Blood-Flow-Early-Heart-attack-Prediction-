"""Tests for ml/stentguard_ml/training/baseline.py (Phase 4 Step 2:
the StandardScaler -> LogisticRegression baseline).

Split into two groups, same convention as tests/ml/test_loader.py:
- Behavioral tests against the real persisted Medium dataset, loaded
  once via a module-scoped fixture and reused.
- Structural/contract tests (pipeline shape, determinism, train-only
  fitting, val/test never touched during training) that use a small
  in-memory dataset where that's enough.

No test ever fits anything on val or test data, and no test tunes any
hyperparameter against test.
"""
from __future__ import annotations

import dataclasses
import statistics

import pytest
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ml.stentguard_ml.features.loader import (
    LoadedMLDataset,
    SplitMatrix,
    build_ml_dataset,
    load_medium_dataset,
)
from ml.stentguard_ml.training.baseline import (
    RANDOM_STATE,
    TrainedBaseline,
    build_baseline_pipeline,
    train_baseline,
    train_baseline_on_medium_dataset,
)
from simulation.stentguard_sim.scenarios import SEVERITY_CLASSES

from tests.ml.test_loader import _make_feature_record, _make_metadata_record


@pytest.fixture(scope="module")
def medium_dataset() -> LoadedMLDataset:
    return load_medium_dataset()


@pytest.fixture(scope="module")
def trained_medium_baseline(medium_dataset) -> TrainedBaseline:
    return train_baseline(medium_dataset)


def _balanced_small_dataset(n_per_class: int = 6) -> LoadedMLDataset:
    """A small, hand-built, class-balanced in-memory dataset spanning
    train/val/test and all four severity classes -- built entirely
    through the real loader (build_ml_dataset), never bypassing it."""
    stenosis_by_class = {"healthy": 5.0, "mild": 25.0, "moderate": 55.0, "severe": 80.0}
    # A distinct per-class flow_mean offset gives the classifier a
    # learnable signal, so a fitted model on this fixture isn't
    # degenerate (all-one-class) -- useful for prediction-shape checks.
    offset_by_class = {"healthy": 0.0, "mild": 10.0, "moderate": 20.0, "severe": 30.0}
    splits = ["train", "train", "train", "val", "test", "train"]

    feature_records = []
    metadata_records = []
    run_index = 0
    for severity_class, stenosis in stenosis_by_class.items():
        for i in range(n_per_class):
            run_id = f"run{run_index}"
            split = splits[i % len(splits)]
            feature_records.append(
                _make_feature_record(run_id, flow_mean=offset_by_class[severity_class] + i * 0.01)
            )
            metadata_records.append(
                _make_metadata_record(
                    run_id, severity_class=severity_class, stenosis_percentage=stenosis, split=split
                )
            )
            run_index += 1

    return build_ml_dataset(feature_records, metadata_records)


# --------------------------------------------------------------------------
# Pipeline structure.
# --------------------------------------------------------------------------


def test_build_baseline_pipeline_structure():
    pipeline = build_baseline_pipeline()
    assert isinstance(pipeline, Pipeline)
    assert [name for name, _ in pipeline.steps] == ["scaler", "classifier"]
    assert isinstance(pipeline.named_steps["scaler"], StandardScaler)
    assert isinstance(pipeline.named_steps["classifier"], LogisticRegression)


def test_build_baseline_pipeline_is_unfitted():
    pipeline = build_baseline_pipeline()
    assert not hasattr(pipeline.named_steps["scaler"], "mean_")
    assert not hasattr(pipeline.named_steps["classifier"], "coef_")


def test_build_baseline_pipeline_uses_fixed_random_state():
    pipeline = build_baseline_pipeline()
    assert pipeline.named_steps["classifier"].random_state == RANDOM_STATE


# --------------------------------------------------------------------------
# Training on the real Medium dataset.
# --------------------------------------------------------------------------


def test_train_baseline_on_medium_dataset_fits_successfully(trained_medium_baseline):
    assert isinstance(trained_medium_baseline, TrainedBaseline)
    classifier = trained_medium_baseline.pipeline.named_steps["classifier"]
    scaler = trained_medium_baseline.pipeline.named_steps["scaler"]
    assert hasattr(classifier, "coef_")
    assert hasattr(scaler, "mean_")


def test_trained_baseline_feature_names_match_loader(trained_medium_baseline, medium_dataset):
    assert trained_medium_baseline.feature_names == medium_dataset.feature_names
    assert len(trained_medium_baseline.feature_names) == 17


def test_trained_baseline_classes_are_the_four_severity_classes(trained_medium_baseline):
    assert set(trained_medium_baseline.classes_) <= set(SEVERITY_CLASSES)
    assert set(SEVERITY_CLASSES) == {"healthy", "mild", "moderate", "severe"}


def test_coef_shape_matches_features_and_classes(trained_medium_baseline):
    classifier = trained_medium_baseline.pipeline.named_steps["classifier"]
    n_classes = len(trained_medium_baseline.classes_)
    n_features = len(trained_medium_baseline.feature_names)
    # 4-class LogisticRegression fits one coefficient row per class.
    assert classifier.coef_.shape == (n_classes, n_features)


# --------------------------------------------------------------------------
# Preprocessing fitted on TRAIN ONLY.
# --------------------------------------------------------------------------


def test_scaler_statistics_match_train_split_only(trained_medium_baseline, medium_dataset):
    scaler = trained_medium_baseline.pipeline.named_steps["scaler"]
    for feature_index, feature_name in enumerate(medium_dataset.feature_names):
        train_column = [row[feature_index] for row in medium_dataset.X_train]
        expected_mean = statistics.fmean(train_column)
        assert scaler.mean_[feature_index] == pytest.approx(expected_mean), feature_name


def test_scaler_statistics_do_not_match_full_dataset_combined():
    # A cheap contrast check: if the scaler had been fit on
    # train+val+test combined, its mean would (almost certainly)
    # differ from the train-only mean computed independently above.
    # Uses the small fixture, where val/test are deliberately shifted
    # away from train by _balanced_small_dataset's offset_by_class.
    dataset = _balanced_small_dataset()
    trained = train_baseline(dataset)
    scaler = trained.pipeline.named_steps["scaler"]

    train_only_mean = statistics.fmean(row[0] for row in dataset.X_train)
    combined_mean = statistics.fmean(
        row[0] for row in dataset.X_train + dataset.X_val + dataset.X_test
    )
    assert scaler.mean_[0] == pytest.approx(train_only_mean)
    assert scaler.mean_[0] != pytest.approx(combined_mean)


def test_predicting_on_val_and_test_does_not_change_fitted_scaler(trained_medium_baseline, medium_dataset):
    scaler = trained_medium_baseline.pipeline.named_steps["scaler"]
    mean_before = list(scaler.mean_)

    trained_medium_baseline.pipeline.predict(medium_dataset.X_val)
    trained_medium_baseline.pipeline.predict(medium_dataset.X_test)

    assert list(scaler.mean_) == mean_before


# --------------------------------------------------------------------------
# val/test never touched during training (no leakage, no tuning-on-test).
# --------------------------------------------------------------------------


class _PoisonedSequence(list):
    """A list that raises if iterated or indexed -- used to prove
    training code never accesses it."""

    def __iter__(self):
        raise AssertionError("test/val split must never be accessed during training")

    def __getitem__(self, item):
        raise AssertionError("test/val split must never be accessed during training")


def test_training_never_accesses_test_split(medium_dataset):
    poisoned_test = SplitMatrix(
        X=_PoisonedSequence(medium_dataset.test.X),
        y=_PoisonedSequence(medium_dataset.test.y),
        run_ids=list(medium_dataset.test.run_ids),
        case_ids=list(medium_dataset.test.case_ids),
        window_indices=list(medium_dataset.test.window_indices),
    )
    poisoned_dataset = dataclasses.replace(medium_dataset, test=poisoned_test)
    trained = train_baseline(poisoned_dataset)
    assert isinstance(trained, TrainedBaseline)


def test_training_never_accesses_val_split(medium_dataset):
    poisoned_val = SplitMatrix(
        X=_PoisonedSequence(medium_dataset.val.X),
        y=_PoisonedSequence(medium_dataset.val.y),
        run_ids=list(medium_dataset.val.run_ids),
        case_ids=list(medium_dataset.val.case_ids),
        window_indices=list(medium_dataset.val.window_indices),
    )
    poisoned_dataset = dataclasses.replace(medium_dataset, val=poisoned_val)
    trained = train_baseline(poisoned_dataset)
    assert isinstance(trained, TrainedBaseline)


def test_trained_baseline_holds_no_reference_to_dataset_or_its_splits():
    field_names = {f.name for f in dataclasses.fields(TrainedBaseline)}
    assert field_names == {"pipeline", "feature_names", "classes_"}


# --------------------------------------------------------------------------
# Determinism.
# --------------------------------------------------------------------------


def test_training_is_deterministic_given_fixed_random_state(medium_dataset):
    first = train_baseline(medium_dataset, random_state=42)
    second = train_baseline(medium_dataset, random_state=42)

    coef_first = first.pipeline.named_steps["classifier"].coef_
    coef_second = second.pipeline.named_steps["classifier"].coef_
    assert coef_first.tolist() == coef_second.tolist()

    preds_first = first.pipeline.predict(medium_dataset.X_val)
    preds_second = second.pipeline.predict(medium_dataset.X_val)
    assert list(preds_first) == list(preds_second)


# --------------------------------------------------------------------------
# Predictions are valid labels.
# --------------------------------------------------------------------------


def test_val_predictions_are_valid_severity_class_labels(trained_medium_baseline, medium_dataset):
    predictions = trained_medium_baseline.pipeline.predict(medium_dataset.X_val)
    assert set(predictions) <= set(SEVERITY_CLASSES)
    assert len(predictions) == len(medium_dataset.X_val)


def test_predict_proba_rows_sum_to_one(trained_medium_baseline, medium_dataset):
    probabilities = trained_medium_baseline.pipeline.predict_proba(medium_dataset.X_val[:20])
    for row in probabilities:
        assert row.sum() == pytest.approx(1.0)


# --------------------------------------------------------------------------
# Failure modes.
# --------------------------------------------------------------------------


def test_train_baseline_raises_on_empty_train_split(medium_dataset):
    empty_train = SplitMatrix(X=[], y=[], run_ids=[], case_ids=[], window_indices=[])
    dataset_with_empty_train = dataclasses.replace(medium_dataset, train=empty_train)
    with pytest.raises(ValueError, match="X_train is empty"):
        train_baseline(dataset_with_empty_train)


# --------------------------------------------------------------------------
# Small in-memory end-to-end sanity (independent of the persisted
# Medium dataset).
# --------------------------------------------------------------------------


def test_small_in_memory_dataset_trains_and_predicts_end_to_end():
    dataset = _balanced_small_dataset()
    trained = train_baseline(dataset)
    predictions = trained.pipeline.predict(dataset.X_val)
    assert len(predictions) == len(dataset.X_val)
    assert set(predictions) <= set(SEVERITY_CLASSES)


def test_train_baseline_on_medium_dataset_convenience_wrapper_matches_manual_path():
    manual = train_baseline(load_medium_dataset())
    convenience = train_baseline_on_medium_dataset()
    assert manual.classes_ == convenience.classes_
    assert manual.feature_names == convenience.feature_names
    coef_manual = manual.pipeline.named_steps["classifier"].coef_
    coef_convenience = convenience.pipeline.named_steps["classifier"].coef_
    assert coef_manual.tolist() == coef_convenience.tolist()
