"""Probability-calibration analysis for the fixed Random Forest baseline
(Phase 4 Step 9).

Fills the one gap ``evaluation/__init__.py`` itself flags as still
open after Step 6 ("Calibration is not yet implemented"): Section 21's
"ML evaluation strategy" table lists a calibration curve as a
supporting metric, and calibrated ``predict_proba`` as the source of
the confidence value the (later, Phase 6+) API/UI will surface
alongside a predicted class -- "never presented as a diagnostic
probability".

Analyzes an already-fitted
``ml.stentguard_ml.training.random_forest.TrainedRandomForest`` --
never retrains, retunes, or otherwise mutates it. For each of the four
canonical severity classes (one-vs-rest), this module computes:

A. A reliability/calibration curve (``sklearn.calibration.
   calibration_curve``): mean predicted probability vs. observed
   frequency, per probability bin.
B. A Brier score (``sklearn.metrics.brier_score_loss``): a single
   proper-scoring-rule summary of calibration + sharpness together.

Both are computed from ``trained.model.predict_proba`` on the
VALIDATION split ONLY -- exactly Step 6's own methodology (see
``evaluation.importance``): never train, which the model already fit
to, and never test, which stays reserved for Step 5's already-frozen,
one-time final evaluation (``ml.stentguard_ml.training.
model_selection`` / ``ml.stentguard_ml.persistence``). This module has
no notion of "best" model and performs no selection or tuning -- it is
a read-only diagnostic layer over an already-fitted estimator.

The approved 17-feature order and the canonical four-class label set
are imported directly from ``ml.stentguard_ml.features.loader`` and
``simulation.stentguard_sim.scenarios`` respectively -- never
hand-duplicated -- mirroring ``evaluation.importance``'s own
conventions exactly.
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from sklearn.calibration import calibration_curve
from sklearn.metrics import brier_score_loss

from datasets.stentguard_datasets.schema import LEAKAGE_COLUMNS
from ml.stentguard_ml.features.loader import (
    BOOKKEEPING_COLUMNS,
    MODEL_FEATURE_COLUMNS,
    LoadedMLDataset,
)
from ml.stentguard_ml.training.random_forest import TrainedRandomForest
from simulation.stentguard_sim.scenarios import SEVERITY_CLASSES

# Canonical class order, derived from Phase 2's own labeling
# convention -- never re-declared, same as evaluation.metrics.
CANONICAL_CLASS_LABELS: tuple[str, ...] = tuple(SEVERITY_CLASSES)

# Fixed, deterministic calibration-curve configuration -- chosen
# before running any analysis, never adjusted based on a result. Both
# are sklearn's own defaults' order of magnitude, not tuned against
# how the resulting curve looks.
CALIBRATION_N_BINS = 10
CALIBRATION_STRATEGY = "uniform"


@dataclass(frozen=True)
class ClassCalibration:
    """One canonical class's one-vs-rest reliability curve + Brier
    score. `prob_true`/`prob_pred` are parallel tuples, one entry per
    POPULATED probability bin (sklearn's `calibration_curve` drops
    empty bins) -- `n_bins_populated` records how many of `n_bins`
    that ended up being, so a caller never has to infer it from
    tuple length alone."""

    label: str
    prob_true: tuple[float, ...]
    prob_pred: tuple[float, ...]
    n_bins_populated: int
    brier_score: float
    support: int


@dataclass(frozen=True)
class CalibrationReport:
    """Full Step 9 result: one `ClassCalibration` per canonical
    severity class, in `class_labels` order, plus the macro-averaged
    Brier score across all four."""

    class_labels: tuple[str, ...]
    per_class: tuple[ClassCalibration, ...]
    mean_brier_score: float
    n_bins: int
    strategy: str


def analyze_random_forest_calibration(
    trained: TrainedRandomForest,
    dataset: LoadedMLDataset,
    n_bins: int = CALIBRATION_N_BINS,
    strategy: str = CALIBRATION_STRATEGY,
) -> CalibrationReport:
    """Compute one-vs-rest validation-split calibration curves + Brier
    scores for `trained.model` against `dataset`.

    Only ever reads `dataset.X_val`/`dataset.y_val` -- `dataset.train`
    and `dataset.test` are never accessed by this function, and
    `trained.model` is never refit (`predict_proba` is read-only).
    """
    _validate_feature_names(trained.feature_names)
    _validate_classes(trained.classes_)
    if n_bins < 1:
        raise ValueError(f"n_bins must be >= 1, got {n_bins}")

    proba = trained.model.predict_proba(dataset.X_val)
    _validate_probabilities(proba, trained.classes_)

    class_to_column = {label: index for index, label in enumerate(trained.classes_)}
    y_val = list(dataset.y_val)

    per_class: list[ClassCalibration] = []
    brier_scores: list[float] = []
    for label in CANONICAL_CLASS_LABELS:
        column = class_to_column[label]
        y_true_binary = [1 if actual == label else 0 for actual in y_val]
        y_prob = [float(row[column]) for row in proba]

        prob_true, prob_pred = calibration_curve(
            y_true_binary, y_prob, n_bins=n_bins, strategy=strategy
        )
        brier = float(brier_score_loss(y_true_binary, y_prob, pos_label=1))
        brier_scores.append(brier)

        per_class.append(
            ClassCalibration(
                label=label,
                prob_true=tuple(float(v) for v in prob_true),
                prob_pred=tuple(float(v) for v in prob_pred),
                n_bins_populated=len(prob_true),
                brier_score=brier,
                support=sum(y_true_binary),
            )
        )

    mean_brier_score = float(sum(brier_scores) / len(brier_scores))

    return CalibrationReport(
        class_labels=CANONICAL_CLASS_LABELS,
        per_class=tuple(per_class),
        mean_brier_score=mean_brier_score,
        n_bins=n_bins,
        strategy=strategy,
    )


def _validate_feature_names(feature_names: Sequence[str]) -> None:
    # Leakage/bookkeeping checks run before the generic canonical-order
    # check so a leaked or bookkeeping column is diagnosed specifically
    # -- same "most specific check first" convention as
    # ml.stentguard_ml.evaluation.importance._validate_feature_names().
    if len(feature_names) != 17:
        raise ValueError(f"expected exactly 17 model features, got {len(feature_names)}")
    leaked = set(feature_names) & set(LEAKAGE_COLUMNS)
    if leaked:
        raise ValueError(f"leakage column(s) present in feature_names: {sorted(leaked)}")
    bookkeeping = set(feature_names) & set(BOOKKEEPING_COLUMNS)
    if bookkeeping:
        raise ValueError(f"bookkeeping column(s) present in feature_names: {sorted(bookkeeping)}")
    if tuple(feature_names) != MODEL_FEATURE_COLUMNS:
        raise ValueError(
            "trained model's feature_names does not match the canonical "
            f"MODEL_FEATURE_COLUMNS order: {tuple(feature_names)!r} != {MODEL_FEATURE_COLUMNS!r}"
        )


def _validate_classes(classes: Sequence[str]) -> None:
    missing = set(CANONICAL_CLASS_LABELS) - set(classes)
    if missing:
        raise ValueError(
            "cannot compute per-class calibration: trained model is missing canonical "
            f"severity class(es) {sorted(missing)} -- present classes: {sorted(classes)}"
        )
    unknown = set(classes) - set(CANONICAL_CLASS_LABELS)
    if unknown:
        raise ValueError(
            f"trained model has unexpected class label(s) not in {CANONICAL_CLASS_LABELS}: "
            f"{sorted(unknown)}"
        )


def _validate_probabilities(proba, classes: Sequence[str]) -> None:
    if len(proba) == 0:
        raise ValueError("cannot compute calibration: predict_proba returned no rows")
    n_classes = len(classes)
    for row in proba:
        if len(row) != n_classes:
            raise ValueError(f"predict_proba row length {len(row)} != {n_classes} classes")
        for value in row:
            if not math.isfinite(value):
                raise ValueError(f"non-finite predicted probability: {value!r}")
            if value < 0.0 or value > 1.0:
                raise ValueError(f"predicted probability out of [0, 1] range: {value!r}")
        total = float(sum(row))
        if not math.isclose(total, 1.0, abs_tol=1e-6):
            raise ValueError(f"predicted probabilities for one row should sum to ~1.0, got {total!r}")
