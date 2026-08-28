"""Baseline evaluation metrics (Phase 4 Steps 3-5).

Scores an already-trained
``ml.stentguard_ml.training.baseline.TrainedBaseline`` (Step 3),
``ml.stentguard_ml.training.random_forest.TrainedRandomForest`` (Step
4), or ``ml.stentguard_ml.training.gradient_boosting.TrainedGradientBoosting``
(Step 5) against a split produced by
``ml.stentguard_ml.features.loader.LoadedMLDataset``. Never retrains,
refits, or otherwise mutates the fitted pipeline/model -- this module
only ever calls ``.predict()`` -- and never reloads, resplits, or
mutates the dataset. It is a read-only scoring layer over
``sklearn.metrics``, shared by every baseline so no metric calculation
(accuracy/precision/recall/F1/confusion matrix) is duplicated between
them.

Class labels are always reported in the canonical Phase 2 severity
order (``simulation.stentguard_sim.scenarios.SEVERITY_CLASSES``,
imported -- never hand-duplicated), regardless of which labels happen
to be present in a given split. This keeps a validation/test report
directly comparable even if one split's class distribution is skewed
or a class is entirely absent from it.

Evaluating the test split here is intentional and limited to honest
baseline reporting (Phase 4 Step 3's stated goal): this module has no
notion of "best" model, performs no selection, and offers no
hyperparameter-tuning entry point -- callers who want to add a
tune-on-test step would have to write that themselves, elsewhere.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support

from ml.stentguard_ml.features.loader import LoadedMLDataset
from ml.stentguard_ml.training.baseline import TrainedBaseline
from ml.stentguard_ml.training.gradient_boosting import TrainedGradientBoosting
from ml.stentguard_ml.training.random_forest import TrainedRandomForest
from simulation.stentguard_sim.scenarios import SEVERITY_CLASSES

# Canonical class order, derived from Phase 2's own labeling
# convention -- never re-declared. dict insertion order in
# SEVERITY_CLASSES is healthy, mild, moderate, severe.
CANONICAL_CLASS_LABELS: tuple[str, ...] = tuple(SEVERITY_CLASSES)


@dataclass(frozen=True)
class PerClassMetrics:
    """Precision/recall/F1/support for one canonical severity class."""

    label: str
    precision: float
    recall: float
    f1: float
    support: int


@dataclass(frozen=True)
class EvaluationResult:
    """One split's full evaluation report against an already-trained
    baseline. `confusion_matrix` is a 4x4 tuple-of-tuples, rows/columns
    both ordered per `class_labels` (row = true class, column =
    predicted class, sklearn's own convention)."""

    split_name: str
    n_samples: int
    accuracy: float
    macro_precision: float
    macro_recall: float
    macro_f1: float
    per_class: tuple[PerClassMetrics, ...]
    confusion_matrix: tuple[tuple[int, ...], ...]
    class_labels: tuple[str, ...]


def evaluate_predictions(
    y_true: Sequence[str], y_pred: Sequence[str], split_name: str
) -> EvaluationResult:
    """Score `y_pred` against `y_true` and build an `EvaluationResult`.

    Raises ValueError on: unequal lengths, empty input, or any label
    (true or predicted) outside `CANONICAL_CLASS_LABELS`. Never drops,
    remaps, or silently ignores an invalid row.
    """
    if len(y_true) != len(y_pred):
        raise ValueError(
            f"length mismatch: len(y_true)={len(y_true)} != len(y_pred)={len(y_pred)}"
        )
    if len(y_true) == 0:
        raise ValueError("cannot evaluate: y_true/y_pred are empty")

    canonical_set = set(CANONICAL_CLASS_LABELS)
    invalid = (set(y_true) | set(y_pred)) - canonical_set
    if invalid:
        raise ValueError(
            f"label(s) not in canonical severity classes {CANONICAL_CLASS_LABELS}: "
            f"{sorted(invalid)}"
        )

    accuracy = accuracy_score(y_true, y_pred)
    precision, recall, f1, support = precision_recall_fscore_support(
        y_true, y_pred, labels=list(CANONICAL_CLASS_LABELS), zero_division=0
    )
    macro_precision, macro_recall, macro_f1, _ = precision_recall_fscore_support(
        y_true,
        y_pred,
        labels=list(CANONICAL_CLASS_LABELS),
        average="macro",
        zero_division=0,
    )

    matrix = confusion_matrix(y_true, y_pred, labels=list(CANONICAL_CLASS_LABELS))
    if matrix.shape != (4, 4):
        raise ValueError(f"expected a 4x4 confusion matrix, got shape {matrix.shape}")

    per_class = tuple(
        PerClassMetrics(label=label, precision=float(p), recall=float(r), f1=float(f), support=int(s))
        for label, p, r, f, s in zip(CANONICAL_CLASS_LABELS, precision, recall, f1, support)
    )

    return EvaluationResult(
        split_name=split_name,
        n_samples=len(y_true),
        accuracy=float(accuracy),
        macro_precision=float(macro_precision),
        macro_recall=float(macro_recall),
        macro_f1=float(macro_f1),
        per_class=per_class,
        confusion_matrix=tuple(tuple(int(v) for v in row) for row in matrix),
        class_labels=CANONICAL_CLASS_LABELS,
    )


def evaluate_baseline_on_split(
    trained: TrainedBaseline, X: Sequence[Sequence[float]], y: Sequence[str], split_name: str
) -> EvaluationResult:
    """Predict with the already-fitted `trained.pipeline` (never calls
    `.fit()`) and score the predictions against `y`."""
    predictions = trained.pipeline.predict(X)
    return evaluate_predictions(list(y), list(predictions), split_name=split_name)


def evaluate_baseline_on_val_and_test(
    trained: TrainedBaseline, dataset: LoadedMLDataset
) -> dict[str, EvaluationResult]:
    """Evaluate `trained` independently on `dataset`'s val and test
    splits -- both read-only, neither used to refit or select
    anything. Returns `{"val": EvaluationResult, "test": EvaluationResult}`.
    """
    return {
        "val": evaluate_baseline_on_split(trained, dataset.X_val, dataset.y_val, split_name="val"),
        "test": evaluate_baseline_on_split(
            trained, dataset.X_test, dataset.y_test, split_name="test"
        ),
    }


def evaluate_random_forest_on_split(
    trained: TrainedRandomForest, X: Sequence[Sequence[float]], y: Sequence[str], split_name: str
) -> EvaluationResult:
    """Predict with the already-fitted `trained.model` (never calls
    `.fit()`) and score against y. Mirrors `evaluate_baseline_on_split`
    for the Random Forest baseline, which has no `.pipeline` (no
    scaler needed) -- only a `.model` -- and delegates to the same
    `evaluate_predictions` metric engine, so no metric calculation is
    duplicated between the two baselines.
    """
    predictions = trained.model.predict(X)
    return evaluate_predictions(list(y), list(predictions), split_name=split_name)


def evaluate_random_forest_on_val_and_test(
    trained: TrainedRandomForest, dataset: LoadedMLDataset
) -> dict[str, EvaluationResult]:
    """Evaluate `trained` independently on `dataset`'s val and test
    splits -- both read-only, neither used to refit or select
    anything. Returns `{"val": EvaluationResult, "test": EvaluationResult}`.
    """
    return {
        "val": evaluate_random_forest_on_split(
            trained, dataset.X_val, dataset.y_val, split_name="val"
        ),
        "test": evaluate_random_forest_on_split(
            trained, dataset.X_test, dataset.y_test, split_name="test"
        ),
    }


def evaluate_gradient_boosting_on_split(
    trained: TrainedGradientBoosting, X: Sequence[Sequence[float]], y: Sequence[str], split_name: str
) -> EvaluationResult:
    """Predict with the already-fitted `trained.model` (never calls
    `.fit()`) and score against y. Mirrors `evaluate_random_forest_on_split`
    for the Gradient Boosting baseline, which also has no `.pipeline`
    -- only a `.model` -- and delegates to the same `evaluate_predictions`
    metric engine, so no metric calculation is duplicated between any
    of the three baselines.
    """
    predictions = trained.model.predict(X)
    return evaluate_predictions(list(y), list(predictions), split_name=split_name)


def evaluate_gradient_boosting_on_val_and_test(
    trained: TrainedGradientBoosting, dataset: LoadedMLDataset
) -> dict[str, EvaluationResult]:
    """Evaluate `trained` independently on `dataset`'s val and test
    splits -- both read-only, neither used to refit or select
    anything. Returns `{"val": EvaluationResult, "test": EvaluationResult}`.
    """
    return {
        "val": evaluate_gradient_boosting_on_split(
            trained, dataset.X_val, dataset.y_val, split_name="val"
        ),
        "test": evaluate_gradient_boosting_on_split(
            trained, dataset.X_test, dataset.y_test, split_name="test"
        ),
    }
