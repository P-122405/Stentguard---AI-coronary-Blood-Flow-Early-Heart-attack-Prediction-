"""Validation-based model selection across the three approved Phase 4
baseline candidates (Phase 4 Step 5): Logistic Regression
(``training.baseline``), Random Forest (``training.random_forest``),
and Gradient Boosting (``training.gradient_boosting``) -- the exact
three named, in that order, by
``docs/STENTGUARD_ARCHITECTURE_DRAFT.md`` Sections 17/20/21.

This module never reimplements training, metric calculation, dataset
loading, or severity-class definitions -- it only orchestrates the
three existing ``train_*`` functions and the shared
``ml.stentguard_ml.evaluation.metrics`` engine. None of the three
underlying candidate implementations is modified.

Three-stage, strictly ordered data-isolation contract, mirroring
Section 20's pipeline:

1. ``select_best_candidate`` -- trains every candidate on
   ``dataset.train`` ONLY, evaluates every candidate on
   ``dataset.val`` ONLY, and picks a winner by macro F1 (ties broken
   by accuracy, further ties broken by ``CANDIDATE_ORDER``, i.e. the
   Section 17 ordering). This function never reads ``dataset.test``.
2. ``refit_winner_on_train_and_val`` -- once a winner is fixed, refits
   that ONE candidate (same fixed configuration -- no hyperparameter
   change) on ``dataset.train`` + ``dataset.val`` combined, per
   Section 20's `select best by macro-F1 -> refit on train+val` step.
   Still never reads ``dataset.test``.
3. ``evaluate_refit_winner_on_test`` -- the only function in this
   module that reads ``dataset.test``, and only after stages 1-2 have
   already fixed both the winner and its refit parameters. Nothing
   downstream of this call may retrain or reconfigure the winner.

Callers who only want stage 1 (e.g. a report that must never touch
test) can call `select_best_candidate` alone and stop.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Union

from ml.stentguard_ml.evaluation.metrics import (
    EvaluationResult,
    evaluate_baseline_on_split,
    evaluate_gradient_boosting_on_split,
    evaluate_random_forest_on_split,
)
from ml.stentguard_ml.features.loader import LoadedMLDataset
from ml.stentguard_ml.training.baseline import (
    TrainedBaseline,
    build_baseline_pipeline,
    train_baseline,
)
from ml.stentguard_ml.training.gradient_boosting import (
    TrainedGradientBoosting,
    build_gradient_boosting,
    train_gradient_boosting,
)
from ml.stentguard_ml.training.random_forest import (
    TrainedRandomForest,
    build_random_forest,
    train_random_forest,
)

CandidateName = Literal["logistic_regression", "random_forest", "gradient_boosting"]

# Fixed evaluation order (Section 17's own ordering): also the
# deterministic tie-break order when two candidates tie on both macro
# F1 and accuracy -- the earlier-listed candidate wins, since
# `_pick_winner` scans in this order and only replaces the running
# winner on a strictly greater (macro_f1, accuracy) key.
CANDIDATE_ORDER: tuple[CandidateName, ...] = (
    "logistic_regression",
    "random_forest",
    "gradient_boosting",
)

TrainedCandidate = Union[TrainedBaseline, TrainedRandomForest, TrainedGradientBoosting]


@dataclass(frozen=True)
class CandidateValResult:
    """One candidate's validation-split evaluation."""

    name: CandidateName
    val_result: EvaluationResult


@dataclass(frozen=True)
class SelectionResult:
    """Full Step 5 selection outcome. `candidates` holds every
    candidate's val result in `CANDIDATE_ORDER`; `winner_name`/
    `winner_val_result` identify the selected candidate. Carries no
    reference to test data -- there is nothing here for a later stage
    to leak through."""

    candidates: tuple[CandidateValResult, ...]
    winner_name: CandidateName
    winner_val_result: EvaluationResult

    def candidate_by_name(self, name: CandidateName) -> CandidateValResult:
        for candidate in self.candidates:
            if candidate.name == name:
                return candidate
        raise KeyError(f"no candidate named {name!r} in this SelectionResult")


def select_best_candidate(dataset: LoadedMLDataset) -> SelectionResult:
    """Train all three candidates on `dataset.train` ONLY, evaluate
    all three on `dataset.val` ONLY, and select a winner by macro F1
    (accuracy as tie-break). `dataset.test` is never read by this
    function -- it does not appear anywhere in its body.
    """
    trained_lr = train_baseline(dataset)
    trained_rf = train_random_forest(dataset)
    trained_gb = train_gradient_boosting(dataset)

    val_lr = evaluate_baseline_on_split(trained_lr, dataset.X_val, dataset.y_val, split_name="val")
    val_rf = evaluate_random_forest_on_split(
        trained_rf, dataset.X_val, dataset.y_val, split_name="val"
    )
    val_gb = evaluate_gradient_boosting_on_split(
        trained_gb, dataset.X_val, dataset.y_val, split_name="val"
    )

    candidates = (
        CandidateValResult("logistic_regression", val_lr),
        CandidateValResult("random_forest", val_rf),
        CandidateValResult("gradient_boosting", val_gb),
    )
    assert tuple(c.name for c in candidates) == CANDIDATE_ORDER

    winner = _pick_winner(candidates)
    return SelectionResult(
        candidates=candidates, winner_name=winner.name, winner_val_result=winner.val_result
    )


def _pick_winner(candidates: tuple[CandidateValResult, ...]) -> CandidateValResult:
    """Primary key macro F1, secondary key accuracy. `max` only
    replaces the running winner on a strictly greater key, so the
    first candidate (in `candidates`' `CANDIDATE_ORDER`) to reach the
    best key wins any exact tie."""
    return max(candidates, key=lambda c: (c.val_result.macro_f1, c.val_result.accuracy))


def refit_winner_on_train_and_val(
    selection: SelectionResult, dataset: LoadedMLDataset
) -> TrainedCandidate:
    """Refit ONLY `selection.winner_name`, with its same fixed
    configuration (no hyperparameter change), on `dataset.train` +
    `dataset.val` combined -- Section 20's `refit on train+val` step.
    The other two candidates are not retrained. `dataset.test` is
    never read by this function.
    """
    X_combined = list(dataset.X_train) + list(dataset.X_val)
    y_combined = list(dataset.y_train) + list(dataset.y_val)

    if selection.winner_name == "logistic_regression":
        pipeline = build_baseline_pipeline()
        pipeline.fit(X_combined, y_combined)
        return TrainedBaseline(
            pipeline=pipeline,
            feature_names=dataset.feature_names,
            classes_=tuple(pipeline.classes_),
        )
    if selection.winner_name == "random_forest":
        model = build_random_forest()
        model.fit(X_combined, y_combined)
        return TrainedRandomForest(
            model=model, feature_names=dataset.feature_names, classes_=tuple(model.classes_)
        )
    if selection.winner_name == "gradient_boosting":
        model = build_gradient_boosting()
        model.fit(X_combined, y_combined)
        return TrainedGradientBoosting(
            model=model, feature_names=dataset.feature_names, classes_=tuple(model.classes_)
        )
    raise ValueError(f"unknown winner_name: {selection.winner_name!r}")


def evaluate_refit_winner_on_test(
    selection: SelectionResult, refit_trained: TrainedCandidate, dataset: LoadedMLDataset
) -> EvaluationResult:
    """The only function in this module that reads `dataset.test`.
    Scores the already-refit `refit_trained` winner (produced by
    `refit_winner_on_train_and_val`) against `dataset.test` -- read
    only, no further fitting happens here or after this call.
    """
    if selection.winner_name == "logistic_regression":
        return evaluate_baseline_on_split(
            refit_trained, dataset.X_test, dataset.y_test, split_name="test"
        )
    if selection.winner_name == "random_forest":
        return evaluate_random_forest_on_split(
            refit_trained, dataset.X_test, dataset.y_test, split_name="test"
        )
    if selection.winner_name == "gradient_boosting":
        return evaluate_gradient_boosting_on_split(
            refit_trained, dataset.X_test, dataset.y_test, split_name="test"
        )
    raise ValueError(f"unknown winner_name: {selection.winner_name!r}")
