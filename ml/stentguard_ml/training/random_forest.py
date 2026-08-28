"""Random Forest baseline (Phase 4 Step 4) -- a stronger classical ML
baseline evaluated alongside the fixed Logistic Regression reference
(``ml.stentguard_ml.training.baseline``), which this module never
modifies, retrains, or replaces.

The configuration below (300 trees, ``random_state=0``,
``n_jobs=-1``, ``class_weight="balanced"``) is fixed BEFORE any
evaluation and is not adjusted based on validation or test
performance -- no hyperparameter search happens in this module.

Unlike the Logistic Regression baseline, a Random Forest does not
require feature scaling (tree splits are scale-invariant), so this
trains directly on the 17 approved model features with no
``StandardScaler`` step -- there is deliberately no
``sklearn.pipeline.Pipeline`` here, just the raw fitted estimator.

Never reimplements dataset loading/joining/leakage-filtering or
severity-class definitions -- both are reused from
``ml.stentguard_ml.features.loader`` and
``simulation.stentguard_sim.scenarios`` respectively, exactly as
``training/baseline.py`` does.
"""
from __future__ import annotations

from dataclasses import dataclass

from sklearn.ensemble import RandomForestClassifier

from ml.stentguard_ml.features.loader import LoadedMLDataset, load_medium_dataset
from simulation.stentguard_sim.scenarios import SEVERITY_CLASSES

# Fixed Step 4 baseline configuration -- chosen before evaluation and
# not tuned against validation or test performance.
N_ESTIMATORS = 300
RANDOM_STATE = 0
N_JOBS = -1
CLASS_WEIGHT = "balanced"


def build_random_forest(
    n_estimators: int = N_ESTIMATORS,
    random_state: int = RANDOM_STATE,
    n_jobs: int = N_JOBS,
    class_weight: str = CLASS_WEIGHT,
) -> RandomForestClassifier:
    """Construct an unfitted ``RandomForestClassifier`` with the fixed
    Step 4 baseline configuration."""
    return RandomForestClassifier(
        n_estimators=n_estimators,
        random_state=random_state,
        n_jobs=n_jobs,
        class_weight=class_weight,
    )


@dataclass(frozen=True)
class TrainedRandomForest:
    """A fitted Random Forest model, mirroring
    ``ml.stentguard_ml.training.baseline.TrainedBaseline``'s shape and
    intent: no reference to the source dataset or its val/test splits
    -- nothing here for a later evaluation step to leak through. Named
    ``model`` (not ``pipeline``) because there is no preprocessing
    step to wrap; see ``ml.stentguard_ml.evaluation.metrics``'s
    ``evaluate_random_forest_on_split`` for the matching evaluator.
    """

    model: RandomForestClassifier
    feature_names: tuple[str, ...]
    classes_: tuple[str, ...]


def train_random_forest(
    dataset: LoadedMLDataset,
    n_estimators: int = N_ESTIMATORS,
    random_state: int = RANDOM_STATE,
    n_jobs: int = N_JOBS,
    class_weight: str = CLASS_WEIGHT,
) -> TrainedRandomForest:
    """Fit a ``RandomForestClassifier`` on ``dataset.X_train``/
    ``dataset.y_train`` ONLY.

    ``dataset.val``/``dataset.test`` are never read here -- this
    function only ever accesses the ``train`` split of `dataset`.
    """
    if not dataset.X_train:
        raise ValueError("cannot train random forest: dataset.X_train is empty")

    model = build_random_forest(
        n_estimators=n_estimators,
        random_state=random_state,
        n_jobs=n_jobs,
        class_weight=class_weight,
    )
    model.fit(dataset.X_train, dataset.y_train)

    unknown = set(model.classes_) - set(SEVERITY_CLASSES)
    if unknown:
        raise ValueError(
            "fitted classifier learned unexpected class label(s) not in "
            f"SEVERITY_CLASSES: {sorted(unknown)}"
        )

    return TrainedRandomForest(
        model=model,
        feature_names=dataset.feature_names,
        classes_=tuple(model.classes_),
    )


def train_random_forest_on_medium_dataset(
    n_estimators: int = N_ESTIMATORS,
    random_state: int = RANDOM_STATE,
    n_jobs: int = N_JOBS,
    class_weight: str = CLASS_WEIGHT,
) -> TrainedRandomForest:
    """Convenience wrapper: load the persisted Medium dataset via the
    Phase 4 Step 1 loader and train the Random Forest on its train
    split."""
    dataset = load_medium_dataset()
    return train_random_forest(
        dataset,
        n_estimators=n_estimators,
        random_state=random_state,
        n_jobs=n_jobs,
        class_weight=class_weight,
    )
