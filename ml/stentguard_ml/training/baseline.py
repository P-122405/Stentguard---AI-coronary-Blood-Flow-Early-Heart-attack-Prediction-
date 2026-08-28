"""Baseline severity-classification model (Phase 4 Step 2).

``StandardScaler -> LogisticRegression``, fit on the Medium dataset's
TRAIN split only (loaded via ``ml.stentguard_ml.features.loader``) --
val and test are never passed to ``.fit()`` anywhere in this module.
Logistic regression is the first of the three baselines named in
``docs/STENTGUARD_ARCHITECTURE_DRAFT.md`` Section 20 (logistic
regression, random forest, gradient boosting); it is used here per
that ordering and its own interpretability, with no repository/design
reason found to prefer a different simple classifier instead.

This module never reimplements dataset loading, joining, leakage
filtering, or splitting -- that is entirely
``ml.stentguard_ml.features.loader``'s job, reused here as-is. It also
never touches ``simulation/`` or ``datasets/stentguard_datasets/``
directly.
"""
from __future__ import annotations

from dataclasses import dataclass

from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ml.stentguard_ml.features.loader import LoadedMLDataset, load_medium_dataset
from simulation.stentguard_sim.scenarios import SEVERITY_CLASSES

# Fixed across every baseline pipeline built by this module, so
# training is reproducible run-to-run (see build_baseline_pipeline()).
RANDOM_STATE = 0
DEFAULT_MAX_ITER = 1000


def build_baseline_pipeline(
    random_state: int = RANDOM_STATE, max_iter: int = DEFAULT_MAX_ITER
) -> Pipeline:
    """Construct an unfitted ``StandardScaler -> LogisticRegression``
    pipeline. Deterministic: ``random_state`` is fixed and passed
    through to ``LogisticRegression`` (``StandardScaler`` has no
    randomness of its own). ``max_iter`` is raised above sklearn's
    default purely for solver-convergence headroom -- it is not a
    hyperparameter tuned against any held-out split.
    """
    return Pipeline(
        steps=[
            ("scaler", StandardScaler()),
            ("classifier", LogisticRegression(random_state=random_state, max_iter=max_iter)),
        ]
    )


@dataclass(frozen=True)
class TrainedBaseline:
    """A fitted baseline pipeline, kept together with the feature
    names/class labels it was fit against so a caller never has to
    guess. Deliberately holds no reference to the dataset it was
    trained on (and none to its val/test splits) -- there is nothing
    here for a later evaluation step to accidentally leak through."""

    pipeline: Pipeline
    feature_names: tuple[str, ...]
    classes_: tuple[str, ...]


def train_baseline(dataset: LoadedMLDataset, random_state: int = RANDOM_STATE) -> TrainedBaseline:
    """Fit ``StandardScaler -> LogisticRegression`` on
    ``dataset.X_train``/``dataset.y_train`` ONLY.

    ``dataset.val``/``dataset.test`` are never read here -- this
    function only ever accesses the ``train`` split of `dataset`, so
    preprocessing (the scaler) and the classifier are both fit purely
    on train data, exactly once, with no later refit.
    """
    if not dataset.X_train:
        raise ValueError("cannot train baseline: dataset.X_train is empty")

    pipeline = build_baseline_pipeline(random_state=random_state)
    pipeline.fit(dataset.X_train, dataset.y_train)

    unknown = set(pipeline.classes_) - set(SEVERITY_CLASSES)
    if unknown:
        raise ValueError(
            "fitted classifier learned unexpected class label(s) not in "
            f"SEVERITY_CLASSES: {sorted(unknown)}"
        )

    return TrainedBaseline(
        pipeline=pipeline,
        feature_names=dataset.feature_names,
        classes_=tuple(pipeline.classes_),
    )


def train_baseline_on_medium_dataset(random_state: int = RANDOM_STATE) -> TrainedBaseline:
    """Convenience wrapper: load the persisted Medium dataset via the
    Phase 4 Step 1 loader and train the baseline on its train split."""
    dataset = load_medium_dataset()
    return train_baseline(dataset, random_state=random_state)
