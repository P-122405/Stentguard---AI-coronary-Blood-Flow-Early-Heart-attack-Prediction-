"""Tests for ml/stentguard_ml/training/random_forest.py (Phase 4 Step
4: the Random Forest baseline, evaluated alongside -- never replacing
-- the fixed Logistic Regression reference from Step 2).

Same convention as test_baseline.py: behavioral tests against the real
persisted Medium dataset (loaded/trained once via module-scoped
fixtures), plus structural/contract tests (configuration, determinism,
train-only fitting, val/test never touched during training, no
reference retained to the source dataset).
"""
from __future__ import annotations

import dataclasses

import pytest
from sklearn.ensemble import RandomForestClassifier

from ml.stentguard_ml.evaluation.metrics import evaluate_random_forest_on_val_and_test
from ml.stentguard_ml.features.loader import (
    LoadedMLDataset,
    SplitMatrix,
    load_medium_dataset,
)
from ml.stentguard_ml.training.baseline import RANDOM_STATE as LOGISTIC_REGRESSION_RANDOM_STATE
from ml.stentguard_ml.training.baseline import build_baseline_pipeline
from ml.stentguard_ml.training.random_forest import (
    CLASS_WEIGHT,
    N_ESTIMATORS,
    N_JOBS,
    RANDOM_STATE,
    TrainedRandomForest,
    build_random_forest,
    train_random_forest,
    train_random_forest_on_medium_dataset,
)
from simulation.stentguard_sim.scenarios import SEVERITY_CLASSES


@pytest.fixture(scope="module")
def medium_dataset() -> LoadedMLDataset:
    return load_medium_dataset()


@pytest.fixture(scope="module")
def trained_medium_random_forest(medium_dataset) -> TrainedRandomForest:
    return train_random_forest(medium_dataset)


# --------------------------------------------------------------------------
# Correct classifier type / exact requested configuration.
# --------------------------------------------------------------------------


def test_build_random_forest_returns_a_random_forest_classifier():
    model = build_random_forest()
    assert isinstance(model, RandomForestClassifier)


def test_configuration_constants_match_the_requested_fixed_values():
    assert N_ESTIMATORS == 300
    assert RANDOM_STATE == 0
    assert N_JOBS == -1
    assert CLASS_WEIGHT == "balanced"


def test_build_random_forest_uses_300_estimators():
    model = build_random_forest()
    assert model.n_estimators == 300


def test_build_random_forest_uses_random_state_zero():
    model = build_random_forest()
    assert model.random_state == 0


def test_build_random_forest_uses_class_weight_balanced():
    model = build_random_forest()
    assert model.class_weight == "balanced"


def test_build_random_forest_uses_n_jobs_minus_one():
    model = build_random_forest()
    assert model.n_jobs == -1


def test_build_random_forest_is_unfitted():
    model = build_random_forest()
    assert not hasattr(model, "estimators_")


# --------------------------------------------------------------------------
# Trained on the persisted Medium dataset; uses the 17 approved features.
# --------------------------------------------------------------------------


def test_training_succeeds_on_the_medium_dataset(trained_medium_random_forest):
    assert isinstance(trained_medium_random_forest, TrainedRandomForest)
    assert hasattr(trained_medium_random_forest.model, "estimators_")
    assert len(trained_medium_random_forest.model.estimators_) == 300


def test_trained_model_uses_exactly_17_features(trained_medium_random_forest, medium_dataset):
    assert trained_medium_random_forest.model.n_features_in_ == 17
    assert trained_medium_random_forest.feature_names == medium_dataset.feature_names
    assert len(trained_medium_random_forest.feature_names) == 17


def test_trained_model_classes_are_the_four_severity_classes(trained_medium_random_forest):
    assert set(trained_medium_random_forest.classes_) <= set(SEVERITY_CLASSES)
    assert set(SEVERITY_CLASSES) == {"healthy", "mild", "moderate", "severe"}


def test_trained_configuration_matches_requested_values(trained_medium_random_forest):
    model = trained_medium_random_forest.model
    assert model.n_estimators == 300
    assert model.random_state == 0
    assert model.n_jobs == -1
    assert model.class_weight == "balanced"


# --------------------------------------------------------------------------
# No StandardScaler / no Pipeline -- trains directly on raw features.
# --------------------------------------------------------------------------


def test_trained_random_forest_has_no_pipeline_or_scaler(trained_medium_random_forest):
    assert not hasattr(trained_medium_random_forest, "pipeline")
    assert isinstance(trained_medium_random_forest.model, RandomForestClassifier)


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
    trained = train_random_forest(poisoned_dataset)
    assert isinstance(trained, TrainedRandomForest)


def test_training_never_accesses_val_split(medium_dataset):
    poisoned_val = SplitMatrix(
        X=_PoisonedSequence(medium_dataset.val.X),
        y=_PoisonedSequence(medium_dataset.val.y),
        run_ids=list(medium_dataset.val.run_ids),
        case_ids=list(medium_dataset.val.case_ids),
        window_indices=list(medium_dataset.val.window_indices),
    )
    poisoned_dataset = dataclasses.replace(medium_dataset, val=poisoned_val)
    trained = train_random_forest(poisoned_dataset)
    assert isinstance(trained, TrainedRandomForest)


# --------------------------------------------------------------------------
# Determinism.
# --------------------------------------------------------------------------


def test_repeated_training_with_same_seed_produces_identical_predictions(medium_dataset):
    first = train_random_forest(medium_dataset, random_state=7)
    second = train_random_forest(medium_dataset, random_state=7)

    preds_first = list(first.model.predict(medium_dataset.X_val))
    preds_second = list(second.model.predict(medium_dataset.X_val))
    assert preds_first == preds_second


def test_train_random_forest_on_medium_dataset_convenience_wrapper_matches_manual_path():
    manual = train_random_forest(load_medium_dataset())
    convenience = train_random_forest_on_medium_dataset()
    preds_manual = list(manual.model.predict(load_medium_dataset().X_val))
    preds_convenience = list(convenience.model.predict(load_medium_dataset().X_val))
    assert preds_manual == preds_convenience


# --------------------------------------------------------------------------
# The trained object retains no reference to the source LoadedMLDataset.
# --------------------------------------------------------------------------


def test_trained_random_forest_holds_no_reference_to_dataset_or_its_splits():
    field_names = {f.name for f in dataclasses.fields(TrainedRandomForest)}
    assert field_names == {"model", "feature_names", "classes_"}


# --------------------------------------------------------------------------
# Failure modes.
# --------------------------------------------------------------------------


def test_train_random_forest_raises_on_empty_train_split(medium_dataset):
    empty_train = SplitMatrix(X=[], y=[], run_ids=[], case_ids=[], window_indices=[])
    dataset_with_empty_train = dataclasses.replace(medium_dataset, train=empty_train)
    with pytest.raises(ValueError, match="X_train is empty"):
        train_random_forest(dataset_with_empty_train)


# --------------------------------------------------------------------------
# Evaluation reuses ml.stentguard_ml.evaluation.metrics (Step 3),
# never duplicating metric calculations.
# --------------------------------------------------------------------------


def test_random_forest_can_be_evaluated_with_the_shared_evaluator(
    trained_medium_random_forest, medium_dataset
):
    results = evaluate_random_forest_on_val_and_test(trained_medium_random_forest, medium_dataset)
    assert set(results) == {"val", "test"}
    for split_name, result in results.items():
        assert result.split_name == split_name
        assert result.class_labels == ("healthy", "mild", "moderate", "severe")
        assert 0.0 <= result.accuracy <= 1.0
        assert len(result.per_class) == 4
        assert len(result.confusion_matrix) == 4


def test_random_forest_evaluation_does_not_refit_the_model(
    trained_medium_random_forest, medium_dataset
):
    model = trained_medium_random_forest.model
    first_tree_state_before = model.estimators_[0].tree_.node_count

    evaluate_random_forest_on_val_and_test(trained_medium_random_forest, medium_dataset)

    assert model.estimators_[0].tree_.node_count == first_tree_state_before
    assert len(model.estimators_) == 300


# --------------------------------------------------------------------------
# Logistic Regression baseline untouched by this step.
# --------------------------------------------------------------------------


def test_logistic_regression_baseline_is_unmodified_by_this_step():
    # build_baseline_pipeline / its random_state constant must be
    # exactly what Step 2 defined -- Step 4 must not have altered it.
    assert LOGISTIC_REGRESSION_RANDOM_STATE == 0
    pipeline = build_baseline_pipeline()
    assert [name for name, _ in pipeline.steps] == ["scaler", "classifier"]
