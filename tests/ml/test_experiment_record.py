"""Tests for ml/stentguard_ml/experiment_record.py (Phase 4 Step 8:
the ML-training reproducibility record under experiments/, completing
Section 20's training pipeline).

Same convention as test_persistence.py: a module-scoped fixture writes
the record once (against a copy of the real persisted Step 7 model
artifact, reproducing Step 8's own deliverable content exactly), then
most tests reload and inspect it. The `_isolate_experiment_and_model_dirs`
autouse fixture redirects both `experiment_record.EXPERIMENTS_DIR` and
`persistence.MODELS_DIR` to throwaway directories for the whole
module, so this write+reload cycle -- and every other test in this
file -- never reads or writes the real
`experiments/exp_0.1.0_random_forest_v1/` or
`models/random_forest_v1/`; merely running this test module must not
mutate those canonical artifacts. Malformed/missing-input tests
additionally use their own `tmp_path` on top of that for
per-test-specific isolation.

Note: unlike a plain `tmp_path`, the throwaway directories here are
nested under the real `models/`/`experiments/` (not under the system
temp dir) -- `write_experiment_record` calls `.relative_to(_REPO_ROOT)`
on paths it resolves, and `_REPO_ROOT` there is a fixed module
constant (the real repo root), so an out-of-repo tmp_path makes that
raise ValueError.

Phase 8 Step 2 addition: `write_experiment_record` now also persists
`evaluation.importance`/`evaluation.calibration` results into
`metrics.json` (Section 21). The tests below covering those two new
sections reuse this same isolated `experiment_paths` fixture -- no new
fixture, no real-model retraining -- and separately re-derive the
expected values by calling `analyze_random_forest_importance`/
`analyze_random_forest_calibration` directly against the same
isolated, copied model + the real (read-only) validation split, to
prove the persisted numbers are the real functions' real output and
not a hand-typed stand-in.

Phase 8 Step 3 addition: `write_experiment_plots` (a separate,
opt-in function -- see its own docstring) renders Section 30's
`plots/` files from the same reports. Its tests below reuse this same
isolated `experiment_paths` fixture and specifically check that
calling it never rewrites the already-written `manifest.json`/
`metrics.json` (hash-compared before/after) -- the whole reason it is
a separate function rather than folded into `write_experiment_record`.
The heavier `evaluation.plots` unit-level rendering/determinism tests
(SVG structure, all-17-features, all-4-classes) live in
`tests/ml/test_plots.py`, not here.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

import pytest

from ml.stentguard_ml.evaluation.calibration import analyze_random_forest_calibration
from ml.stentguard_ml.evaluation.importance import analyze_random_forest_importance
from ml.stentguard_ml.experiment_record import (
    EXPERIMENTS_DIR,
    load_experiment_manifest,
    load_experiment_metrics,
    write_experiment_plots,
    write_experiment_record,
)
from ml.stentguard_ml.features.loader import DEFAULT_FEATURES_PARQUET, DEFAULT_METADATA_JSON, load_ml_dataset
from ml.stentguard_ml.persistence import DEFAULT_MODEL_VERSION, ModelManifest, load_model, model_artifact_paths, save_model_metadata
from ml.stentguard_ml.training.random_forest import TrainedRandomForest

_REPO_ROOT = Path(__file__).resolve().parents[2]

# Captured at collection time, before the autouse fixture below ever
# patches `experiment_record.EXPERIMENTS_DIR` -- Path objects are
# immutable, so this name keeps pointing at the real, canonical
# `experiments/` directory for the whole module regardless of later
# patching. Used only to check the constant's own production
# definition (Section 32's convention), not "wherever a given test
# run happened to write to" (that's `experiment_record_module.EXPERIMENTS_DIR`,
# a live lookup, used everywhere else).
_REAL_EXPERIMENTS_DIR = EXPERIMENTS_DIR


def _sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope="module", autouse=True)
def _isolate_experiment_and_model_dirs(tmp_path_factory):
    """Redirects `experiment_record.EXPERIMENTS_DIR` and
    `persistence.MODELS_DIR` to throwaway directories for this entire
    test module. `write_experiment_record` only READS the
    already-persisted Step 7 model artifact (never rebuilds it), so
    the real one is copied in rather than retraining a Random Forest
    just to run this test module; the real Phase 3 dataset-generation
    experiment record is copied in the same way, since
    `_dataset_experiment_ref` needs it to resolve against.
    """
    import ml.stentguard_ml.experiment_record as experiment_record_module
    import ml.stentguard_ml.persistence as persistence_module

    tmp_models_dir = _REPO_ROOT / "models" / "_test_tmp_experiment_record"
    tmp_experiments_dir = _REPO_ROOT / "experiments" / "_test_tmp_experiment_record"
    shutil.rmtree(tmp_models_dir, ignore_errors=True)
    shutil.rmtree(tmp_experiments_dir, ignore_errors=True)
    tmp_models_dir.mkdir()
    tmp_experiments_dir.mkdir()

    real_model_dir = _REPO_ROOT / "models" / DEFAULT_MODEL_VERSION
    shutil.copytree(real_model_dir, tmp_models_dir / DEFAULT_MODEL_VERSION)

    real_dataset_experiment_dir = _REPO_ROOT / "experiments" / "exp_0.1.0_medium_seed20260823"
    shutil.copytree(
        real_dataset_experiment_dir, tmp_experiments_dir / "exp_0.1.0_medium_seed20260823"
    )

    mp = pytest.MonkeyPatch()
    mp.setattr(persistence_module, "MODELS_DIR", tmp_models_dir)
    mp.setattr(experiment_record_module, "EXPERIMENTS_DIR", tmp_experiments_dir)
    try:
        yield tmp_models_dir, tmp_experiments_dir
    finally:
        mp.undo()
        shutil.rmtree(tmp_models_dir, ignore_errors=True)
        shutil.rmtree(tmp_experiments_dir, ignore_errors=True)


@pytest.fixture(scope="module")
def experiment_paths(_isolate_experiment_and_model_dirs) -> tuple[Path, Path]:
    """Writes the Step 8 deliverable once, into the isolated throwaway
    experiments dir (see `_isolate_experiment_and_model_dirs`)."""
    return write_experiment_record(DEFAULT_MODEL_VERSION)


@pytest.fixture(scope="module")
def experiment_id(experiment_paths) -> str:
    manifest_path, _ = experiment_paths
    return manifest_path.parent.name


# --------------------------------------------------------------------------
# Files exist / naming convention.
# --------------------------------------------------------------------------


def test_write_experiment_record_creates_manifest_and_metrics(experiment_paths):
    manifest_path, metrics_path = experiment_paths
    assert manifest_path.exists()
    assert metrics_path.exists()
    assert manifest_path.parent == metrics_path.parent


def test_experiment_id_follows_dataset_version_model_version_convention(experiment_id):
    # Mirrors scripts/generate_dataset.py's own
    # f"exp_{dataset_version}_{generation_slug}" convention exactly.
    assert experiment_id == "exp_0.1.0_random_forest_v1"


def test_experiment_dir_is_directly_under_experiments_dir(experiment_paths):
    import ml.stentguard_ml.experiment_record as experiment_record_module

    manifest_path, _ = experiment_paths
    # Live lookup: wherever this test run's (possibly isolated)
    # EXPERIMENTS_DIR currently points, the record must be directly
    # under it -- not nested any deeper.
    assert manifest_path.parent.parent == experiment_record_module.EXPERIMENTS_DIR


def test_experiments_dir_constant_follows_architecture_section_32_convention():
    # Independent of the isolation fixture: checks the constant's own
    # real production definition, not wherever a given test run
    # redirected it to.
    assert _REAL_EXPERIMENTS_DIR == _REPO_ROOT / "experiments"


# --------------------------------------------------------------------------
# manifest.json structure / content.
# --------------------------------------------------------------------------


def test_manifest_has_the_expected_top_level_keys(experiment_id):
    manifest = load_experiment_manifest(experiment_id)
    expected_keys = {
        "experiment_id",
        "experiment_kind",
        "created_at",
        "description",
        "dataset_experiment_ref",
        "model_artifact_ref",
        "dataset_version",
        "sim_engine_version",
        "generator_version",
        "random_seed",
        "model_version",
        "software_versions",
    }
    assert set(manifest.keys()) == expected_keys


def test_manifest_experiment_kind_and_version_fields(experiment_id):
    manifest = load_experiment_manifest(experiment_id)
    assert manifest["experiment_kind"] == "ml_model_training"
    assert manifest["model_version"] == DEFAULT_MODEL_VERSION
    assert manifest["dataset_version"] == "0.1.0"
    assert manifest["random_seed"] == 0


def test_manifest_dataset_experiment_ref_points_to_the_real_phase3_record(experiment_id):
    manifest = load_experiment_manifest(experiment_id)
    ref = manifest["dataset_experiment_ref"]
    assert ref["experiment_id"] == "exp_0.1.0_medium_seed20260823"
    referenced_path = _REPO_ROOT / ref["manifest_path"]
    assert referenced_path.exists()
    assert ref["manifest_sha256"] == _sha256_of(referenced_path)


def test_manifest_model_artifact_ref_points_to_the_real_persisted_model(experiment_id):
    manifest = load_experiment_manifest(experiment_id)
    ref = manifest["model_artifact_ref"]
    assert ref["model_version"] == DEFAULT_MODEL_VERSION

    model_path, model_manifest_path = model_artifact_paths(DEFAULT_MODEL_VERSION)
    assert (_REPO_ROOT / ref["model_path"]) == model_path
    assert (_REPO_ROOT / ref["model_manifest_path"]) == model_manifest_path
    assert ref["model_sha256"] == _sha256_of(model_path)
    assert ref["model_manifest_sha256"] == _sha256_of(model_manifest_path)


def test_manifest_path_strings_are_posix_style(experiment_id):
    """Every path string in the experiment manifest must be reproducible
    byte-for-byte across platforms -- a backslash here would mean the
    same training run produces a different committed manifest depending
    on whether it was regenerated on Windows or Linux/macOS."""
    manifest = load_experiment_manifest(experiment_id)
    path_values = [
        manifest["dataset_experiment_ref"]["manifest_path"],
        manifest["model_artifact_ref"]["model_path"],
        manifest["model_artifact_ref"]["model_manifest_path"],
    ]
    for value in path_values:
        assert "\\" not in value, f"path string contains a backslash: {value!r}"


def test_manifest_software_versions_are_recorded(experiment_id):
    manifest = load_experiment_manifest(experiment_id)
    versions = manifest["software_versions"]
    assert set(versions) == {"python", "numpy", "scikit_learn", "joblib"}
    assert all(versions.values())


# --------------------------------------------------------------------------
# metrics.json structure / content.
# --------------------------------------------------------------------------


def test_metrics_has_the_expected_top_level_keys(experiment_id):
    metrics = load_experiment_metrics(experiment_id)
    expected_keys = {
        "selection_metric",
        "tie_break_metric",
        "selected_candidate",
        "candidates_val_metrics",
        "final_test_metrics",
        "split_counts",
        "feature_importance",
        "calibration",
    }
    assert set(metrics.keys()) == expected_keys


def test_metrics_selection_metric_and_winner(experiment_id):
    metrics = load_experiment_metrics(experiment_id)
    assert metrics["selection_metric"] == "macro_f1"
    assert metrics["tie_break_metric"] == "accuracy"
    assert metrics["selected_candidate"] == "random_forest"


def test_metrics_all_three_candidates_present_and_rf_has_highest_val_macro_f1(experiment_id):
    metrics = load_experiment_metrics(experiment_id)
    candidates = metrics["candidates_val_metrics"]
    assert set(candidates) == {"logistic_regression", "random_forest", "gradient_boosting"}
    rf_f1 = candidates["random_forest"]["macro_f1"]
    for name, values in candidates.items():
        assert values["macro_f1"] <= rf_f1 + 1e-12


def test_metrics_final_test_metrics_use_canonical_class_order(experiment_id):
    metrics = load_experiment_metrics(experiment_id)
    assert metrics["final_test_metrics"]["class_labels"] == ["healthy", "mild", "moderate", "severe"]


def test_metrics_final_test_metrics_match_reported_step5_values(experiment_id):
    metrics = load_experiment_metrics(experiment_id)
    final = metrics["final_test_metrics"]
    assert final["accuracy"] == pytest.approx(0.9225, abs=0.001)
    assert final["macro_precision"] == pytest.approx(0.9280, abs=0.001)
    assert final["macro_recall"] == pytest.approx(0.9237, abs=0.001)
    assert final["macro_f1"] == pytest.approx(0.9242, abs=0.001)


def test_metrics_split_counts_are_present_and_positive(experiment_id):
    metrics = load_experiment_metrics(experiment_id)
    counts = metrics["split_counts"]
    assert counts["n_train"] > 0
    assert counts["n_val"] > 0
    assert counts["n_test"] > 0


# --------------------------------------------------------------------------
# metrics.json: feature importance / calibration (Phase 8 Step 2).
# --------------------------------------------------------------------------


@pytest.fixture(scope="module")
def direct_evaluation_reports(experiment_paths):
    """Recomputes importance/calibration independently of
    `write_experiment_record`'s own internal call -- same isolated
    model artifact (see `_isolate_experiment_and_model_dirs`), same
    real (read-only) validation split -- to prove the persisted
    `metrics.json` values are this real, already-tested function
    output, not a hand-typed stand-in."""
    fitted_model, model_manifest = load_model(DEFAULT_MODEL_VERSION)
    dataset = load_ml_dataset(DEFAULT_FEATURES_PARQUET, DEFAULT_METADATA_JSON)
    trained = TrainedRandomForest(
        model=fitted_model,
        feature_names=model_manifest.feature_names,
        classes_=tuple(fitted_model.classes_),
    )
    importance_report = analyze_random_forest_importance(trained, dataset)
    calibration_report = analyze_random_forest_calibration(trained, dataset)
    return importance_report, calibration_report


def test_metrics_feature_importance_is_well_formed(experiment_id):
    metrics = load_experiment_metrics(experiment_id)
    importance = metrics["feature_importance"]
    assert len(importance["feature_names"]) == 17
    assert len(importance["features"]) == 17
    for entry in importance["features"]:
        assert set(entry) == {
            "feature_name",
            "native_importance",
            "native_rank",
            "permutation_importance_mean",
            "permutation_importance_std",
        }
    assert sorted(entry["native_rank"] for entry in importance["features"]) == list(range(1, 18))


def test_metrics_calibration_is_well_formed(experiment_id):
    metrics = load_experiment_metrics(experiment_id)
    calibration = metrics["calibration"]
    assert calibration["class_labels"] == ["healthy", "mild", "moderate", "severe"]
    assert calibration["n_bins"] == 10
    assert calibration["strategy"] == "uniform"
    assert len(calibration["per_class"]) == 4
    for entry in calibration["per_class"]:
        assert set(entry) == {
            "label",
            "prob_true",
            "prob_pred",
            "n_bins_populated",
            "brier_score",
            "support",
        }
    assert 0.0 <= calibration["mean_brier_score"] <= 1.0


def test_persisted_feature_importance_matches_direct_recomputation(experiment_id, direct_evaluation_reports):
    importance_report, _ = direct_evaluation_reports
    metrics = load_experiment_metrics(experiment_id)
    # Round-tripped through json (like the persisted file) so tuples in
    # the freshly-computed dataclass compare equal to the lists loaded
    # back from disk, instead of a spurious tuple-vs-list mismatch.
    expected = json.loads(json.dumps(asdict(importance_report)))
    assert metrics["feature_importance"] == expected


def test_persisted_calibration_matches_direct_recomputation(experiment_id, direct_evaluation_reports):
    _, calibration_report = direct_evaluation_reports
    metrics = load_experiment_metrics(experiment_id)
    expected = json.loads(json.dumps(asdict(calibration_report)))
    assert metrics["calibration"] == expected


# --------------------------------------------------------------------------
# load_experiment_manifest / load_experiment_metrics: missing input.
# --------------------------------------------------------------------------


def test_load_experiment_manifest_raises_on_missing_experiment():
    with pytest.raises(FileNotFoundError):
        load_experiment_manifest("exp_does_not_exist")


def test_load_experiment_metrics_raises_on_missing_experiment():
    with pytest.raises(FileNotFoundError):
        load_experiment_metrics("exp_does_not_exist")


# --------------------------------------------------------------------------
# Determinism: repeated writes agree on everything but created_at.
# --------------------------------------------------------------------------


def test_repeated_write_is_deterministic_except_created_at(experiment_paths, experiment_id):
    manifest_before = load_experiment_manifest(experiment_id)
    metrics_before = load_experiment_metrics(experiment_id)

    write_experiment_record(DEFAULT_MODEL_VERSION)

    manifest_after = load_experiment_manifest(experiment_id)
    metrics_after = load_experiment_metrics(experiment_id)

    manifest_before_no_ts = {k: v for k, v in manifest_before.items() if k != "created_at"}
    manifest_after_no_ts = {k: v for k, v in manifest_after.items() if k != "created_at"}
    assert manifest_before_no_ts == manifest_after_no_ts
    assert metrics_before == metrics_after


# --------------------------------------------------------------------------
# write_experiment_plots (Phase 8 Step 3): Section 30's plots/ files.
# --------------------------------------------------------------------------


def test_write_experiment_plots_creates_expected_files(experiment_paths):
    manifest_path, _ = experiment_paths
    plots_dir = manifest_path.parent / "plots"

    importance_path, calibration_path = write_experiment_plots(DEFAULT_MODEL_VERSION)

    assert importance_path == plots_dir / "feature_importance.svg"
    assert calibration_path == plots_dir / "calibration.svg"
    assert importance_path.exists() and importance_path.stat().st_size > 0
    assert calibration_path.exists() and calibration_path.stat().st_size > 0


def test_write_experiment_plots_does_not_modify_manifest_or_metrics(experiment_paths):
    manifest_path, metrics_path = experiment_paths
    before_manifest = _sha256_of(manifest_path)
    before_metrics = _sha256_of(metrics_path)

    write_experiment_plots(DEFAULT_MODEL_VERSION)

    assert _sha256_of(manifest_path) == before_manifest
    assert _sha256_of(metrics_path) == before_metrics


def test_write_experiment_plots_does_not_modify_the_persisted_model_artifact(experiment_paths):
    model_path, model_manifest_path = model_artifact_paths(DEFAULT_MODEL_VERSION)
    before_model = _sha256_of(model_path)
    before_manifest = _sha256_of(model_manifest_path)

    write_experiment_plots(DEFAULT_MODEL_VERSION)

    assert _sha256_of(model_path) == before_model
    assert _sha256_of(model_manifest_path) == before_manifest


def test_write_experiment_plots_raises_if_experiment_record_not_written_yet(tmp_path):
    import ml.stentguard_ml.experiment_record as experiment_record_module
    import ml.stentguard_ml.persistence as persistence_module

    other_models_dir = tmp_path / "models"
    other_experiments_dir = tmp_path / "experiments"
    other_models_dir.mkdir()
    other_experiments_dir.mkdir()

    real_model_dir = _REPO_ROOT / "models" / DEFAULT_MODEL_VERSION
    shutil.copytree(real_model_dir, other_models_dir / DEFAULT_MODEL_VERSION)

    mp = pytest.MonkeyPatch()
    mp.setattr(persistence_module, "MODELS_DIR", other_models_dir)
    mp.setattr(experiment_record_module, "EXPERIMENTS_DIR", other_experiments_dir)
    try:
        # The model artifact exists but write_experiment_record() was
        # never called against `other_experiments_dir`, so no
        # manifest.json exists yet for it to render plots alongside.
        with pytest.raises(FileNotFoundError, match="no experiment record"):
            write_experiment_plots(DEFAULT_MODEL_VERSION)
    finally:
        mp.undo()


# --------------------------------------------------------------------------
# Input validation: missing / incompatible model artifacts.
# --------------------------------------------------------------------------


def test_write_experiment_record_raises_if_model_artifact_missing(tmp_path, monkeypatch):
    import ml.stentguard_ml.persistence as persistence_module

    monkeypatch.setattr(persistence_module, "MODELS_DIR", tmp_path)
    with pytest.raises(FileNotFoundError, match="model artifact not found"):
        write_experiment_record("nonexistent-version")


def test_write_experiment_record_raises_if_dataset_experiment_record_missing(tmp_path, monkeypatch):
    import ml.stentguard_ml.persistence as persistence_module

    monkeypatch.setattr(persistence_module, "MODELS_DIR", tmp_path)
    _write_fake_model_artifact(
        "bogus-dataset-version",
        dataset_provenance={
            "dataset_version": "9.9.9",
            "features_parquet_path": "data/processed/9.9.9/nonexistent_slug/features.parquet",
        },
    )

    with pytest.raises(FileNotFoundError, match="dataset experiment record"):
        write_experiment_record("bogus-dataset-version")


def test_write_experiment_record_raises_on_feature_schema_mismatch(tmp_path, monkeypatch):
    import ml.stentguard_ml.persistence as persistence_module
    from ml.stentguard_ml.features.loader import MODEL_FEATURE_COLUMNS

    monkeypatch.setattr(persistence_module, "MODELS_DIR", tmp_path)
    _write_fake_model_artifact(
        "wrong-feature-order",
        feature_names=tuple(reversed(MODEL_FEATURE_COLUMNS)),
    )

    with pytest.raises(ValueError, match="MODEL_FEATURE_COLUMNS"):
        write_experiment_record("wrong-feature-order")


def test_write_experiment_record_raises_on_leakage_column_reference(tmp_path, monkeypatch):
    import ml.stentguard_ml.persistence as persistence_module
    from ml.stentguard_ml.features.loader import MODEL_FEATURE_COLUMNS

    monkeypatch.setattr(persistence_module, "MODELS_DIR", tmp_path)
    tampered = ("stenosis_percentage",) + MODEL_FEATURE_COLUMNS[1:]
    _write_fake_model_artifact("leaked-feature", feature_names=tampered)

    with pytest.raises(ValueError, match="leakage"):
        write_experiment_record("leaked-feature")


def test_write_experiment_record_raises_on_bookkeeping_column_reference(tmp_path, monkeypatch):
    import ml.stentguard_ml.persistence as persistence_module
    from ml.stentguard_ml.features.loader import MODEL_FEATURE_COLUMNS

    monkeypatch.setattr(persistence_module, "MODELS_DIR", tmp_path)
    tampered = ("run_id",) + MODEL_FEATURE_COLUMNS[1:]
    _write_fake_model_artifact("bookkeeping-feature", feature_names=tampered)

    with pytest.raises(ValueError, match="bookkeeping"):
        write_experiment_record("bookkeeping-feature")


# --------------------------------------------------------------------------
# No retraining, no dataset access, no mutation of existing artifacts.
# --------------------------------------------------------------------------


def test_module_never_binds_a_training_or_dataset_loading_symbol():
    """As of Phase 8 Step 2, the module DOES bind `load_ml_dataset`
    (read-only, validation-split-only, to feed Section 21's importance/
    calibration analyses -- see the module docstring's "Phase 8 Step 2
    addition" paragraph) -- that name is deliberately absent from
    `forbidden` below. What must still never appear is any training
    entry point, any selection/refit function, or either of the
    training-pipeline's own convenience full-dataset loaders
    (`load_medium_dataset`, `build_ml_dataset`) -- this module still
    never trains, reselects, or touches `dataset.train`/`dataset.test`.
    """
    import ml.stentguard_ml.experiment_record as experiment_record_module

    forbidden = (
        "train_baseline",
        "train_random_forest",
        "train_gradient_boosting",
        "select_best_candidate",
        "refit_winner_on_train_and_val",
        "load_medium_dataset",
        "build_ml_dataset",
    )
    for name in forbidden:
        assert not hasattr(experiment_record_module, name), (
            f"experiment_record.py must never bind {name!r} -- it only repackages "
            "an already-frozen result, it never retrains or touches a dataset split"
        )
    assert hasattr(experiment_record_module, "load_ml_dataset"), (
        "expected the Phase 8 Step 2 read-only, validation-split-only dataset load "
        "to still be present via load_ml_dataset"
    )


def test_writing_record_does_not_modify_persisted_dataset_artifacts(experiment_paths):
    before_features = _sha256_of(DEFAULT_FEATURES_PARQUET)
    before_metadata = _sha256_of(DEFAULT_METADATA_JSON)

    write_experiment_record(DEFAULT_MODEL_VERSION)

    assert _sha256_of(DEFAULT_FEATURES_PARQUET) == before_features
    assert _sha256_of(DEFAULT_METADATA_JSON) == before_metadata


def test_writing_record_does_not_modify_the_persisted_model_artifact(experiment_paths):
    model_path, model_manifest_path = model_artifact_paths(DEFAULT_MODEL_VERSION)
    before_model = _sha256_of(model_path)
    before_manifest = _sha256_of(model_manifest_path)

    write_experiment_record(DEFAULT_MODEL_VERSION)

    assert _sha256_of(model_path) == before_model
    assert _sha256_of(model_manifest_path) == before_manifest


# --------------------------------------------------------------------------
# experiments/ is meant to be committed (unlike models/ and data/).
# --------------------------------------------------------------------------


def test_experiment_record_files_are_not_gitignored(experiment_paths):
    manifest_path, metrics_path = experiment_paths
    for path in (manifest_path, metrics_path):
        result = subprocess.run(
            ["git", "check-ignore", "-q", str(path)], cwd=_REPO_ROOT
        )
        assert result.returncode != 0, f"{path} should NOT be gitignored (Section 30)"


# --------------------------------------------------------------------------
# Helpers.
# --------------------------------------------------------------------------


def _write_fake_model_artifact(
    model_version: str,
    *,
    feature_names: tuple[str, ...] | None = None,
    dataset_provenance: dict | None = None,
) -> None:
    from ml.stentguard_ml.features.loader import MODEL_FEATURE_COLUMNS
    from simulation.stentguard_sim.scenarios import SEVERITY_CLASSES

    feature_names = feature_names if feature_names is not None else MODEL_FEATURE_COLUMNS
    dataset_provenance = dataset_provenance or {
        "dataset_version": "0.1.0",
        "features_parquet_path": "data/processed/0.1.0/medium_seed20260823/features.parquet",
    }

    model_path, manifest_path = model_artifact_paths(model_version)
    model_path.parent.mkdir(parents=True, exist_ok=True)
    model_path.write_bytes(b"not-a-real-joblib-file-but-only-existence-is-checked")

    manifest = ModelManifest(
        model_type="random_forest",
        model_version=model_version,
        created_at="2026-01-01T00:00:00+00:00",
        sklearn_version="0.0.0",
        numpy_version="0.0.0",
        joblib_version="0.0.0",
        feature_names=feature_names,
        n_features=len(feature_names),
        target_name="severity_class",
        class_labels=tuple(SEVERITY_CLASSES),
        hyperparameters={"n_estimators": 300, "random_state": 0, "n_jobs": -1, "class_weight": "balanced"},
        random_seed=0,
        selection={
            "selection_metric": "macro_f1",
            "tie_break_metric": "accuracy",
            "selected_candidate": "random_forest",
            "candidates_val_metrics": {},
        },
        final_test_metrics={},
        dataset_provenance=dataset_provenance,
        split_counts={"n_train": 0, "n_val": 0, "n_test": 0},
    )
    save_model_metadata(manifest, manifest_path)
