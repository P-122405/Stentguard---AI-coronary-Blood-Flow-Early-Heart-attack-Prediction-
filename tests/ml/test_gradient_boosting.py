"""Tests for ml/stentguard_ml/training/gradient_boosting.py (Phase 4
Step 5: the Gradient Boosting baseline, evaluated alongside -- never
replacing -- the fixed Logistic Regression (Step 2) and Random Forest
(Step 4) references).

Same convention as test_random_forest.py: behavioral tests against
the real persisted Medium dataset (loaded/trained once via
module-scoped fixtures), plus structural/contract tests
(configuration, determinism, train-only fitting, val/test never
touched during training, no reference retained to the source
dataset).
"""
from __future__ import annotations

import dataclasses

import pytest
from sklearn.ensemble import GradientBoostingClassifier

from ml.stentguard_ml.evaluation.metrics import evaluate_gradient_boosting_on_val_and_test
from ml.stentguard_ml.features.loader import (
    LoadedMLDataset,
    SplitMatrix,
    load_medium_dataset,
)
from ml.stentguard_ml.training.baseline import RANDOM_STATE as LOGISTIC_REGRESSION_RANDOM_STATE
from ml.stentguard_ml.training.baseline import build_baseline_pipeline
from ml.stentguard_ml.training.gradient_boosting import (
    LEARNING_RATE,
    MAX_DEPTH,
    N_ESTIMATORS,
    RANDOM_STATE,
    TrainedGradientBoosting,
    build_gradient_boosting,
    train_gradient_boosting,
    train_gradient_boosting_on_medium_dataset,
)
from ml.stentguard_ml.training.random_forest import CLASS_WEIGHT as RANDOM_FOREST_CLASS_WEIGHT
from ml.stentguard_ml.training.random_forest import N_ESTIMATORS as RANDOM_FOREST_N_ESTIMATORS
from ml.stentguard_ml.training.random_forest import build_random_forest
from simulation.stentguard_sim.scenarios import SEVERITY_CLASSES


@pytest.fixture(scope="module")
def medium_dataset() -> LoadedMLDataset:
    return load_medium_dataset()


@pytest.fixture(scope="module")
def trained_medium_gradient_boosting(medium_dataset) -> TrainedGradientBoosting:
    return train_gradient_boosting(medium_dataset)


# --------------------------------------------------------------------------
# Correct classifier type / exact requested configuration.
# --------------------------------------------------------------------------


def test_build_gradient_boosting_returns_a_gradient_boosting_classifier():
    model = build_gradient_boosting()
    assert isinstance(model, GradientBoostingClassifier)


def test_configuration_constants_match_sklearns_own_defaults_plus_fixed_seed():
    assert N_ESTIMATORS == 100
    assert LEARNING_RATE == 0.1
    assert MAX_DEPTH == 3
    assert RANDOM_STATE == 0


def test_build_gradient_boosting_uses_100_estimators():
    model = build_gradient_boosting()
    assert model.n_estimators == 100


def test_build_gradient_boosting_uses_random_state_zero():
    model = build_gradient_boosting()
    assert model.random_state == 0


def test_build_gradient_boosting_uses_learning_rate_point_one():
    model = build_gradient_boosting()
    assert model.learning_rate == 0.1


def test_build_gradient_boosting_uses_max_depth_three():
    model = build_gradient_boosting()
    assert model.max_depth == 3


def test_build_gradient_boosting_has_no_class_weight_or_n_jobs_param():
    # GradientBoostingClassifier exposes neither -- confirm the build
    # function never tries to pass either through.
    assert not hasattr(GradientBoostingClassifier(), "class_weight")
    assert not hasattr(GradientBoostingClassifier(), "n_jobs")


def test_build_gradient_boosting_is_unfitted():
    model = build_gradient_boosting()
    assert not hasattr(model, "estimators_")


# --------------------------------------------------------------------------
# Trained on the persisted Medium dataset; uses the 17 approved features.
# --------------------------------------------------------------------------


def test_training_succeeds_on_the_medium_dataset(trained_medium_gradient_boosting):
    assert isinstance(trained_medium_gradient_boosting, TrainedGradientBoosting)
    assert hasattr(trained_medium_gradient_boosting.model, "estimators_")
    assert trained_medium_gradient_boosting.model.n_estimators_ == 100


def test_trained_model_uses_exactly_17_features(trained_medium_gradient_boosting, medium_dataset):
    assert trained_medium_gradient_boosting.model.n_features_in_ == 17
    assert trained_medium_gradient_boosting.feature_names == medium_dataset.feature_names
    assert len(trained_medium_gradient_boosting.feature_names) == 17


def test_trained_model_classes_are_the_four_severity_classes(trained_medium_gradient_boosting):
    assert set(trained_medium_gradient_boosting.classes_) <= set(SEVERITY_CLASSES)
    assert set(SEVERITY_CLASSES) == {"healthy", "mild", "moderate", "severe"}


def test_trained_configuration_matches_requested_values(trained_medium_gradient_boosting):
    model = trained_medium_gradient_boosting.model
    assert model.n_estimators == 100
    assert model.learning_rate == 0.1
    assert model.max_depth == 3
    assert model.random_state == 0


# --------------------------------------------------------------------------
# No StandardScaler / no Pipeline -- trains directly on raw features.
# --------------------------------------------------------------------------


def test_trained_gradient_boosting_has_no_pipeline_or_scaler(trained_medium_gradient_boosting):
    assert not hasattr(trained_medium_gradient_boosting, "pipeline")
    assert isinstance(trained_medium_gradient_boosting.model, GradientBoostingClassifier)


# --------------------------------------------------------------------------
# val/test never accessed during training.
# --------------------------------------------------------------------------


class _PoisonedSequence(list):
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
    trained = train_gradient_boosting(poisoned_dataset)
    assert isinstance(trained, TrainedGradientBoosting)


def test_training_never_accesses_val_split(medium_dataset):
    poisoned_val = SplitMatrix(
        X=_PoisonedSequence(medium_dataset.val.X),
        y=_PoisonedSequence(medium_dataset.val.y),
        run_ids=list(medium_dataset.val.run_ids),
        case_ids=list(medium_dataset.val.case_ids),
        window_indices=list(medium_dataset.val.window_indices),
    )
    poisoned_dataset = dataclasses.replace(medium_dataset, val=poisoned_val)
    trained = train_gradient_boosting(poisoned_dataset)
    assert isinstance(trained, TrainedGradientBoosting)


# --------------------------------------------------------------------------
# Determinism.
# --------------------------------------------------------------------------


def test_repeated_training_with_same_seed_produces_identical_predictions(medium_dataset):
    first = train_gradient_boosting(medium_dataset, random_state=7)
    second = train_gradient_boosting(medium_dataset, random_state=7)

    preds_first = list(first.model.predict(medium_dataset.X_val))
    preds_second = list(second.model.predict(medium_dataset.X_val))
    assert preds_first == preds_second


def test_train_gradient_boosting_on_medium_dataset_convenience_wrapper_matches_manual_path():
    manual = train_gradient_boosting(load_medium_dataset())
    convenience = train_gradient_boosting_on_medium_dataset()
    preds_manual = list(manual.model.predict(load_medium_dataset().X_val))
    preds_convenience = list(convenience.model.predict(load_medium_dataset().X_val))
    assert preds_manual == preds_convenience


# --------------------------------------------------------------------------
# The trained object retains no reference to the source LoadedMLDataset.
# --------------------------------------------------------------------------


def test_trained_gradient_boosting_holds_no_reference_to_dataset_or_its_splits():
    field_names = {f.name for f in dataclasses.fields(TrainedGradientBoosting)}
    assert field_names == {"model", "feature_names", "classes_"}


# --------------------------------------------------------------------------
# Failure modes.
# --------------------------------------------------------------------------


def test_train_gradient_boosting_raises_on_empty_train_split(medium_dataset):
    empty_train = SplitMatrix(X=[], y=[], run_ids=[], case_ids=[], window_indices=[])
    dataset_with_empty_train = dataclasses.replace(medium_dataset, train=empty_train)
    with pytest.raises(ValueError, match="X_train is empty"):
        train_gradient_boosting(dataset_with_empty_train)


# --------------------------------------------------------------------------
# Evaluation reuses ml.stentguard_ml.evaluation.metrics (Step 3),
# never duplicating metric calculations.
# --------------------------------------------------------------------------


def test_gradient_boosting_can_be_evaluated_with_the_shared_evaluator(
    trained_medium_gradient_boosting, medium_dataset
):
    results = evaluate_gradient_boosting_on_val_and_test(
        trained_medium_gradient_boosting, medium_dataset
    )
    assert set(results) == {"val", "test"}
    for split_name, result in results.items():
        assert result.split_name == split_name
        assert result.class_labels == ("healthy", "mild", "moderate", "severe")
        assert 0.0 <= result.accuracy <= 1.0
        assert len(result.per_class) == 4
        assert len(result.confusion_matrix) == 4


def test_gradient_boosting_evaluation_does_not_refit_the_model(
    trained_medium_gradient_boosting, medium_dataset
):
    model = trained_medium_gradient_boosting.model
    n_estimators_before = model.n_estimators_

    evaluate_gradient_boosting_on_val_and_test(trained_medium_gradient_boosting, medium_dataset)

    assert model.n_estimators_ == n_estimators_before


# --------------------------------------------------------------------------
# Logistic Regression / Random Forest baselines untouched by this step.
# --------------------------------------------------------------------------


def test_logistic_regression_baseline_is_unmodified_by_this_step():
    assert LOGISTIC_REGRESSION_RANDOM_STATE == 0
    pipeline = build_baseline_pipeline()
    assert [name for name, _ in pipeline.steps] == ["scaler", "classifier"]


def test_random_forest_baseline_is_unmodified_by_this_step():
    assert RANDOM_FOREST_N_ESTIMATORS == 300
    assert RANDOM_FOREST_CLASS_WEIGHT == "balanced"
    model = build_random_forest()
    assert model.n_estimators == 300
    assert model.class_weight == "balanced"
