"""Gradient Boosting baseline (Phase 4 Step 5) -- the third baseline
candidate named by ``docs/STENTGUARD_ARCHITECTURE_DRAFT.md`` Sections
17/20/21 (logistic regression, random forest, gradient boosting),
evaluated alongside the other two fixed candidates
(``ml.stentguard_ml.training.baseline``,
``ml.stentguard_ml.training.random_forest``), neither of which this
module modifies, retrains, or replaces.

The configuration below is ``sklearn.ensemble.GradientBoostingClassifier``'s
own defaults (``n_estimators=100``, ``learning_rate=0.1``,
``max_depth=3``) plus a fixed ``random_state`` -- chosen before any
evaluation and not adjusted based on validation or test performance;
this is deliberately not a hyperparameter search. Unlike
``RandomForestClassifier``, ``GradientBoostingClassifier`` exposes
neither ``class_weight`` nor ``n_jobs``, so neither is set here.

Like the Random Forest baseline, gradient-boosted trees are
scale-invariant, so this trains directly on the 17 approved model
features with no ``StandardScaler``/``Pipeline`` step.

Never reimplements dataset loading/joining/leakage-filtering or
severity-class definitions -- both are reused from
``ml.stentguard_ml.features.loader`` and
``simulation.stentguard_sim.scenarios`` respectively, exactly as
``training/baseline.py`` and ``training/random_forest.py`` do.
"""
from __future__ import annotations

from dataclasses import dataclass

from sklearn.ensemble import GradientBoostingClassifier

from ml.stentguard_ml.features.loader import LoadedMLDataset, load_medium_dataset
from simulation.stentguard_sim.scenarios import SEVERITY_CLASSES

# Fixed Step 5 baseline configuration -- sklearn's own defaults for
# n_estimators/learning_rate/max_depth, plus a fixed random_state.
# Chosen before evaluation and not tuned against validation or test
# performance.
N_ESTIMATORS = 100
LEARNING_RATE = 0.1
MAX_DEPTH = 3
RANDOM_STATE = 0


def build_gradient_boosting(
    n_estimators: int = N_ESTIMATORS,
    learning_rate: float = LEARNING_RATE,
    max_depth: int = MAX_DEPTH,
    random_state: int = RANDOM_STATE,
) -> GradientBoostingClassifier:
    """Construct an unfitted ``GradientBoostingClassifier`` with the
    fixed Step 5 baseline configuration."""
    return GradientBoostingClassifier(
        n_estimators=n_estimators,
        learning_rate=learning_rate,
        max_depth=max_depth,
        random_state=random_state,
    )


@dataclass(frozen=True)
class TrainedGradientBoosting:
    """A fitted Gradient Boosting model, mirroring
    ``ml.stentguard_ml.training.random_forest.TrainedRandomForest``'s
    shape and intent: no reference to the source dataset or its
    val/test splits -- nothing here for a later evaluation step to
    leak through. Named ``model`` (not ``pipeline``), same convention
    as the Random Forest baseline -- no preprocessing step to wrap."""

    model: GradientBoostingClassifier
    feature_names: tuple[str, ...]
    classes_: tuple[str, ...]


def train_gradient_boosting(
    dataset: LoadedMLDataset,
    n_estimators: int = N_ESTIMATORS,
    learning_rate: float = LEARNING_RATE,
    max_depth: int = MAX_DEPTH,
    random_state: int = RANDOM_STATE,
) -> TrainedGradientBoosting:
    """Fit a ``GradientBoostingClassifier`` on ``dataset.X_train``/
    ``dataset.y_train`` ONLY.

    ``dataset.val``/``dataset.test`` are never read here -- this
    function only ever accesses the ``train`` split of `dataset`.
    """
    if not dataset.X_train:
        raise ValueError("cannot train gradient boosting: dataset.X_train is empty")

    model = build_gradient_boosting(
        n_estimators=n_estimators,
        learning_rate=learning_rate,
        max_depth=max_depth,
        random_state=random_state,
    )
    model.fit(dataset.X_train, dataset.y_train)

    unknown = set(model.classes_) - set(SEVERITY_CLASSES)
    if unknown:
        raise ValueError(
            "fitted classifier learned unexpected class label(s) not in "
            f"SEVERITY_CLASSES: {sorted(unknown)}"
        )

    return TrainedGradientBoosting(
        model=model,
        feature_names=dataset.feature_names,
        classes_=tuple(model.classes_),
    )


def train_gradient_boosting_on_medium_dataset(
    n_estimators: int = N_ESTIMATORS,
    learning_rate: float = LEARNING_RATE,
    max_depth: int = MAX_DEPTH,
    random_state: int = RANDOM_STATE,
) -> TrainedGradientBoosting:
    """Convenience wrapper: load the persisted Medium dataset via the
    Phase 4 Step 1 loader and train Gradient Boosting on its train
    split."""
    dataset = load_medium_dataset()
    return train_gradient_boosting(
        dataset,
        n_estimators=n_estimators,
        learning_rate=learning_rate,
        max_depth=max_depth,
        random_state=random_state,
    )
