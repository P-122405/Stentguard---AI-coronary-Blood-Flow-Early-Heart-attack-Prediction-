"""Cross-cutting integration tests, Phase 7 Step 6 (Section 35:
"Integration | pytest | Full scenario run through the real API, not
mocks"). Builds on Steps 1-5's own `tests/integration/*.py` files.

The gap this file closes: `GET /ml/models`' `hyperparameters` and
`class_labels` fields are unit-tested in
`tests/backend/test_ml_models.py`
(`test_hyperparameters_match_the_frozen_step4_configuration`,
`test_final_test_metrics_match_the_frozen_step5_values`) -- but only
against **hardcoded literal expectations** (`hp["n_estimators"] == 300`,
`hp["random_state"] == 0`, etc.), never against the **actual live
`RandomForestClassifier` object** that is really loaded and really
serving `POST /ml/predict` and the WS stream's own internal
`_latest_ml_prediction`. `tests/backend/test_inference_service.py:325`
separately checks `service.model.n_features_in_` -- but only against
`len(MODEL_FEATURE_COLUMNS)` in isolation, never against what
`GET /ml/models`'s own `n_features` field reports through the real
HTTP API. A grep across every test file in the repository for
`get_params`, `classes_`, and `n_features_in_` confirms `get_params()`
and `.classes_` are never referenced anywhere, and `n_features_in_` is
checked exactly once, never cross-checked against the API response.

This is a genuine, previously-uncaught drift risk: `backend/app/schemas/model.py`'s
`ModelInfo.from_manifest` reports whatever `models/random_forest_v1/manifest.json`
says -- if that manifest ever fell out of sync with the actual
persisted `model.joblib` (a classic MLOps failure mode: a hand-edited
manifest, or a manifest regenerated against a different model binary),
every existing test would keep passing (they only check the manifest's
self-reported numbers against other hardcoded/manifest-derived
expectations) while `GET /ml/models` silently lied about what model is
actually running. Only a test that independently asks the real,
already-loaded `RandomForestClassifier` object itself -- via the same
`get_inference_service()` singleton `Depends(get_inference_service)`
wires into every ML-touching route (`backend/app/services/inference.py`) --
can catch that. This is exactly the "consistency between independently
exposed representations" / "architectural invariant involving multiple
services" category Step 6 is scoped to: the manifest-derived API
response vs. the real fitted estimator object backing it.

Reuses Steps 1-5's own established conventions: self-contained
per-module fixtures (no shared `conftest.py`), the same frozen-artifact
hash-snapshot technique (this file only ever reads `.get_params()`/
`.classes_`/`.n_features_in_` -- read-only attribute access on an
already-loaded, already-fitted estimator; nothing here can mutate it),
and the exact same `get_inference_service()` singleton
Step 3's own cross-check test already established as a legitimate,
non-mocked way to reach the real object backing a route's response.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services.inference import get_inference_service, reset_inference_service_cache
from backend.app.services.scenario_registry import reset_scenario_registry_cache
from backend.app.services.simulation_session import reset_session_store
from backend.app.services.simulation_stream import reset_stream_state

_REPO_ROOT = Path(__file__).resolve().parents[2]

FROZEN_ARTIFACTS = [
    _REPO_ROOT / "models" / "random_forest_v1" / "model.joblib",
    _REPO_ROOT / "models" / "random_forest_v1" / "manifest.json",
    _REPO_ROOT / "experiments" / "exp_0.1.0_random_forest_v1" / "manifest.json",
    _REPO_ROOT / "experiments" / "exp_0.1.0_random_forest_v1" / "metrics.json",
    _REPO_ROOT / "data" / "generated" / "0.1.0" / "medium_seed20260823" / "raw.parquet",
    _REPO_ROOT / "data" / "processed" / "0.1.0" / "medium_seed20260823" / "features.parquet",
    _REPO_ROOT / "data" / "processed" / "0.1.0" / "medium_seed20260823" / "metadata.json",
]


@pytest.fixture(autouse=True)
def _clear_caches():
    reset_scenario_registry_cache()
    reset_session_store()
    reset_inference_service_cache()
    reset_stream_state()
    yield
    reset_scenario_registry_cache()
    reset_session_store()
    reset_inference_service_cache()
    reset_stream_state()


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def _sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snapshot_frozen_artifacts() -> dict[Path, str]:
    return {path: _sha256_of(path) for path in FROZEN_ARTIFACTS if path.exists()}


# --------------------------------------------------------------------------
# GET /ml/models' reported metadata vs. the real, already-loaded
# RandomForestClassifier object actually serving predictions.
# --------------------------------------------------------------------------


def test_reported_hyperparameters_exactly_match_the_real_serving_models_get_params(client):
    """`ModelInfo.hyperparameters` (from `manifest.json`) must describe
    the *actual* fitted estimator, not just an independently-recorded
    number. Fetches `GET /ml/models` through the real HTTP boundary
    (which lazily loads the process-wide `InferenceService` singleton),
    then reaches into that exact same singleton
    (`get_inference_service()` -- no second load, no reimport of a
    different model) and compares the full dict against the live
    model's own `get_params()`. `tests/backend/test_ml_models.py` only
    checks 4 of these keys against hardcoded literals; this checks
    every key the API reports against the ground truth object.
    """
    artifacts_before = _snapshot_frozen_artifacts()

    response = client.get("/ml/models")
    assert response.status_code == 200
    reported_hyperparameters = response.json()["models"][0]["hyperparameters"]

    service = get_inference_service()
    real_hyperparameters = service.model.get_params()

    assert reported_hyperparameters == real_hyperparameters, (
        "GET /ml/models reported hyperparameters that do not match the real, "
        "already-loaded model object actually serving predictions"
    )

    assert _snapshot_frozen_artifacts() == artifacts_before, "reading model metadata modified a frozen artifact"


def test_reported_class_labels_and_feature_count_match_the_real_serving_models_own_attributes(client):
    """`ModelInfo.class_labels`/`n_features` must describe the real
    fitted estimator's own `.classes_`/`.n_features_in_` attributes --
    not just the canonical `SEVERITY_CLASSES`/`MODEL_FEATURE_COLUMNS`
    constants Step 4 already cross-checked against. A model
    accidentally loaded against a mismatched manifest (e.g. wrong
    `class_labels` order, or a stale `n_features`) would still pass
    Step 4's schema-constant check, since that constant never changes
    -- only asking the real object itself catches this.
    """
    artifacts_before = _snapshot_frozen_artifacts()

    response = client.get("/ml/models")
    assert response.status_code == 200
    entry = response.json()["models"][0]

    service = get_inference_service()
    real_class_labels = [str(label) for label in service.model.classes_]

    assert entry["class_labels"] == real_class_labels
    assert entry["n_features"] == service.model.n_features_in_
    assert entry["n_features"] == len(entry["feature_names"])

    assert _snapshot_frozen_artifacts() == artifacts_before, "reading model metadata modified a frozen artifact"
