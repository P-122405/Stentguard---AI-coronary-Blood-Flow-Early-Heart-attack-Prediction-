"""Tests for ml/stentguard_ml/persistence.py (Phase 4 Step 7: model
persistence and reproducible artifact loading for the frozen Step 5
Random Forest winner).

Same convention as test_model_selection.py / test_random_forest.py:
a module-scoped fixture builds+saves the artifact once (against the
real persisted Medium dataset, reproducing Step 7's own deliverable
exactly -- same code, same data, same seeds), then most tests reload
and inspect it. The `_isolate_models_dir` autouse fixture redirects
`persistence.MODELS_DIR` to a throwaway pytest-managed directory for
the whole module, so this build+reload cycle -- and every other test
in this file -- never reads or writes the real
`models/random_forest_v1/`; merely running this test module must not
mutate that canonical artifact. Corrupted/missing-artifact tests
additionally use their own `tmp_path` on top of that for
per-test-specific isolation.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from sklearn.ensemble import RandomForestClassifier

from ml.stentguard_ml.features.loader import (
    DEFAULT_FEATURES_PARQUET,
    DEFAULT_METADATA_JSON,
    MODEL_FEATURE_COLUMNS,
    LoadedMLDataset,
    load_medium_dataset,
)
from ml.stentguard_ml.persistence import (
    DEFAULT_MODEL_VERSION,
    MODEL_TYPE,
    MODELS_DIR,
    ModelManifest,
    build_and_save_final_model,
    load_model,
    load_model_metadata,
    model_artifact_paths,
    save_model,
    save_model_metadata,
)
from ml.stentguard_ml.training.model_selection import (
    refit_winner_on_train_and_val,
    select_best_candidate,
)
from ml.stentguard_ml.training.random_forest import TrainedRandomForest
from simulation.stentguard_sim.scenarios import SEVERITY_CLASSES

_REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module", autouse=True)
def _isolate_models_dir(tmp_path_factory):
    """Redirects `persistence.MODELS_DIR` to a pytest-managed throwaway
    directory for this entire test module, so building/loading the
    Step 7 deliverable here never touches the real `models/` tree.
    `persistence.py` has no `_REPO_ROOT`-relative path logic tied to
    `MODELS_DIR` (unlike `experiment_record.py`'s `EXPERIMENTS_DIR`),
    so a plain `tmp_path_factory` directory -- outside the repo,
    pytest-cleaned -- is safe here.

    Both the live `persistence` module attribute (which every
    `load_model`/`save_model`/`model_artifact_paths` call reads at call
    time) and this test file's own already-`from`-imported `MODELS_DIR`
    name are patched, since a couple of tests below compare against
    the bare imported name directly.
    """
    import ml.stentguard_ml.persistence as persistence_module

    mp = pytest.MonkeyPatch()
    tmp_dir = tmp_path_factory.mktemp("models")
    mp.setattr(persistence_module, "MODELS_DIR", tmp_dir)
    mp.setattr(sys.modules[__name__], "MODELS_DIR", tmp_dir)
    yield tmp_dir
    mp.undo()


@pytest.fixture(scope="module")
def medium_dataset() -> LoadedMLDataset:
    return load_medium_dataset()


@pytest.fixture(scope="module")
def persisted_artifact(medium_dataset) -> tuple[Path, Path]:
    """Builds and saves the real Step 7 deliverable once."""
    return build_and_save_final_model(medium_dataset, model_version=DEFAULT_MODEL_VERSION)


@pytest.fixture(scope="module")
def refit_winner(medium_dataset) -> TrainedRandomForest:
    """The exact refit-on-train+val winner, built independently of
    `persisted_artifact` (own selection+refit call) so predictions can
    be compared against whatever got saved to disk."""
    selection = select_best_candidate(medium_dataset)
    assert selection.winner_name == "random_forest"
    return refit_winner_on_train_and_val(selection, medium_dataset)


# --------------------------------------------------------------------------
# Path convention.
# --------------------------------------------------------------------------


def test_model_artifact_paths_follow_architecture_section_32_layout():
    model_path, manifest_path = model_artifact_paths("random_forest_v1")
    assert model_path == MODELS_DIR / "random_forest_v1" / "model.joblib"
    assert manifest_path == MODELS_DIR / "random_forest_v1" / "manifest.json"


def test_persisted_artifact_paths_match_convention(persisted_artifact):
    model_path, manifest_path = persisted_artifact
    assert model_path == MODELS_DIR / DEFAULT_MODEL_VERSION / "model.joblib"
    assert manifest_path == MODELS_DIR / DEFAULT_MODEL_VERSION / "manifest.json"
    assert model_path.exists()
    assert manifest_path.exists()


# --------------------------------------------------------------------------
# Save -> load round trip.
# --------------------------------------------------------------------------


def test_load_model_returns_a_fitted_random_forest_classifier(persisted_artifact):
    model, manifest = load_model(DEFAULT_MODEL_VERSION)
    assert isinstance(model, RandomForestClassifier)
    assert hasattr(model, "estimators_")
    assert isinstance(manifest, ModelManifest)


def test_loaded_model_has_the_exact_frozen_configuration(persisted_artifact):
    model, _ = load_model(DEFAULT_MODEL_VERSION)
    assert len(model.estimators_) == 300
    assert model.n_estimators == 300
    assert model.random_state == 0
    assert model.class_weight == "balanced"
    assert model.n_jobs == -1
    assert model.n_features_in_ == 17


def test_loaded_feature_ordering_matches_model_feature_columns(persisted_artifact):
    _, manifest = load_model(DEFAULT_MODEL_VERSION)
    assert manifest.feature_names == MODEL_FEATURE_COLUMNS
    assert manifest.n_features == 17


def test_predictions_from_loaded_model_match_refit_winner_on_val(
    persisted_artifact, refit_winner, medium_dataset
):
    loaded_model, _ = load_model(DEFAULT_MODEL_VERSION)
    original_preds = list(refit_winner.model.predict(medium_dataset.X_val))
    loaded_preds = list(loaded_model.predict(medium_dataset.X_val))
    assert original_preds == loaded_preds


def test_predictions_from_loaded_model_match_refit_winner_on_test(
    persisted_artifact, refit_winner, medium_dataset
):
    loaded_model, _ = load_model(DEFAULT_MODEL_VERSION)
    original_preds = list(refit_winner.model.predict(medium_dataset.X_test))
    loaded_preds = list(loaded_model.predict(medium_dataset.X_test))
    assert original_preds == loaded_preds


def test_loading_does_not_refit_the_model(persisted_artifact):
    model, _ = load_model(DEFAULT_MODEL_VERSION)
    n_estimators_before = len(model.estimators_)
    first_tree_node_count_before = model.estimators_[0].tree_.node_count

    load_model(DEFAULT_MODEL_VERSION)  # load again -- must not mutate/refit anything

    assert len(model.estimators_) == n_estimators_before
    assert model.estimators_[0].tree_.node_count == first_tree_node_count_before


# --------------------------------------------------------------------------
# Metadata content / agreement with the actual estimator.
# --------------------------------------------------------------------------


def test_manifest_model_type_and_target(persisted_artifact):
    _, manifest = load_model(DEFAULT_MODEL_VERSION)
    assert manifest.model_type == MODEL_TYPE == "random_forest"
    assert manifest.target_name == "severity_class"
    assert manifest.class_labels == tuple(SEVERITY_CLASSES)


def test_manifest_hyperparameters_agree_with_the_loaded_estimator(persisted_artifact):
    model, manifest = load_model(DEFAULT_MODEL_VERSION)
    assert manifest.hyperparameters["n_estimators"] == model.n_estimators == 300
    assert manifest.hyperparameters["random_state"] == model.random_state == 0
    assert manifest.hyperparameters["n_jobs"] == model.n_jobs == -1
    assert manifest.hyperparameters["class_weight"] == model.class_weight == "balanced"


def test_manifest_records_the_step5_selection_outcome(persisted_artifact):
    _, manifest = load_model(DEFAULT_MODEL_VERSION)
    assert manifest.selection["selection_metric"] == "macro_f1"
    assert manifest.selection["tie_break_metric"] == "accuracy"
    assert manifest.selection["selected_candidate"] == "random_forest"
    assert set(manifest.selection["candidates_val_metrics"]) == {
        "logistic_regression",
        "random_forest",
        "gradient_boosting",
    }
    rf_val_f1 = manifest.selection["candidates_val_metrics"]["random_forest"]["macro_f1"]
    for name, metrics in manifest.selection["candidates_val_metrics"].items():
        assert metrics["macro_f1"] <= rf_val_f1 + 1e-12


def test_manifest_final_test_metrics_are_already_computed_step5_values(persisted_artifact):
    _, manifest = load_model(DEFAULT_MODEL_VERSION)
    metrics = manifest.final_test_metrics
    assert metrics["accuracy"] == pytest.approx(0.9225, abs=0.001)
    assert metrics["macro_precision"] == pytest.approx(0.9280, abs=0.001)
    assert metrics["macro_recall"] == pytest.approx(0.9237, abs=0.001)
    assert metrics["macro_f1"] == pytest.approx(0.9242, abs=0.001)
    assert metrics["class_labels"] == ["healthy", "mild", "moderate", "severe"]


def test_manifest_dataset_provenance_matches_the_real_persisted_dataset(persisted_artifact):
    _, manifest = load_model(DEFAULT_MODEL_VERSION)
    provenance = manifest.dataset_provenance
    assert provenance["dataset_version"] == "0.1.0"
    # POSIX-style (forward-slash) regardless of host OS -- see
    # test_dataset_provenance_paths_are_posix_style below for the
    # dedicated cross-platform-reproducibility assertion.
    assert provenance["features_parquet_path"] == DEFAULT_FEATURES_PARQUET.relative_to(
        _REPO_ROOT
    ).as_posix()
    assert provenance["metadata_json_path"] == DEFAULT_METADATA_JSON.relative_to(_REPO_ROOT).as_posix()
    assert len(provenance["features_parquet_sha256"]) == 64
    assert len(provenance["metadata_json_sha256"]) == 64


def test_dataset_provenance_paths_are_posix_style(persisted_artifact):
    """Manifest path strings must be reproducible byte-for-byte across
    platforms (Windows/Linux/macOS) -- a backslash here would mean a
    model persisted on Windows produces a different manifest than the
    same model persisted on Linux, for no reason other than which OS
    happened to run the training script."""
    _, manifest = load_model(DEFAULT_MODEL_VERSION)
    for key in ("features_parquet_path", "metadata_json_path"):
        value = manifest.dataset_provenance[key]
        assert "\\" not in value, f"{key} contains a backslash: {value!r}"


def test_manifest_split_counts_match_the_loaded_dataset(persisted_artifact, medium_dataset):
    _, manifest = load_model(DEFAULT_MODEL_VERSION)
    assert manifest.split_counts == {
        "n_train": len(medium_dataset.y_train),
        "n_val": len(medium_dataset.y_val),
        "n_test": len(medium_dataset.y_test),
    }


def test_manifest_records_installed_package_versions(persisted_artifact):
    _, manifest = load_model(DEFAULT_MODEL_VERSION)
    assert manifest.sklearn_version
    assert manifest.numpy_version
    assert manifest.joblib_version


# --------------------------------------------------------------------------
# Rejecting incompatible artifacts.
# --------------------------------------------------------------------------


def test_save_model_rejects_an_unfitted_estimator(medium_dataset):
    from ml.stentguard_ml.training.random_forest import build_random_forest

    unfitted = TrainedRandomForest(
        model=build_random_forest(), feature_names=MODEL_FEATURE_COLUMNS, classes_=()
    )
    with pytest.raises(ValueError, match="not fitted"):
        save_model(
            unfitted,
            "should-not-be-written",
            random_seed=0,
            selection_report={},
            final_test_metrics={},
            dataset_provenance={},
            split_counts={},
        )


def test_save_model_rejects_wrong_feature_order(medium_dataset):
    import dataclasses

    selection = select_best_candidate(medium_dataset)
    refit = refit_winner_on_train_and_val(selection, medium_dataset)
    wrong_order = dataclasses.replace(refit, feature_names=tuple(reversed(refit.feature_names)))

    with pytest.raises(ValueError, match="canonical"):
        save_model(
            wrong_order,
            "should-not-be-written",
            random_seed=0,
            selection_report={},
            final_test_metrics={},
            dataset_provenance={},
            split_counts={},
        )


def test_load_model_rejects_feature_schema_mismatch(tmp_path):
    manifest = _fake_manifest(feature_names=tuple(reversed(MODEL_FEATURE_COLUMNS)))
    manifest_path = tmp_path / "manifest.json"
    save_model_metadata(manifest, manifest_path)
    loaded = load_model_metadata(manifest_path)

    from ml.stentguard_ml.persistence import _validate_manifest

    with pytest.raises(ValueError, match="feature_names"):
        _validate_manifest(loaded, expected_dataset_version=None)


def test_load_model_rejects_model_type_mismatch(tmp_path):
    manifest = _fake_manifest(model_type="gradient_boosting")
    manifest_path = tmp_path / "manifest.json"
    save_model_metadata(manifest, manifest_path)
    loaded = load_model_metadata(manifest_path)

    from ml.stentguard_ml.persistence import _validate_manifest

    with pytest.raises(ValueError, match="model_type"):
        _validate_manifest(loaded, expected_dataset_version=None)


def test_load_model_rejects_dataset_version_mismatch_when_expected_is_given(persisted_artifact):
    with pytest.raises(ValueError, match="dataset_version"):
        load_model(DEFAULT_MODEL_VERSION, expected_dataset_version="9.9.9-does-not-exist")


def test_load_model_accepts_matching_expected_dataset_version(persisted_artifact):
    model, manifest = load_model(DEFAULT_MODEL_VERSION, expected_dataset_version="0.1.0")
    assert manifest.dataset_provenance["dataset_version"] == "0.1.0"


# --------------------------------------------------------------------------
# Corrupted / missing artifact handling.
# --------------------------------------------------------------------------


def test_load_model_raises_on_missing_manifest(tmp_path, monkeypatch):
    import ml.stentguard_ml.persistence as persistence_module

    monkeypatch.setattr(persistence_module, "MODELS_DIR", tmp_path)
    with pytest.raises(FileNotFoundError):
        load_model("nonexistent-version")


def test_load_model_raises_on_missing_model_file_but_present_manifest(tmp_path, monkeypatch):
    import ml.stentguard_ml.persistence as persistence_module

    monkeypatch.setattr(persistence_module, "MODELS_DIR", tmp_path)
    manifest = _fake_manifest()
    _, manifest_path = model_artifact_paths("orphan-manifest-only")
    save_model_metadata(manifest, manifest_path)

    with pytest.raises(FileNotFoundError):
        load_model("orphan-manifest-only")


def test_load_model_metadata_raises_on_corrupted_json(tmp_path):
    bad_path = tmp_path / "manifest.json"
    bad_path.write_text("{ this is not valid json ]")
    with pytest.raises(ValueError, match="not valid JSON"):
        load_model_metadata(bad_path)


def test_load_model_metadata_raises_on_missing_required_field(tmp_path):
    manifest = _fake_manifest()
    manifest_path = tmp_path / "manifest.json"
    save_model_metadata(manifest, manifest_path)

    raw = json.loads(manifest_path.read_text())
    del raw["sklearn_version"]
    manifest_path.write_text(json.dumps(raw))

    with pytest.raises(ValueError, match="missing required field"):
        load_model_metadata(manifest_path)


def test_load_model_metadata_raises_on_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_model_metadata(tmp_path / "does-not-exist.json")


# --------------------------------------------------------------------------
# No dataset access/modification during load.
# --------------------------------------------------------------------------


def test_loading_does_not_modify_persisted_dataset_artifacts(persisted_artifact):
    import hashlib

    def sha256_of(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    before_features = sha256_of(DEFAULT_FEATURES_PARQUET)
    before_metadata = sha256_of(DEFAULT_METADATA_JSON)

    load_model(DEFAULT_MODEL_VERSION)

    assert sha256_of(DEFAULT_FEATURES_PARQUET) == before_features
    assert sha256_of(DEFAULT_METADATA_JSON) == before_metadata


def test_loading_does_not_touch_the_dataset_loader_module(persisted_artifact, monkeypatch):
    import ml.stentguard_ml.persistence as persistence_module

    def _forbidden(*args, **kwargs):
        raise AssertionError("load_model must never read/regenerate a dataset")

    # load_model's own body never imports/calls the loader at all --
    # confirm no such symbol is even bound in this module's namespace.
    assert not hasattr(persistence_module, "load_medium_dataset")
    assert not hasattr(persistence_module, "build_ml_dataset")


# --------------------------------------------------------------------------
# build_and_save_final_model: reproduces Step 5, never a new selection.
# --------------------------------------------------------------------------


def test_build_and_save_final_model_reproduces_the_random_forest_winner(medium_dataset, tmp_path, monkeypatch):
    import ml.stentguard_ml.persistence as persistence_module

    monkeypatch.setattr(persistence_module, "MODELS_DIR", tmp_path)
    model_path, manifest_path = build_and_save_final_model(medium_dataset, model_version="repro-check")

    model, manifest = load_model("repro-check")
    assert manifest.selection["selected_candidate"] == "random_forest"
    assert isinstance(model, RandomForestClassifier)


def test_build_and_save_final_model_refuses_to_persist_a_non_rf_winner(medium_dataset, tmp_path, monkeypatch):
    import dataclasses

    import ml.stentguard_ml.persistence as persistence_module

    monkeypatch.setattr(persistence_module, "MODELS_DIR", tmp_path)

    real_select = persistence_module.select_best_candidate

    def _fake_select(dataset):
        result = real_select(dataset)
        return dataclasses.replace(result, winner_name="gradient_boosting")

    monkeypatch.setattr(persistence_module, "select_best_candidate", _fake_select)

    with pytest.raises(ValueError, match="refusing to persist"):
        build_and_save_final_model(medium_dataset, model_version="should-not-exist")


# --------------------------------------------------------------------------
# Fresh-process (subprocess) round trip.
# --------------------------------------------------------------------------


def test_artifact_loads_and_predicts_identically_in_a_fresh_process(persisted_artifact, medium_dataset):
    sample = medium_dataset.X_test[:5]
    # A subprocess starts with no knowledge of this process's
    # monkeypatched persistence_module.MODELS_DIR, so it is told
    # explicitly where the isolated artifact actually lives --
    # otherwise it would look for (and not find) a real
    # models/<version>/ that this test module never writes.
    isolated_models_dir = persisted_artifact[0].parent.parent

    script = (
        "import json, sys; "
        "sys.path.insert(0, %r); "
        "import ml.stentguard_ml.persistence as persistence_module; "
        "persistence_module.MODELS_DIR = __import__('pathlib').Path(%r); "
        "from ml.stentguard_ml.persistence import load_model, DEFAULT_MODEL_VERSION; "
        "model, manifest = load_model(DEFAULT_MODEL_VERSION); "
        "sample = json.loads(sys.stdin.read()); "
        "preds = model.predict(sample).tolist(); "
        "print(json.dumps({'preds': preds, 'model_type': manifest.model_type, "
        "'n_estimators': model.n_estimators}))"
    ) % (str(_REPO_ROOT), str(isolated_models_dir))

    result = subprocess.run(
        [sys.executable, "-c", script],
        input=json.dumps(sample),
        capture_output=True,
        text=True,
        cwd=_REPO_ROOT,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)

    assert payload["model_type"] == "random_forest"
    assert payload["n_estimators"] == 300

    from ml.stentguard_ml.persistence import DEFAULT_MODEL_VERSION as _v
    in_process_model, _ = load_model(_v)
    in_process_preds = list(in_process_model.predict(sample))
    assert payload["preds"] == in_process_preds


# --------------------------------------------------------------------------
# Helpers.
# --------------------------------------------------------------------------


def _fake_manifest(
    *,
    model_type: str = "random_forest",
    feature_names: tuple[str, ...] = MODEL_FEATURE_COLUMNS,
) -> ModelManifest:
    return ModelManifest(
        model_type=model_type,
        model_version="fake",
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
        selection={},
        final_test_metrics={},
        dataset_provenance={"dataset_version": "0.1.0"},
        split_counts={"n_train": 0, "n_val": 0, "n_test": 0},
    )
