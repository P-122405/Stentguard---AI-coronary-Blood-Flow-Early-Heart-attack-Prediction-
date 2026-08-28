"""Tests for ml/stentguard_ml/training/model_selection.py (Phase 4
Step 5: validation-based selection across the three approved
candidates -- Logistic Regression, Random Forest, Gradient Boosting).

Structured like test_random_forest.py / test_gradient_boosting.py:
behavioral tests against the real persisted Medium dataset (loaded
once via a module-scoped fixture; selection re-run per test since it
retrains all three candidates and is the thing under test), plus
poisoned-split tests proving `select_best_candidate` and
`refit_winner_on_train_and_val` never touch `dataset.test`, and that
`evaluate_refit_winner_on_test` is the only function that does.
"""
from __future__ import annotations

import dataclasses

import pytest

from ml.stentguard_ml.features.loader import LoadedMLDataset, SplitMatrix, load_medium_dataset
from ml.stentguard_ml.training.baseline import TrainedBaseline
from ml.stentguard_ml.training.gradient_boosting import TrainedGradientBoosting
from ml.stentguard_ml.training.model_selection import (
    CANDIDATE_ORDER,
    CandidateValResult,
    SelectionResult,
    evaluate_refit_winner_on_test,
    refit_winner_on_train_and_val,
    select_best_candidate,
)
from ml.stentguard_ml.training.random_forest import TrainedRandomForest


@pytest.fixture(scope="module")
def medium_dataset() -> LoadedMLDataset:
    return load_medium_dataset()


@pytest.fixture(scope="module")
def selection(medium_dataset) -> SelectionResult:
    return select_best_candidate(medium_dataset)


# --------------------------------------------------------------------------
# Candidate set / ordering.
# --------------------------------------------------------------------------


def test_candidate_order_is_the_three_approved_baselines_in_spec_order():
    assert CANDIDATE_ORDER == ("logistic_regression", "random_forest", "gradient_boosting")


def test_selection_evaluates_exactly_the_three_approved_candidates(selection):
    assert tuple(c.name for c in selection.candidates) == CANDIDATE_ORDER


def test_candidate_by_name_returns_the_matching_candidate(selection):
    for name in CANDIDATE_ORDER:
        candidate = selection.candidate_by_name(name)
        assert candidate.name == name


def test_candidate_by_name_raises_on_unknown_name(selection):
    with pytest.raises(KeyError):
        selection.candidate_by_name("support_vector_machine")


# --------------------------------------------------------------------------
# Each candidate's val_result is a real EvaluationResult over the val split.
# --------------------------------------------------------------------------


def test_each_candidate_val_result_is_scored_on_the_val_split(selection, medium_dataset):
    for candidate in selection.candidates:
        result = candidate.val_result
        assert result.split_name == "val"
        assert result.n_samples == len(medium_dataset.y_val)
        assert result.class_labels == ("healthy", "mild", "moderate", "severe")
        assert 0.0 <= result.accuracy <= 1.0
        assert 0.0 <= result.macro_f1 <= 1.0
        assert len(result.confusion_matrix) == 4


# --------------------------------------------------------------------------
# Winner selection: macro F1 primary, accuracy secondary, deterministic.
# --------------------------------------------------------------------------


def test_winner_has_the_highest_macro_f1_among_candidates(selection):
    winner_f1 = selection.winner_val_result.macro_f1
    for candidate in selection.candidates:
        assert candidate.val_result.macro_f1 <= winner_f1


def test_winner_name_matches_the_candidate_holding_the_winning_val_result(selection):
    winning_candidate = selection.candidate_by_name(selection.winner_name)
    assert winning_candidate.val_result == selection.winner_val_result


def test_selection_is_deterministic_across_repeated_calls(medium_dataset):
    first = select_best_candidate(medium_dataset)
    second = select_best_candidate(medium_dataset)
    assert first.winner_name == second.winner_name
    assert first.winner_val_result.macro_f1 == pytest.approx(second.winner_val_result.macro_f1)


def test_tie_break_prefers_earlier_candidate_order():
    # Synthetic tie: two candidates share the exact (macro_f1, accuracy)
    # key. max() must keep the earlier one in CANDIDATE_ORDER.
    from ml.stentguard_ml.evaluation.metrics import EvaluationResult
    from ml.stentguard_ml.training.model_selection import _pick_winner

    tied_result_a = EvaluationResult(
        split_name="val",
        n_samples=10,
        accuracy=0.5,
        macro_precision=0.5,
        macro_recall=0.5,
        macro_f1=0.5,
        per_class=(),
        confusion_matrix=((0,),),
        class_labels=("healthy", "mild", "moderate", "severe"),
    )
    tied_result_b = dataclasses.replace(tied_result_a)  # identical metrics
    lower_result_c = dataclasses.replace(tied_result_a, macro_f1=0.1, accuracy=0.1)

    candidates = (
        CandidateValResult("logistic_regression", tied_result_a),
        CandidateValResult("random_forest", tied_result_b),
        CandidateValResult("gradient_boosting", lower_result_c),
    )
    winner = _pick_winner(candidates)
    assert winner.name == "logistic_regression"


# --------------------------------------------------------------------------
# select_best_candidate never touches dataset.test.
# --------------------------------------------------------------------------


class _PoisonedSequence(list):
    def __iter__(self):
        raise AssertionError("test split must never be accessed during selection")

    def __getitem__(self, item):
        raise AssertionError("test split must never be accessed during selection")


def _poisoned_test_dataset(dataset: LoadedMLDataset) -> LoadedMLDataset:
    poisoned_test = SplitMatrix(
        X=_PoisonedSequence(dataset.test.X),
        y=_PoisonedSequence(dataset.test.y),
        run_ids=list(dataset.test.run_ids),
        case_ids=list(dataset.test.case_ids),
        window_indices=list(dataset.test.window_indices),
    )
    return dataclasses.replace(dataset, test=poisoned_test)


def test_select_best_candidate_never_accesses_test_split(medium_dataset):
    poisoned_dataset = _poisoned_test_dataset(medium_dataset)
    result = select_best_candidate(poisoned_dataset)
    assert isinstance(result, SelectionResult)


def test_refit_winner_on_train_and_val_never_accesses_test_split(selection, medium_dataset):
    poisoned_dataset = _poisoned_test_dataset(medium_dataset)
    refit = refit_winner_on_train_and_val(selection, poisoned_dataset)
    assert refit is not None


# --------------------------------------------------------------------------
# refit_winner_on_train_and_val: fits only the winner, on train+val,
# with the same fixed configuration -- no hyperparameter change.
# --------------------------------------------------------------------------


def test_refit_winner_fits_on_train_plus_val_combined_row_count(selection, medium_dataset):
    refit = refit_winner_on_train_and_val(selection, medium_dataset)
    expected_n = len(medium_dataset.y_train) + len(medium_dataset.y_val)

    if selection.winner_name == "logistic_regression":
        assert refit.pipeline.named_steps["classifier"].n_features_in_ == 17
        assert refit.pipeline.named_steps["scaler"].n_samples_seen_ == expected_n
    else:
        assert refit.model.n_features_in_ == 17


def test_refit_winner_returns_the_matching_trained_type(selection, medium_dataset):
    refit = refit_winner_on_train_and_val(selection, medium_dataset)
    expected_type = {
        "logistic_regression": TrainedBaseline,
        "random_forest": TrainedRandomForest,
        "gradient_boosting": TrainedGradientBoosting,
    }[selection.winner_name]
    assert isinstance(refit, expected_type)


def test_refit_winner_uses_the_same_fixed_configuration_as_the_original_candidate(
    selection, medium_dataset
):
    refit = refit_winner_on_train_and_val(selection, medium_dataset)
    if selection.winner_name == "logistic_regression":
        classifier = refit.pipeline.named_steps["classifier"]
        assert classifier.random_state == 0
        assert classifier.max_iter == 1000
    elif selection.winner_name == "random_forest":
        assert refit.model.n_estimators == 300
        assert refit.model.random_state == 0
        assert refit.model.class_weight == "balanced"
    else:
        assert refit.model.n_estimators == 100
        assert refit.model.learning_rate == 0.1
        assert refit.model.max_depth == 3
        assert refit.model.random_state == 0


def test_refit_winner_raises_on_unknown_winner_name(medium_dataset):
    bogus_selection = SelectionResult(
        candidates=(),
        winner_name="support_vector_machine",  # type: ignore[arg-type]
        winner_val_result=None,  # type: ignore[arg-type]
    )
    with pytest.raises(ValueError, match="unknown winner_name"):
        refit_winner_on_train_and_val(bogus_selection, medium_dataset)


# --------------------------------------------------------------------------
# evaluate_refit_winner_on_test: the only function that reads test,
# and only after selection + refit are already fixed.
# --------------------------------------------------------------------------


def test_evaluate_refit_winner_on_test_scores_against_the_real_test_split(selection, medium_dataset):
    refit = refit_winner_on_train_and_val(selection, medium_dataset)
    test_result = evaluate_refit_winner_on_test(selection, refit, medium_dataset)

    assert test_result.split_name == "test"
    assert test_result.n_samples == len(medium_dataset.y_test)
    assert test_result.class_labels == ("healthy", "mild", "moderate", "severe")
    assert 0.0 <= test_result.accuracy <= 1.0
    assert 0.0 <= test_result.macro_f1 <= 1.0


def test_evaluate_refit_winner_on_test_does_not_refit_again(selection, medium_dataset):
    refit = refit_winner_on_train_and_val(selection, medium_dataset)

    if selection.winner_name == "logistic_regression":
        n_iter_before = refit.pipeline.named_steps["classifier"].n_iter_.copy()
    elif selection.winner_name == "random_forest":
        n_estimators_before = len(refit.model.estimators_)
    else:
        n_estimators_before = refit.model.n_estimators_

    evaluate_refit_winner_on_test(selection, refit, medium_dataset)

    if selection.winner_name == "logistic_regression":
        assert (refit.pipeline.named_steps["classifier"].n_iter_ == n_iter_before).all()
    elif selection.winner_name == "random_forest":
        assert len(refit.model.estimators_) == n_estimators_before
    else:
        assert refit.model.n_estimators_ == n_estimators_before


def test_evaluate_refit_winner_on_test_raises_on_unknown_winner_name(medium_dataset):
    bogus_selection = SelectionResult(
        candidates=(), winner_name="support_vector_machine", winner_val_result=None  # type: ignore[arg-type]
    )
    with pytest.raises(ValueError, match="unknown winner_name"):
        evaluate_refit_winner_on_test(bogus_selection, object(), medium_dataset)


# --------------------------------------------------------------------------
# End-to-end: the module's own three-stage contract composes correctly,
# with test data touched only in the final stage.
# --------------------------------------------------------------------------


def test_full_selection_refit_and_test_evaluation_pipeline(medium_dataset):
    selection_result = select_best_candidate(medium_dataset)
    refit_model = refit_winner_on_train_and_val(selection_result, medium_dataset)
    test_result = evaluate_refit_winner_on_test(selection_result, refit_model, medium_dataset)

    assert selection_result.winner_name in CANDIDATE_ORDER
    assert test_result.split_name == "test"
    # Sanity: the refit-on-train+val model should still substantially
    # beat chance (4 classes) on the real held-out test split.
    assert test_result.accuracy > 0.25


# --------------------------------------------------------------------------
# No reimplementation of dataset loading, metric calculation, or the
# three candidates' own training/config logic.
# --------------------------------------------------------------------------


def test_selection_module_reuses_the_existing_train_functions_not_reimplementations():
    import ml.stentguard_ml.training.model_selection as selection_module

    assert selection_module.train_baseline.__module__ == "ml.stentguard_ml.training.baseline"
    assert (
        selection_module.train_random_forest.__module__
        == "ml.stentguard_ml.training.random_forest"
    )
    assert (
        selection_module.train_gradient_boosting.__module__
        == "ml.stentguard_ml.training.gradient_boosting"
    )
