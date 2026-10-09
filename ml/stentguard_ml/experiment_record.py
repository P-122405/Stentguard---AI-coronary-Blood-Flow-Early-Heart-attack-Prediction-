"""ML-training experiment record (Phase 4 Step 8).

Completes Section 20's training pipeline, whose final, still-missing
step (after Step 7's persistence) is: "write experiment record ->
experiments/exp_<id>/ (Section 30)". Section 30's own directory-tree
example (``exp_2026-08-30_severity-clf-v1``) is itself an ML-training
experiment, confirming this is what that pipeline step means here.

Writes a small, git-committed reproducibility record --
``.gitignore``'s own comment states "experiments/ is intentionally
NOT ignored: small reproducibility manifests... are meant to be
committed (Section 30)" -- as a pointer-plus-summary, never a
duplicate of the (gitignored) model binary or the (gitignored)
dataset artifacts (Section 30: "Explicitly does not contain: the full
dataset... or the full model binary"). Follows the exact naming
convention already established by the Phase 3 dataset-generation
experiment record (``experiments/exp_0.1.0_medium_seed20260823/``,
written by ``scripts/generate_dataset.py``'s
``experiment_id = f"exp_{dataset.dataset_version}_{generation_slug}"``
pattern): ``exp_<dataset_version>_<descriptor>``.

This module reads the already-persisted Step 7 model manifest
(``models/<model_version>/manifest.json``) and the already-persisted
Step 7 model binary's bytes (for a content hash). It never touches
``dataset.train``/``dataset.test``, and never imports a
``train_*``/``select_best_candidate``/``refit_winner_on_train_and_val``
function -- every selection/refit/final-test number this module writes
was already computed and frozen by Step 5/7; this step only repackages
it into the experiments/ reproducibility record, it never recomputes
or reselects anything.

Adaptation note: Section 30's own field list (``scenario_config_ref,
parameter_ranges, ..., feature_version, model_version,
software_versions``) is written for a *simulation sweep* experiment
and doesn't apply verbatim to a *model training* experiment. Adapted
here, documented rather than silently invented:
``scenario_config_ref`` -> ``dataset_experiment_ref`` (points at the
Phase 3 dataset-generation experiment record this training run
consumed, by path + content hash); ``parameter_ranges`` -> omitted (no
sweep happened here -- the frozen hyperparameters are already in the
referenced model manifest); ``feature_version`` -> omitted (the
repository has no versioned feature-schema identifier anywhere; the
referenced model manifest already records the exact ``feature_names``
list, so nothing here invents a fake version string for it).

Phase 8 Step 2 addition (Section 21's feature-importance and
calibration/Brier-score requirements, previously computed by
``evaluation.importance``/``evaluation.calibration`` but never
persisted anywhere): after the existing manifest/dataset-experiment-ref
validation above has already succeeded, this module now additionally
loads the already-fitted model via
``ml.stentguard_ml.persistence.load_model`` (the same canonical
load path ``scripts/train_baseline.py`` already uses for its own
round-trip verification -- never a second, hand-rolled ``joblib.load``)
and the VALIDATION split only, via
``ml.stentguard_ml.features.loader.load_ml_dataset`` against the exact
``features_parquet_path``/``metadata_json_path`` recorded in the
model manifest's own ``dataset_provenance`` (never a hardcoded
default, never ``dataset.train``/``dataset.test``). This read-only
val-split load mirrors ``evaluation.importance``/``evaluation.
calibration``'s own methodology exactly and exists solely to feed
those two already-tested, already-frozen analysis functions -- it is
not, and must never become, a second dataset-loading mechanism for
selection or training. ``build_ml_dataset``/``load_medium_dataset``
(the training-pipeline's own convenience loaders) are still never
bound here; only the lower-level, explicitly-pathed ``load_ml_dataset``
is used.

Phase 8 Step 3 addition: ``write_experiment_plots`` renders Section
30's documented ``plots/`` subdirectory (small PNG/SVG summary plots)
via ``evaluation.plots``, reusing the exact same
``_compute_importance_and_calibration`` call Step 2 already made. It
is a separate, opt-in function -- never called from within
``write_experiment_record`` -- specifically so re-rendering plots can
never rewrite ``manifest.json``/``metrics.json`` or perturb their
``created_at``/content hashes.
"""
from __future__ import annotations

import hashlib
import json
import platform
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from datasets.stentguard_datasets.schema import LEAKAGE_COLUMNS
from ml.stentguard_ml.evaluation.calibration import CalibrationReport, analyze_random_forest_calibration
from ml.stentguard_ml.evaluation.importance import ImportanceReport, analyze_random_forest_importance
from ml.stentguard_ml.evaluation.plots import write_experiment_plots as _render_experiment_plots
from ml.stentguard_ml.features.loader import BOOKKEEPING_COLUMNS, MODEL_FEATURE_COLUMNS, load_ml_dataset
from ml.stentguard_ml.persistence import (
    DEFAULT_MODEL_VERSION,
    ModelManifest,
    load_model,
    load_model_metadata,
    model_artifact_paths,
)
from ml.stentguard_ml.training.random_forest import TrainedRandomForest

_REPO_ROOT = Path(__file__).resolve().parents[2]
EXPERIMENTS_DIR = _REPO_ROOT / "experiments"


@dataclass(frozen=True)
class ExperimentManifest:
    """Section 30's pointer-plus-summary record for one ML training
    run -- config/version pointers only, never the dataset or model
    binary contents themselves."""

    experiment_id: str
    experiment_kind: str
    created_at: str
    description: str
    dataset_experiment_ref: dict[str, Any]
    model_artifact_ref: dict[str, Any]
    dataset_version: str
    sim_engine_version: str
    generator_version: str
    random_seed: int
    model_version: str
    software_versions: dict[str, str]


def _sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _dataset_experiment_ref(model_manifest: ModelManifest) -> tuple[str, Path]:
    """Derive the Phase 3 dataset-generation experiment this training
    run consumed, from the model manifest's own dataset_provenance --
    never a hardcoded id. Mirrors `scripts/generate_dataset.py`'s own
    `exp_{dataset_version}_{generation_slug}` naming exactly, using
    the features.parquet's parent directory name as `generation_slug`
    (e.g. `medium_seed20260823`).
    """
    provenance = model_manifest.dataset_provenance
    dataset_version = provenance["dataset_version"]
    generation_slug = Path(provenance["features_parquet_path"]).parent.name
    dataset_experiment_id = f"exp_{dataset_version}_{generation_slug}"
    dataset_experiment_manifest_path = EXPERIMENTS_DIR / dataset_experiment_id / "manifest.json"
    if not dataset_experiment_manifest_path.exists():
        raise FileNotFoundError(
            "cannot write experiment record: expected the Phase 3 dataset "
            f"experiment record at {dataset_experiment_manifest_path} (derived from "
            "the model manifest's dataset_provenance) but it does not exist."
        )
    return dataset_experiment_id, dataset_experiment_manifest_path


def _validate_model_manifest_feature_schema(model_manifest: ModelManifest) -> None:
    # Leakage/bookkeeping checks run before the generic canonical-order
    # check so a leaked or bookkeeping column is diagnosed specifically
    # -- same "most specific check first" convention as
    # ml.stentguard_ml.evaluation.importance._validate_feature_names().
    leaked = set(model_manifest.feature_names) & set(LEAKAGE_COLUMNS)
    if leaked:
        raise ValueError(f"cannot write experiment record: leakage column(s) referenced: {sorted(leaked)}")
    bookkeeping = set(model_manifest.feature_names) & set(BOOKKEEPING_COLUMNS)
    if bookkeeping:
        raise ValueError(
            f"cannot write experiment record: bookkeeping column(s) referenced: {sorted(bookkeeping)}"
        )
    if model_manifest.feature_names != MODEL_FEATURE_COLUMNS:
        raise ValueError(
            "cannot write experiment record: model manifest feature_names does not "
            f"match the canonical MODEL_FEATURE_COLUMNS: {model_manifest.feature_names!r} "
            f"!= {MODEL_FEATURE_COLUMNS!r}"
        )


def _compute_importance_and_calibration(
    model_version: str, model_manifest: ModelManifest
) -> tuple[ImportanceReport, CalibrationReport]:
    """Load the already-fitted model + validation split (read-only,
    never train/test) and run Section 21's already-frozen
    feature-importance and calibration analyses over them. Never
    refits, retunes, or resplits anything -- `load_model` only
    deserializes the persisted estimator, and `load_ml_dataset` only
    reads the persisted Phase 3 parquet/json pair named in the
    manifest's own `dataset_provenance` (the same pair `persistence.
    _dataset_provenance()` hashed when the model was first persisted).
    """
    fitted_model, _ = load_model(model_version)
    provenance = model_manifest.dataset_provenance
    features_path = _REPO_ROOT / provenance["features_parquet_path"]
    metadata_path = _REPO_ROOT / provenance["metadata_json_path"]
    dataset = load_ml_dataset(features_path, metadata_path)

    trained = TrainedRandomForest(
        model=fitted_model,
        feature_names=model_manifest.feature_names,
        classes_=tuple(fitted_model.classes_),
    )
    importance_report = analyze_random_forest_importance(trained, dataset)
    calibration_report = analyze_random_forest_calibration(trained, dataset)
    return importance_report, calibration_report


def _write_json(payload: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")


def write_experiment_record(model_version: str = DEFAULT_MODEL_VERSION) -> tuple[Path, Path]:
    """Read the already-persisted Step 7 model manifest for
    `model_version` and write a Section 30 reproducibility record
    (`manifest.json` + `metrics.json`) under
    `experiments/exp_<dataset_version>_<model_version>/`.

    Never trains, refits, or reselects a candidate -- this function's
    body never imports a `train_*`/`select_best_candidate` function.
    As of Phase 8 Step 2, it does load the already-fitted model
    (`persistence.load_model`) and the validation split only
    (`features.loader.load_ml_dataset`, paths taken from the manifest's
    own `dataset_provenance`) to compute Section 21's feature-importance
    and calibration diagnostics -- `dataset.train`/`dataset.test` are
    never touched, and this load only happens after every existing
    manifest/dataset-experiment-ref validation below has already
    succeeded. Returns (manifest_path, metrics_path).
    """
    model_path, model_manifest_path = model_artifact_paths(model_version)
    if not model_path.exists():
        raise FileNotFoundError(
            f"cannot write experiment record: model artifact not found at {model_path} "
            "-- persist it first (Step 7's save_model/build_and_save_final_model)."
        )
    model_manifest = load_model_metadata(model_manifest_path)
    _validate_model_manifest_feature_schema(model_manifest)

    dataset_experiment_id, dataset_experiment_manifest_path = _dataset_experiment_ref(model_manifest)

    importance_report, calibration_report = _compute_importance_and_calibration(model_version, model_manifest)

    experiment_id = f"exp_{model_manifest.dataset_provenance['dataset_version']}_{model_version}"
    experiment_dir = EXPERIMENTS_DIR / experiment_id

    manifest = ExperimentManifest(
        experiment_id=experiment_id,
        experiment_kind="ml_model_training",
        created_at=datetime.now(timezone.utc).isoformat(),
        description=(
            "Phase 4 ML baseline training + validation-based model selection "
            "(logistic_regression, random_forest, gradient_boosting); "
            f"{model_manifest.selection['selected_candidate']} selected by validation macro F1, "
            f"refit on train+val, persisted as {model_version}."
        ),
        dataset_experiment_ref={
            "experiment_id": dataset_experiment_id,
            "manifest_path": dataset_experiment_manifest_path.relative_to(_REPO_ROOT).as_posix(),
            "manifest_sha256": _sha256_of(dataset_experiment_manifest_path),
        },
        model_artifact_ref={
            "model_version": model_version,
            "model_path": model_path.relative_to(_REPO_ROOT).as_posix(),
            "model_sha256": _sha256_of(model_path),
            "model_manifest_path": model_manifest_path.relative_to(_REPO_ROOT).as_posix(),
            "model_manifest_sha256": _sha256_of(model_manifest_path),
        },
        dataset_version=model_manifest.dataset_provenance["dataset_version"],
        sim_engine_version=model_manifest.dataset_provenance["sim_engine_version"],
        generator_version=model_manifest.dataset_provenance["generator_version"],
        random_seed=model_manifest.random_seed,
        model_version=model_version,
        software_versions={
            "python": platform.python_version(),
            "numpy": model_manifest.numpy_version,
            "scikit_learn": model_manifest.sklearn_version,
            "joblib": model_manifest.joblib_version,
        },
    )

    metrics: dict[str, Any] = {
        "selection_metric": model_manifest.selection["selection_metric"],
        "tie_break_metric": model_manifest.selection["tie_break_metric"],
        "selected_candidate": model_manifest.selection["selected_candidate"],
        "candidates_val_metrics": model_manifest.selection["candidates_val_metrics"],
        "final_test_metrics": model_manifest.final_test_metrics,
        "split_counts": model_manifest.split_counts,
        "feature_importance": asdict(importance_report),
        "calibration": asdict(calibration_report),
    }

    manifest_path = experiment_dir / "manifest.json"
    metrics_path = experiment_dir / "metrics.json"
    _write_json(asdict(manifest), manifest_path)
    _write_json(metrics, metrics_path)
    return manifest_path, metrics_path


def write_experiment_plots(model_version: str = DEFAULT_MODEL_VERSION) -> tuple[Path, Path]:
    """Render Section 30's PNG/SVG summary plots (`evaluation.plots`)
    for an experiment record that `write_experiment_record` has
    ALREADY written, into `experiments/exp_<id>/plots/`.

    Thin orchestration only: reuses `_compute_importance_and
    _calibration` exactly as `write_experiment_record` does, then
    hands the two reports to `evaluation.plots.write_experiment_plots`.
    Deliberately never calls `write_experiment_record` itself and
    never touches `manifest.json`/`metrics.json` -- re-running this
    function re-renders only the plot files, so it can never perturb
    an already-frozen `created_at` timestamp or any other already-
    written field. Raises FileNotFoundError if the experiment record
    doesn't exist yet (run `write_experiment_record` first).
    """
    model_path, model_manifest_path = model_artifact_paths(model_version)
    if not model_path.exists():
        raise FileNotFoundError(
            f"cannot write experiment plots: model artifact not found at {model_path} "
            "-- persist it first (Step 7's save_model/build_and_save_final_model)."
        )
    model_manifest = load_model_metadata(model_manifest_path)
    _validate_model_manifest_feature_schema(model_manifest)

    experiment_id = f"exp_{model_manifest.dataset_provenance['dataset_version']}_{model_version}"
    experiment_dir = EXPERIMENTS_DIR / experiment_id
    if not (experiment_dir / "manifest.json").exists():
        raise FileNotFoundError(
            f"cannot write experiment plots: no experiment record at {experiment_dir} -- "
            "run write_experiment_record(model_version) first."
        )

    importance_report, calibration_report = _compute_importance_and_calibration(model_version, model_manifest)
    return _render_experiment_plots(experiment_dir / "plots", importance_report, calibration_report)


def load_experiment_manifest(experiment_id: str) -> dict[str, Any]:
    path = EXPERIMENTS_DIR / experiment_id / "manifest.json"
    if not path.exists():
        raise FileNotFoundError(f"experiment manifest not found: {path}")
    with path.open() as handle:
        return json.load(handle)


def load_experiment_metrics(experiment_id: str) -> dict[str, Any]:
    path = EXPERIMENTS_DIR / experiment_id / "metrics.json"
    if not path.exists():
        raise FileNotFoundError(f"experiment metrics not found: {path}")
    with path.open() as handle:
        return json.load(handle)
