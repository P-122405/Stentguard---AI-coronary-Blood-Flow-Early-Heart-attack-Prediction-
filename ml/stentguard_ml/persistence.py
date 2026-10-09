"""Model persistence and reproducible artifact loading (Phase 4 Step
7).

Persists the frozen Step 5 winner -- the Random Forest, selected by
validation macro F1 and then refit on train+val, exactly as
``ml.stentguard_ml.training.model_selection`` already produces it --
to ``models/<model_version>/model.joblib``, alongside a small,
human-readable JSON sidecar manifest at
``models/<model_version>/manifest.json`` carrying enough
reproducibility/audit metadata to make the artifact safe to load later
without re-deriving anything from a fresh training run.

Path convention follows ``docs/STENTGUARD_ARCHITECTURE_DRAFT.md``
Section 32's own directory tree
(``models/<model_version>/{model.joblib, manifest.json}``) rather than
a flat filename -- the architecture doc is the more concrete,
normative source for this repository's layout, and Section 29 already
states trained models are filesystem-stored as "joblib + JSON
manifest". ``models/`` is already gitignored except ``.gitkeep``
(``.gitignore``'s own "Trained model artifacts - regenerable via the
training pipeline (Section 20)" comment) -- this module writes there
but never touches ``.gitignore`` itself.

This module never trains, retrains, retunes, or reselects a model --
``build_and_save_final_model`` only *reproduces* Step 5's own,
already-approved, deterministic selection -> refit -> one-time-test-
evaluation pipeline (same code, same data, same seeds -- not a new
decision) so its result can be recorded in the manifest, then
serializes the already-fitted estimator it returns. ``save_model``/
``load_model`` themselves only serialize/deserialize an
already-fitted estimator and its metadata -- no ``.fit()`` call
appears anywhere in this module.
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
from sklearn.ensemble import RandomForestClassifier

from ml.stentguard_ml.features.loader import (
    DEFAULT_FEATURES_PARQUET,
    DEFAULT_METADATA_JSON,
    MODEL_FEATURE_COLUMNS,
    LoadedMLDataset,
    read_metadata_records,
)
from ml.stentguard_ml.training.model_selection import (
    evaluate_refit_winner_on_test,
    refit_winner_on_train_and_val,
    select_best_candidate,
)
from ml.stentguard_ml.training.random_forest import TrainedRandomForest
from simulation.stentguard_sim.scenarios import SEVERITY_CLASSES

_REPO_ROOT = Path(__file__).resolve().parents[2]
MODELS_DIR = _REPO_ROOT / "models"

MODEL_TYPE = "random_forest"
TARGET_NAME = "severity_class"
DEFAULT_MODEL_VERSION = "random_forest_v1"

# Hyperparameters checked for agreement between a loaded model and its
# manifest -- the ones Step 4/5 explicitly fixed, not every sklearn
# default in get_params().
_CHECKED_HYPERPARAMETERS: tuple[str, ...] = ("n_estimators", "random_state", "n_jobs", "class_weight")


def model_artifact_paths(model_version: str) -> tuple[Path, Path]:
    """(model.joblib path, manifest.json path) for `model_version`,
    under `models/<model_version>/` -- Section 32's own convention."""
    model_dir = MODELS_DIR / model_version
    return model_dir / "model.joblib", model_dir / "manifest.json"


@dataclass(frozen=True)
class ModelManifest:
    """Human-readable reproducibility/audit sidecar for one persisted
    model artifact. Every field here is either read directly off the
    fitted estimator, the installed package versions, or the already-
    computed Step 5 selection/test result -- nothing is hand-typed
    that has a canonical source elsewhere in the repo."""

    model_type: str
    model_version: str
    created_at: str
    sklearn_version: str
    numpy_version: str
    joblib_version: str
    feature_names: tuple[str, ...]
    n_features: int
    target_name: str
    class_labels: tuple[str, ...]
    hyperparameters: dict[str, Any]
    random_seed: int
    selection: dict[str, Any]
    final_test_metrics: dict[str, Any]
    dataset_provenance: dict[str, Any]
    split_counts: dict[str, int]


def _validate_trained_random_forest(trained: TrainedRandomForest) -> None:
    """Refuse to persist anything that isn't exactly a fitted Random
    Forest over the canonical 17 model features -- an "obviously
    incompatible model" per Step 7's own requirement."""
    if not isinstance(trained.model, RandomForestClassifier):
        raise TypeError(
            f"cannot persist: expected a fitted RandomForestClassifier, got {type(trained.model)!r}"
        )
    if not hasattr(trained.model, "estimators_"):
        raise ValueError("cannot persist: RandomForestClassifier is not fitted (no estimators_)")
    if tuple(trained.feature_names) != MODEL_FEATURE_COLUMNS:
        raise ValueError(
            "cannot persist: trained.feature_names does not match the canonical "
            f"MODEL_FEATURE_COLUMNS order: {tuple(trained.feature_names)!r} != {MODEL_FEATURE_COLUMNS!r}"
        )
    if trained.model.n_features_in_ != len(MODEL_FEATURE_COLUMNS):
        raise ValueError(
            f"cannot persist: model.n_features_in_={trained.model.n_features_in_} != "
            f"{len(MODEL_FEATURE_COLUMNS)} approved model features"
        )


def save_model(
    trained: TrainedRandomForest,
    model_version: str,
    *,
    random_seed: int,
    selection_report: dict[str, Any],
    final_test_metrics: dict[str, Any],
    dataset_provenance: dict[str, Any],
    split_counts: dict[str, int],
) -> tuple[Path, Path]:
    """Validate and persist `trained.model` (must already be fitted)
    to `models/<model_version>/model.joblib`, plus a `manifest.json`
    sidecar. Never calls `.fit()` -- the estimator passed in is
    serialized exactly as given. Returns (model_path, manifest_path).
    """
    _validate_trained_random_forest(trained)

    model_path, manifest_path = model_artifact_paths(model_version)
    model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(trained.model, model_path)

    manifest = ModelManifest(
        model_type=MODEL_TYPE,
        model_version=model_version,
        created_at=datetime.now(timezone.utc).isoformat(),
        sklearn_version=importlib.metadata.version("scikit-learn"),
        numpy_version=importlib.metadata.version("numpy"),
        joblib_version=importlib.metadata.version("joblib"),
        feature_names=tuple(trained.feature_names),
        n_features=len(trained.feature_names),
        target_name=TARGET_NAME,
        class_labels=tuple(SEVERITY_CLASSES),
        hyperparameters=dict(trained.model.get_params()),
        random_seed=random_seed,
        selection=selection_report,
        final_test_metrics=final_test_metrics,
        dataset_provenance=dataset_provenance,
        split_counts=split_counts,
    )
    save_model_metadata(manifest, manifest_path)
    return model_path, manifest_path


def save_model_metadata(manifest: ModelManifest, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as handle:
        json.dump(asdict(manifest), handle, indent=2)
        handle.write("\n")


def load_model_metadata(path: Path) -> ModelManifest:
    if not path.exists():
        raise FileNotFoundError(f"model manifest not found: {path}")
    with path.open() as handle:
        try:
            raw = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"model manifest at {path} is not valid JSON: {exc}") from exc

    try:
        return ModelManifest(
            model_type=raw["model_type"],
            model_version=raw["model_version"],
            created_at=raw["created_at"],
            sklearn_version=raw["sklearn_version"],
            numpy_version=raw["numpy_version"],
            joblib_version=raw["joblib_version"],
            feature_names=tuple(raw["feature_names"]),
            n_features=raw["n_features"],
            target_name=raw["target_name"],
            class_labels=tuple(raw["class_labels"]),
            hyperparameters=raw["hyperparameters"],
            random_seed=raw["random_seed"],
            selection=raw["selection"],
            final_test_metrics=raw["final_test_metrics"],
            dataset_provenance=raw["dataset_provenance"],
            split_counts=raw["split_counts"],
        )
    except KeyError as exc:
        raise ValueError(f"model manifest at {path} is missing required field: {exc}") from exc


def _validate_manifest(manifest: ModelManifest, *, expected_dataset_version: str | None) -> None:
    if manifest.model_type != MODEL_TYPE:
        raise ValueError(
            f"manifest model_type {manifest.model_type!r} != expected {MODEL_TYPE!r}"
        )
    if manifest.feature_names != MODEL_FEATURE_COLUMNS:
        raise ValueError(
            "manifest feature_names does not match the current canonical "
            f"MODEL_FEATURE_COLUMNS: {manifest.feature_names!r} != {MODEL_FEATURE_COLUMNS!r}"
        )
    if manifest.n_features != len(MODEL_FEATURE_COLUMNS):
        raise ValueError(
            f"manifest n_features={manifest.n_features} != {len(MODEL_FEATURE_COLUMNS)}"
        )
    if expected_dataset_version is not None:
        actual = manifest.dataset_provenance.get("dataset_version")
        if actual != expected_dataset_version:
            raise ValueError(
                f"manifest dataset_version {actual!r} != expected {expected_dataset_version!r}"
            )


def _validate_loaded_model_matches_manifest(model: Any, manifest: ModelManifest) -> None:
    if not isinstance(model, RandomForestClassifier):
        raise TypeError(f"loaded artifact is not a RandomForestClassifier: {type(model)!r}")
    if not hasattr(model, "estimators_"):
        raise ValueError("loaded artifact is not a fitted model (no estimators_)")
    if model.n_features_in_ != manifest.n_features:
        raise ValueError(
            f"loaded model.n_features_in_={model.n_features_in_} != "
            f"manifest.n_features={manifest.n_features}"
        )
    for key in _CHECKED_HYPERPARAMETERS:
        manifest_value = manifest.hyperparameters.get(key)
        model_value = getattr(model, key)
        if model_value != manifest_value:
            raise ValueError(
                f"loaded model.{key}={model_value!r} does not match "
                f"manifest hyperparameters[{key!r}]={manifest_value!r}"
            )


def load_model(
    model_version: str, *, expected_dataset_version: str | None = None
) -> tuple[RandomForestClassifier, ModelManifest]:
    """Load the persisted `RandomForestClassifier` + its manifest for
    `model_version`. Never refits, never accesses or regenerates any
    dataset. Raises `FileNotFoundError` if either artifact is missing,
    `ValueError` on a feature-schema or model_type mismatch against
    the CURRENT `MODEL_FEATURE_COLUMNS`, and additionally on a
    dataset_version mismatch if `expected_dataset_version` is given
    (opt-in: the repository has no single mandated "current" dataset
    version to pin against by default, per Section 30's versioned-
    experiments model, so this check only fires when a caller
    explicitly wants it enforced).
    """
    model_path, manifest_path = model_artifact_paths(model_version)
    manifest = load_model_metadata(manifest_path)
    _validate_manifest(manifest, expected_dataset_version=expected_dataset_version)

    if not model_path.exists():
        raise FileNotFoundError(f"model artifact not found: {model_path}")
    model = joblib.load(model_path)
    _validate_loaded_model_matches_manifest(model, manifest)
    return model, manifest


def _sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _dataset_provenance() -> dict[str, Any]:
    """Provenance sufficient to identify the exact persisted Medium
    dataset used for training/selection -- version/seed/engine fields
    plus content hashes, not a duplicate of the full metadata.json."""
    metadata_records = read_metadata_records(DEFAULT_METADATA_JSON)
    dataset_versions = {r["dataset_version"] for r in metadata_records}
    generator_versions = {r["generator_version"] for r in metadata_records}
    sim_engine_versions = {r["sim_engine_version"] for r in metadata_records}
    seeds = {r["seed"] for r in metadata_records}
    if not (
        len(dataset_versions) == len(generator_versions) == len(sim_engine_versions) == len(seeds) == 1
    ):
        raise ValueError(
            "persisted Medium dataset metadata is not internally consistent "
            "(mixed dataset_version/generator_version/sim_engine_version/seed)"
        )

    return {
        "dataset_version": dataset_versions.pop(),
        "generator_version": generator_versions.pop(),
        "sim_engine_version": sim_engine_versions.pop(),
        "seed": seeds.pop(),
        "features_parquet_path": DEFAULT_FEATURES_PARQUET.relative_to(_REPO_ROOT).as_posix(),
        "metadata_json_path": DEFAULT_METADATA_JSON.relative_to(_REPO_ROOT).as_posix(),
        "features_parquet_sha256": _sha256_of(DEFAULT_FEATURES_PARQUET),
        "metadata_json_sha256": _sha256_of(DEFAULT_METADATA_JSON),
    }


def build_and_save_final_model(
    dataset: LoadedMLDataset, model_version: str = DEFAULT_MODEL_VERSION
) -> tuple[Path, Path]:
    """Reproduce Step 5's own, already-approved pipeline -- select on
    val only, refit the winner on train+val, evaluate once on test --
    then persist the resulting artifact. This is a deterministic
    *reproduction* of an already-frozen decision (same code, same
    data, same seeds as Step 5), never a new selection: `dataset.test`
    is touched only after `select_best_candidate` has already fixed
    the winner using val alone, exactly mirroring Step 5's own
    three-stage contract.

    Raises ValueError (refusing to persist) if this reproduction ever
    disagrees with Step 5's already-approved winner (random_forest) --
    that would mean the underlying code changed, which this step must
    not silently paper over.
    """
    selection = select_best_candidate(dataset)
    if selection.winner_name != "random_forest":
        raise ValueError(
            "Step 7 persists the Random Forest winner established in Step 5; "
            f"reproducing selection now yields a different winner ({selection.winner_name!r}) "
            "-- refusing to persist a different model than the one already approved."
        )

    refit = refit_winner_on_train_and_val(selection, dataset)
    test_result = evaluate_refit_winner_on_test(selection, refit, dataset)

    selection_report = {
        "selection_metric": "macro_f1",
        "tie_break_metric": "accuracy",
        "selected_candidate": selection.winner_name,
        "candidates_val_metrics": {
            candidate.name: {
                "accuracy": candidate.val_result.accuracy,
                "macro_precision": candidate.val_result.macro_precision,
                "macro_recall": candidate.val_result.macro_recall,
                "macro_f1": candidate.val_result.macro_f1,
            }
            for candidate in selection.candidates
        },
    }
    final_test_metrics = {
        "accuracy": test_result.accuracy,
        "macro_precision": test_result.macro_precision,
        "macro_recall": test_result.macro_recall,
        "macro_f1": test_result.macro_f1,
        "confusion_matrix": test_result.confusion_matrix,
        "class_labels": test_result.class_labels,
        "n_samples": test_result.n_samples,
    }
    split_counts = {
        "n_train": len(dataset.y_train),
        "n_val": len(dataset.y_val),
        "n_test": len(dataset.y_test),
    }

    return save_model(
        refit,
        model_version,
        random_seed=refit.model.random_state,
        selection_report=selection_report,
        final_test_metrics=final_test_metrics,
        dataset_provenance=_dataset_provenance(),
        split_counts=split_counts,
    )
