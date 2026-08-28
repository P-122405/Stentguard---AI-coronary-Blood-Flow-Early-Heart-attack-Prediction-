"""Feature-importance analysis for the fixed Random Forest baseline
(Phase 4 Step 6).

Analyzes an already-fitted
``ml.stentguard_ml.training.random_forest.TrainedRandomForest`` --
never retrains, retunes, or otherwise mutates it. Two independent
signals are computed:

A. Native impurity-based importance (``model.feature_importances_``):
   a property of the already-fitted trees, requiring no data access
   at all.
B. Permutation importance, computed on the VALIDATION split ONLY
   (``sklearn.inspection.permutation_importance``, scored with
   ``f1_macro``) -- never on train (which the model already fit to)
   and never on test, which stays reserved for a final, untouched
   report elsewhere in Phase 4.

The approved 17-feature order is imported directly from
``ml.stentguard_ml.features.loader.MODEL_FEATURE_COLUMNS`` -- never
hand-duplicated -- and is asserted to match the trained model's own
``feature_names`` before anything is computed.

Each ``FeatureImportance`` also carries a 1-indexed ``native_rank``
(1 = most important), derived solely from native importance --
descending value, feature name ascending as a deterministic tie-break
-- so a caller never has to re-derive ranking order itself.

Interpretation note: everything this module reports describes what
THIS fitted model relied on to make predictions on THIS synthetic
dataset -- see ``docs/dataset_methodology.md``'s own repeated
non-clinical caveats. Nothing here is, or should be read as, a causal
or physiological claim about coronary stenosis.
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from sklearn.inspection import permutation_importance

from datasets.stentguard_datasets.schema import LEAKAGE_COLUMNS
from ml.stentguard_ml.features.loader import (
    BOOKKEEPING_COLUMNS,
    MODEL_FEATURE_COLUMNS,
    LoadedMLDataset,
)
from ml.stentguard_ml.training.random_forest import TrainedRandomForest

# Fixed, deterministic permutation-importance configuration -- chosen
# before running any analysis, never adjusted based on a result.
PERMUTATION_SCORING = "f1_macro"
PERMUTATION_N_REPEATS = 10
PERMUTATION_RANDOM_STATE = 0
PERMUTATION_N_JOBS = -1


@dataclass(frozen=True)
class FeatureImportance:
    """One feature's importance signals. `native_rank` is 1-indexed
    (1 = most important), ordered by descending `native_importance`
    with feature name (ascending) as a deterministic tie-break --
    computed once in `analyze_random_forest_importance`, not left for
    a caller to re-derive."""

    feature_name: str
    native_importance: float
    native_rank: int
    permutation_importance_mean: float
    permutation_importance_std: float


@dataclass(frozen=True)
class ImportanceReport:
    """Full Step 6 result: one `FeatureImportance` per approved model
    feature, `features` held in canonical order (matching
    `ml.stentguard_ml.features.loader.MODEL_FEATURE_COLUMNS`). Use the
    `ranked_by_*` methods for an importance-sorted view."""

    feature_names: tuple[str, ...]
    features: tuple[FeatureImportance, ...]

    def ranked_by_native_importance(self) -> tuple[FeatureImportance, ...]:
        # Sorts by the already-assigned native_rank (single source of
        # truth for the descending-importance/name-tie-break order --
        # see analyze_random_forest_importance) rather than re-deriving
        # the same ordering with a second, potentially divergent key.
        return tuple(sorted(self.features, key=lambda f: f.native_rank))

    def ranked_by_permutation_importance(self) -> tuple[FeatureImportance, ...]:
        return tuple(
            sorted(self.features, key=lambda f: f.permutation_importance_mean, reverse=True)
        )


def cumulative_native_importance(report: ImportanceReport, top_n: int) -> float:
    """Sum of native importance for the top `top_n` features (by
    native importance)."""
    ranked = report.ranked_by_native_importance()
    return float(sum(f.native_importance for f in ranked[:top_n]))


def cumulative_permutation_importance(report: ImportanceReport, top_n: int) -> float:
    """Sum of permutation importance mean for the top `top_n` features
    (by permutation importance)."""
    ranked = report.ranked_by_permutation_importance()
    return float(sum(f.permutation_importance_mean for f in ranked[:top_n]))


def analyze_random_forest_importance(
    trained: TrainedRandomForest, dataset: LoadedMLDataset
) -> ImportanceReport:
    """Compute native + validation-permutation importance for
    `trained.model` against `dataset`.

    Only ever reads `dataset.X_val`/`dataset.y_val` -- `dataset.train`
    and `dataset.test` are never accessed by this function, and
    `trained.model` is never refit (`permutation_importance` only
    calls `.score()`/`.predict()` internally).
    """
    feature_names = trained.feature_names
    _validate_feature_names(feature_names)

    native = trained.model.feature_importances_
    _validate_native_importances(native, feature_names)

    perm_result = permutation_importance(
        trained.model,
        dataset.X_val,
        dataset.y_val,
        scoring=PERMUTATION_SCORING,
        n_repeats=PERMUTATION_N_REPEATS,
        random_state=PERMUTATION_RANDOM_STATE,
        n_jobs=PERMUTATION_N_JOBS,
    )
    _validate_permutation_importances(perm_result, feature_names)

    native_rank_by_index = _rank_by_native_importance(native, feature_names)

    features = tuple(
        FeatureImportance(
            feature_name=name,
            native_importance=float(native[index]),
            native_rank=native_rank_by_index[index],
            permutation_importance_mean=float(perm_result.importances_mean[index]),
            permutation_importance_std=float(perm_result.importances_std[index]),
        )
        for index, name in enumerate(feature_names)
    )
    _validate_ranks(features)

    return ImportanceReport(feature_names=feature_names, features=features)


def _rank_by_native_importance(
    native: Sequence[float], feature_names: Sequence[str]
) -> dict[int, int]:
    """1-indexed native-importance rank per feature index: descending
    importance, ties broken by feature name ascending -- deterministic
    regardless of `feature_names`' own (already-canonical) order."""
    order = sorted(range(len(feature_names)), key=lambda i: (-float(native[i]), feature_names[i]))
    return {index: rank for rank, index in enumerate(order, start=1)}


def _validate_feature_names(feature_names: Sequence[str]) -> None:
    # Leakage/bookkeeping checks run before the generic canonical-order
    # check so a leaked or bookkeeping column is diagnosed specifically
    # -- otherwise it would just look like a generic order mismatch,
    # same "most specific check first" convention as
    # ml.stentguard_ml.features.loader.build_ml_dataset().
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


def _validate_native_importances(native: Sequence[float], feature_names: Sequence[str]) -> None:
    if len(native) != len(feature_names):
        raise ValueError(
            f"native importance vector length {len(native)} != {len(feature_names)} features"
        )
    for value in native:
        if not math.isfinite(value):
            raise ValueError(f"non-finite native importance value: {value!r}")
        if value < 0:
            raise ValueError(f"negative native importance value: {value!r}")
    total = float(sum(native))
    if not math.isclose(total, 1.0, abs_tol=1e-6):
        raise ValueError(f"native importances should sum to ~1.0, got {total!r}")


def _validate_ranks(features: Sequence[FeatureImportance]) -> None:
    ranks = sorted(f.native_rank for f in features)
    expected = list(range(1, len(features) + 1))
    if ranks != expected:
        raise ValueError(
            f"native_rank values must be exactly a permutation of 1..{len(features)}, "
            f"got {ranks}"
        )


def _validate_permutation_importances(perm_result, feature_names: Sequence[str]) -> None:
    if len(perm_result.importances_mean) != len(feature_names):
        raise ValueError(
            "permutation importance mean length "
            f"{len(perm_result.importances_mean)} != {len(feature_names)} features"
        )
    for value in perm_result.importances_mean:
        if not math.isfinite(value):
            raise ValueError(f"non-finite permutation importance mean: {value!r}")
    for value in perm_result.importances_std:
        if not math.isfinite(value):
            raise ValueError(f"non-finite permutation importance std: {value!r}")
