"""Tests for scripts/train_baseline.py (Phase 4 Section 20's named
pipeline driver -- a thin orchestrator over already-tested Steps 1-9
library code, not a second competing training implementation).

Two groups, mirroring the module-scoped-real-fixture / tmp_path
conventions already used by test_persistence.py and
test_experiment_record.py:

- Lightweight orchestration tests: `load_ml_dataset`,
  `build_and_save_final_model`, `load_model`, and
  `write_experiment_record` are monkeypatched at the
  `scripts.train_baseline` module level (the standard "patch where
  it's looked up" rule) so these run in milliseconds and never touch
  the real Medium dataset or train a single model. They verify the
  script's own orchestration/argument-passing/error-handling, not the
  already-tested library algorithms underneath.
- One real end-to-end smoke test that actually runs the full pipeline
  against the persisted Medium dataset, but with
  `persistence.MODELS_DIR` / `experiment_record.EXPERIMENTS_DIR`
  monkeypatched to `tmp_path` (same technique
  test_persistence.py's own `test_build_and_save_final_model_*` tests
  already use for `MODELS_DIR`) so it never touches
  `models/random_forest_v1/` or `experiments/exp_0.1.0_random_forest_v1/`.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import scripts.train_baseline as train_baseline_module
from scripts.train_baseline import main

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _sha256_of(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tracked_files_snapshot(relative_dir: str) -> dict[str, str]:
    """Sha256 of every git-tracked file under `relative_dir`, keyed by
    path relative to `_REPO_ROOT`. Used to verify the CLI itself never
    writes into a directory it has no business touching, independent
    of whatever unrelated, legitimate changes the working tree already
    has there (unlike a bare `git diff`, which can't tell the two
    apart)."""
    result = subprocess.run(
        ["git", "ls-files", relative_dir], cwd=_REPO_ROOT, capture_output=True, text=True, check=True
    )
    relative_paths = [line for line in result.stdout.splitlines() if line]
    return {rel: _sha256_of(_REPO_ROOT / rel) for rel in relative_paths}


# --------------------------------------------------------------------------
# Importability / --help.
# --------------------------------------------------------------------------


def test_module_is_importable():
    assert hasattr(train_baseline_module, "main")
    assert callable(train_baseline_module.main)


def test_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main(["--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "--features" in captured.out
    assert "--metadata" in captured.out
    assert "--model-version" in captured.out
    assert "--dataset-version" in captured.out


def test_help_works_as_a_subprocess_entry_point():
    # Mirrors scripts/generate_dataset.py's own `python -m scripts.X`
    # invocation convention.
    result = subprocess.run(
        [sys.executable, "-m", "scripts.train_baseline", "--help"],
        cwd=_REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "train_baseline.py" in result.stdout


# --------------------------------------------------------------------------
# Invalid-input failure modes (fast -- no dataset access).
# --------------------------------------------------------------------------


def test_nonexistent_features_path_is_a_clean_nonzero_failure(tmp_path, capsys):
    metadata = tmp_path / "metadata.json"
    metadata.write_text("{}")
    with pytest.raises(SystemExit) as exc_info:
        main(["--features", str(tmp_path / "does-not-exist.parquet"), "--metadata", str(metadata)])
    assert exc_info.value.code != 0
    captured = capsys.readouterr()
    assert "does not exist" in captured.err


def test_nonexistent_metadata_path_is_a_clean_nonzero_failure(tmp_path, capsys):
    features = tmp_path / "features.parquet"
    features.write_bytes(b"")
    with pytest.raises(SystemExit) as exc_info:
        main(["--features", str(features), "--metadata", str(tmp_path / "does-not-exist.json")])
    assert exc_info.value.code != 0
    captured = capsys.readouterr()
    assert "does not exist" in captured.err


def test_non_canonical_but_existing_dataset_paths_are_rejected(tmp_path, capsys):
    # Exists on disk, but is not the canonical Medium dataset path --
    # persistence.build_and_save_final_model's provenance capture is
    # hardwired to the canonical paths (see module docstring), so this
    # script refuses rather than silently record wrong provenance.
    features = tmp_path / "features.parquet"
    features.write_bytes(b"not-a-real-parquet-file")
    metadata = tmp_path / "metadata.json"
    metadata.write_text("{}")

    with pytest.raises(SystemExit) as exc_info:
        main(["--features", str(features), "--metadata", str(metadata)])
    assert exc_info.value.code != 0
    captured = capsys.readouterr()
    assert "canonical" in captured.err


def test_pipeline_value_error_is_a_clean_nonzero_exit_not_a_traceback(
    tmp_path, monkeypatch, capsys
):
    features = tmp_path / "features.parquet"
    features.write_bytes(b"")
    metadata = tmp_path / "metadata.json"
    metadata.write_text("{}")
    monkeypatch.setattr(train_baseline_module, "DEFAULT_FEATURES_PARQUET", features)
    monkeypatch.setattr(train_baseline_module, "DEFAULT_METADATA_JSON", metadata)

    def _raise(*_args, **_kwargs):
        raise ValueError("simulated dataset validation failure")

    monkeypatch.setattr(train_baseline_module, "load_ml_dataset", _raise)

    exit_code = main(["--features", str(features), "--metadata", str(metadata)])
    assert exit_code == 1
    captured = capsys.readouterr()
    assert "simulated dataset validation failure" in captured.err


# --------------------------------------------------------------------------
# Orchestration: mocked library boundary (fast, no real training).
# --------------------------------------------------------------------------


class _PoisonedSequence(list):
    def __iter__(self):
        raise AssertionError("train_baseline.py must never read test-split values directly")

    def __getitem__(self, item):
        raise AssertionError("train_baseline.py must never read test-split values directly")


class _FakeManifest:
    selection = {
        "candidates_val_metrics": {
            "logistic_regression": {"accuracy": 0.5, "macro_f1": 0.5},
            "random_forest": {"accuracy": 0.9, "macro_f1": 0.9},
            "gradient_boosting": {"accuracy": 0.85, "macro_f1": 0.85},
        },
        "selected_candidate": "random_forest",
    }
    final_test_metrics = {"accuracy": 0.9, "macro_f1": 0.9}
    dataset_provenance = {"dataset_version": "0.1.0", "seed": 20260823}


@pytest.fixture()
def mocked_pipeline(tmp_path, monkeypatch):
    """Patches every library-boundary call `train_baseline.main` makes,
    at the `scripts.train_baseline` module level (the module's own
    imported names, not the original submodules) -- the standard
    "patch where it's looked up" rule. Returns a dict of call-capture
    lists a test can assert against.
    """
    features = tmp_path / "features.parquet"
    features.write_bytes(b"")
    metadata = tmp_path / "metadata.json"
    metadata.write_text("{}")
    monkeypatch.setattr(train_baseline_module, "DEFAULT_FEATURES_PARQUET", features)
    monkeypatch.setattr(train_baseline_module, "DEFAULT_METADATA_JSON", metadata)

    calls: list[str] = []
    fake_dataset = SimpleNamespace(
        y_train=[0, 1, 2],
        y_val=[0, 1],
        y_test=_PoisonedSequence(["healthy", "mild"]),
    )

    def _fake_load_ml_dataset(features_path, metadata_path):
        calls.append("load_ml_dataset")
        assert Path(features_path) == features
        assert Path(metadata_path) == metadata
        return fake_dataset

    def _fake_build_and_save_final_model(dataset, model_version):
        calls.append("build_and_save_final_model")
        assert dataset is fake_dataset
        assert model_version == "mock-version"
        return tmp_path / "model.joblib", tmp_path / "manifest.json"

    def _fake_load_model(model_version, *, expected_dataset_version=None):
        calls.append("load_model")
        assert model_version == "mock-version"
        assert expected_dataset_version is None
        return object(), _FakeManifest()

    def _fake_write_experiment_record(model_version):
        calls.append("write_experiment_record")
        assert model_version == "mock-version"
        return tmp_path / "exp_manifest.json", tmp_path / "exp_metrics.json"

    monkeypatch.setattr(train_baseline_module, "load_ml_dataset", _fake_load_ml_dataset)
    monkeypatch.setattr(
        train_baseline_module, "build_and_save_final_model", _fake_build_and_save_final_model
    )
    monkeypatch.setattr(train_baseline_module, "load_model", _fake_load_model)
    monkeypatch.setattr(
        train_baseline_module, "write_experiment_record", _fake_write_experiment_record
    )

    return {
        "features": features,
        "metadata": metadata,
        "calls": calls,
        "fake_dataset": fake_dataset,
    }


def test_orchestration_calls_the_pipeline_stages_in_order(mocked_pipeline):
    exit_code = main(
        [
            "--features",
            str(mocked_pipeline["features"]),
            "--metadata",
            str(mocked_pipeline["metadata"]),
            "--model-version",
            "mock-version",
        ]
    )
    assert exit_code == 0
    assert mocked_pipeline["calls"] == [
        "load_ml_dataset",
        "build_and_save_final_model",
        "load_model",
        "write_experiment_record",
    ]


def test_orchestration_passes_the_loaded_dataset_through_unmodified(mocked_pipeline):
    # Proves the script never rebuilds/resplits/copies the dataset --
    # the exact object load_ml_dataset returns is what reaches
    # build_and_save_final_model (enforced inside the fake itself via
    # `assert dataset is fake_dataset`; this test just confirms the run
    # succeeds, i.e. that assertion never fired).
    exit_code = main(
        [
            "--features",
            str(mocked_pipeline["features"]),
            "--metadata",
            str(mocked_pipeline["metadata"]),
            "--model-version",
            "mock-version",
        ]
    )
    assert exit_code == 0


def test_orchestration_never_reads_test_split_values_directly(mocked_pipeline):
    # dataset.y_test is a _PoisonedSequence: if train_baseline.main
    # ever iterates/indexes it (rather than just taking len(), which
    # list.__len__ still permits) this raises AssertionError instead
    # of quietly passing.
    exit_code = main(
        [
            "--features",
            str(mocked_pipeline["features"]),
            "--metadata",
            str(mocked_pipeline["metadata"]),
            "--model-version",
            "mock-version",
        ]
    )
    assert exit_code == 0


def test_orchestration_prints_all_three_candidates_and_the_winner(mocked_pipeline, capsys):
    exit_code = main(
        [
            "--features",
            str(mocked_pipeline["features"]),
            "--metadata",
            str(mocked_pipeline["metadata"]),
            "--model-version",
            "mock-version",
        ]
    )
    assert exit_code == 0
    captured = capsys.readouterr()
    assert "logistic_regression" in captured.out
    assert "random_forest" in captured.out
    assert "gradient_boosting" in captured.out
    assert "Selected model: random_forest" in captured.out
    assert "Model artifact:" in captured.out
    assert "Experiment manifest:" in captured.out


def test_dataset_version_flag_is_forwarded_to_load_model(tmp_path, monkeypatch):
    features = tmp_path / "features.parquet"
    features.write_bytes(b"")
    metadata = tmp_path / "metadata.json"
    metadata.write_text("{}")
    monkeypatch.setattr(train_baseline_module, "DEFAULT_FEATURES_PARQUET", features)
    monkeypatch.setattr(train_baseline_module, "DEFAULT_METADATA_JSON", metadata)

    fake_dataset = SimpleNamespace(y_train=[0], y_val=[0], y_test=[0])
    monkeypatch.setattr(
        train_baseline_module, "load_ml_dataset", lambda *_a, **_k: fake_dataset
    )
    monkeypatch.setattr(
        train_baseline_module,
        "build_and_save_final_model",
        lambda *_a, **_k: (tmp_path / "model.joblib", tmp_path / "manifest.json"),
    )
    captured_kwargs = {}

    def _fake_load_model(model_version, *, expected_dataset_version=None):
        captured_kwargs["expected_dataset_version"] = expected_dataset_version
        return object(), _FakeManifest()

    monkeypatch.setattr(train_baseline_module, "load_model", _fake_load_model)
    monkeypatch.setattr(
        train_baseline_module,
        "write_experiment_record",
        lambda *_a, **_k: (tmp_path / "exp_manifest.json", tmp_path / "exp_metrics.json"),
    )

    exit_code = main(
        [
            "--features",
            str(features),
            "--metadata",
            str(metadata),
            "--dataset-version",
            "0.1.0",
        ]
    )
    assert exit_code == 0
    assert captured_kwargs["expected_dataset_version"] == "0.1.0"


# --------------------------------------------------------------------------
# Real end-to-end smoke test against the persisted Medium dataset.
# --------------------------------------------------------------------------


@pytest.fixture()
def real_pipeline_tmp_dirs(monkeypatch):
    """Runs the real pipeline but with persistence.MODELS_DIR and
    experiment_record.EXPERIMENTS_DIR redirected to throwaway
    directories -- so the real models/random_forest_v1/ and
    experiments/exp_0.1.0_random_forest_v1/ are never touched.

    Not pytest's `tmp_path` (which lives under /tmp, outside the repo):
    `ml.stentguard_ml.experiment_record.write_experiment_record` calls
    `.relative_to(_REPO_ROOT)` on both the model-artifact paths and the
    dataset-experiment-record path it resolves, and `_REPO_ROOT` there
    is a fixed module constant (the real repo root) -- an out-of-repo
    tmp_path makes that call raise ValueError. So this uses throwaway,
    distinctly-named directories nested under the real `models/` /
    `experiments/` (both already-existing, real directories) instead,
    and removes them again once the test finishes.

    write_experiment_record also needs the real Phase 3
    dataset-generation experiment record to resolve
    dataset_experiment_ref against, so that one directory is copied
    (read-only reference data, never the Phase 4 artifacts under test)
    into the throwaway experiments dir rather than reading it from the
    real tree directly.
    """
    import ml.stentguard_ml.experiment_record as experiment_record_module
    import ml.stentguard_ml.persistence as persistence_module

    tmp_models_dir = _REPO_ROOT / "models" / "_test_tmp_train_baseline_cli"
    tmp_experiments_dir = _REPO_ROOT / "experiments" / "_test_tmp_train_baseline_cli"
    shutil.rmtree(tmp_models_dir, ignore_errors=True)
    shutil.rmtree(tmp_experiments_dir, ignore_errors=True)
    tmp_models_dir.mkdir()
    tmp_experiments_dir.mkdir()

    real_dataset_experiment_dir = _REPO_ROOT / "experiments" / "exp_0.1.0_medium_seed20260823"
    shutil.copytree(
        real_dataset_experiment_dir, tmp_experiments_dir / "exp_0.1.0_medium_seed20260823"
    )

    monkeypatch.setattr(persistence_module, "MODELS_DIR", tmp_models_dir)
    monkeypatch.setattr(experiment_record_module, "EXPERIMENTS_DIR", tmp_experiments_dir)
    try:
        yield tmp_models_dir, tmp_experiments_dir
    finally:
        shutil.rmtree(tmp_models_dir, ignore_errors=True)
        shutil.rmtree(tmp_experiments_dir, ignore_errors=True)


def test_cli_runs_end_to_end_against_the_real_medium_dataset(real_pipeline_tmp_dirs, capsys):
    # Single heavy real run (LR + 300-tree RF + GB, once) -- every
    # assertion below reuses it rather than re-invoking main() and
    # re-training, per the "don't retrain repeatedly" instruction.
    from ml.stentguard_ml.features.loader import DEFAULT_FEATURES_PARQUET, DEFAULT_METADATA_JSON

    tmp_models_dir, tmp_experiments_dir = real_pipeline_tmp_dirs
    real_model = _REPO_ROOT / "models" / "random_forest_v1" / "model.joblib"
    real_model_manifest = _REPO_ROOT / "models" / "random_forest_v1" / "manifest.json"
    real_exp_metrics = _REPO_ROOT / "experiments" / "exp_0.1.0_random_forest_v1" / "metrics.json"
    canonical_before = {p: _sha256_of(p) for p in (real_model, real_model_manifest, real_exp_metrics)}
    dataset_before = {
        DEFAULT_FEATURES_PARQUET: _sha256_of(DEFAULT_FEATURES_PARQUET),
        DEFAULT_METADATA_JSON: _sha256_of(DEFAULT_METADATA_JSON),
    }
    frontend_before = _tracked_files_snapshot("frontend")

    exit_code = main(["--model-version", "cli-e2e-test"])

    assert exit_code == 0
    captured = capsys.readouterr()
    assert "logistic_regression" in captured.out
    assert "random_forest" in captured.out
    assert "gradient_boosting" in captured.out
    assert "Selected model: random_forest" in captured.out

    model_path = tmp_models_dir / "cli-e2e-test" / "model.joblib"
    manifest_path = tmp_models_dir / "cli-e2e-test" / "manifest.json"
    assert model_path.exists()
    assert manifest_path.exists()

    experiment_dir = tmp_experiments_dir / "exp_0.1.0_cli-e2e-test"
    assert (experiment_dir / "manifest.json").exists()
    assert (experiment_dir / "metrics.json").exists()

    import json

    manifest = json.loads(manifest_path.read_text())
    assert manifest["selection"]["selected_candidate"] == "random_forest"
    assert set(manifest["selection"]["candidates_val_metrics"]) == {
        "logistic_regression",
        "random_forest",
        "gradient_boosting",
    }
    # Matches the already-frozen Step 5/7 test-split result exactly
    # (deterministic: fixed seeds/config, same dataset) --
    # experiments/exp_0.1.0_random_forest_v1/metrics.json.
    assert manifest["final_test_metrics"]["accuracy"] == pytest.approx(0.9224806201550387)
    assert manifest["final_test_metrics"]["macro_f1"] == pytest.approx(0.9242424242424243)

    # Canonical Phase 4 artifacts and Phase 3 dataset artifacts must be
    # byte-identical before/after -- the CLI wrote only into the
    # monkeypatched tmp_path dirs.
    for path, digest_before in canonical_before.items():
        assert _sha256_of(path) == digest_before, f"{path} was modified by the CLI run"
    for path, digest_before in dataset_before.items():
        assert _sha256_of(path) == digest_before, f"{path} was modified by the CLI run"

    # frontend/ is Phase 6's own scope, not this CLI's -- the CLI must
    # never write there regardless of whatever else Phase 6 has
    # legitimately changed in the working tree.
    assert _tracked_files_snapshot("frontend") == frontend_before, "frontend/ was modified by the CLI run"


def test_protected_paths_are_untouched_by_the_cli():
    # backend/ was Phase 4's OWN scope boundary (off-limits while this
    # ML pipeline was being built), not a permanently protected path --
    # Phase 5 legitimately owns and modifies backend/ from here on, so
    # it is intentionally excluded from this list. frontend/ is the
    # same situation one phase later: Phase 6 legitimately owns and
    # modifies frontend/, so a blanket repo-wide `git diff` over it
    # would fail on Phase 6's own in-progress, legitimate changes --
    # that's a statement about the working tree, not about anything
    # this CLI did. simulation/, datasets/stentguard_datasets/, and
    # config/ remain protected here: this CLI has no legitimate reason
    # to ever touch any of them, in any phase, and nothing else in this
    # repo currently has a legitimate reason to modify them either, so
    # a repo-wide git-diff check is still a meaningful signal for those
    # three specifically. The narrower guarantee this test loses for
    # frontend/ -- that the CLI itself never writes there -- is instead
    # verified directly against the CLI's own real invocation by
    # `test_cli_runs_end_to_end_against_the_real_medium_dataset`'s
    # `frontend_before`/`frontend_after` snapshot, which isn't sensitive
    # to unrelated working-tree state the way a bare `git diff` is.
    result = subprocess.run(
        [
            "git",
            "diff",
            "--quiet",
            "--",
            "simulation/",
            "datasets/stentguard_datasets/",
            "config/",
        ],
        cwd=_REPO_ROOT,
    )
    assert result.returncode == 0, "a protected path has uncommitted changes"
