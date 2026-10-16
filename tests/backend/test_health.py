"""Tests for GET /health (Phase 5 Step 5: liveness/readiness check;
Section 26: "Liveness/readiness").

Uses FastAPI's TestClient against the real `backend.app.main.app`.
This endpoint has no legitimate reason to ever touch the model,
dataset, or any artifact -- most tests here exist to prove exactly
that, not just that a 200 comes back.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sklearn.ensemble import RandomForestClassifier

import backend.app.api.health as health_router_module
import backend.app.services.inference as service_module
from backend.app.main import app
from backend.app.services.inference import (
    get_inference_service,
    is_inference_service_loaded,
    reset_inference_service_cache,
)
from ml.stentguard_ml.features.loader import MODEL_FEATURE_COLUMNS
from ml.stentguard_ml.persistence import DEFAULT_MODEL_VERSION

_REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _clear_singleton_cache():
    reset_inference_service_cache()
    yield
    reset_inference_service_cache()


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def _sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------------------
# Endpoint exists, returns 200, matches the documented schema.
# --------------------------------------------------------------------------


def test_health_endpoint_exists(client):
    response = client.get("/health")
    assert response.status_code != 404


def test_health_endpoint_returns_200(client):
    response = client.get("/health")
    assert response.status_code == 200


def test_health_response_has_exactly_the_expected_fields(client):
    body = client.get("/health").json()
    assert set(body.keys()) == {"status", "model_service_loaded", "model_error"}


def test_health_status_is_ok(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"


# --------------------------------------------------------------------------
# Readiness signal: reflects the real singleton state, does not force a load.
# --------------------------------------------------------------------------


def test_model_service_loaded_is_false_before_any_ml_request(client):
    assert not is_inference_service_loaded()
    body = client.get("/health").json()
    assert body["model_service_loaded"] is False


def test_model_is_loaded_at_startup_before_any_request():
    with TestClient(app) as started:
        assert is_inference_service_loaded()
        body = started.get("/health").json()
    assert body["model_service_loaded"] is True
    assert body["model_error"] is None


def test_startup_load_failure_still_starts_and_reports_the_error(monkeypatch):
    def _missing_artifact(*args, **kwargs):
        raise FileNotFoundError(f"model artifact not found under {_REPO_ROOT}/models/random_forest_v1")

    monkeypatch.setattr(service_module, "load_inference_service", _missing_artifact)
    with TestClient(app) as started:
        response = started.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["model_service_loaded"] is False
    assert body["model_error"].startswith("FileNotFoundError: ")
    assert "model artifact not found" in body["model_error"]
    assert str(_REPO_ROOT) not in body["model_error"]
    assert "<repo>" in body["model_error"]


def test_model_service_loaded_becomes_true_after_a_predict_request(client):
    payload = {name: 1.0 for name in MODEL_FEATURE_COLUMNS}
    client.post("/ml/predict", json=payload)
    assert is_inference_service_loaded()
    body = client.get("/health").json()
    assert body["model_service_loaded"] is True


def test_model_service_loaded_becomes_true_after_a_models_request(client):
    client.get("/ml/models")
    body = client.get("/health").json()
    assert body["model_service_loaded"] is True


def test_model_service_loaded_becomes_true_after_a_datasets_request(client):
    client.get("/datasets")
    body = client.get("/health").json()
    assert body["model_service_loaded"] is True


def test_health_reflects_the_same_singleton_predict_uses(client):
    payload = {name: 1.0 for name in MODEL_FEATURE_COLUMNS}
    client.post("/ml/predict", json=payload)
    real_service = get_inference_service()
    assert is_inference_service_loaded()
    assert real_service.model_version == "random_forest_v1"
    body = client.get("/health").json()
    assert body["model_service_loaded"] is True


# --------------------------------------------------------------------------
# Explicit safeguards: cannot trigger training/refitting/dataset
# generation/arbitrary model selection/arbitrary filesystem access/
# test-set evaluation.
# --------------------------------------------------------------------------


def test_health_endpoint_never_calls_fit(client, monkeypatch):
    def _forbidden_fit(self, *args, **kwargs):
        raise AssertionError("GET /health must never call .fit()")

    monkeypatch.setattr(RandomForestClassifier, "fit", _forbidden_fit)
    response = client.get("/health")
    assert response.status_code == 200


def test_health_endpoint_only_reads_the_flag_and_never_calls_the_loader(client, monkeypatch):
    reset_inference_service_cache()

    def _forbidden(*args, **kwargs):
        raise AssertionError("GET /health must never call the inference loader")

    monkeypatch.setattr(service_module, "load_inference_service", _forbidden)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["model_service_loaded"] is False


def test_health_router_module_never_imports_joblib_or_persistence_load_model():
    assert not hasattr(health_router_module, "joblib")
    assert not hasattr(health_router_module, "load_model")


def test_health_router_module_never_binds_a_training_or_selection_symbol():
    forbidden = (
        "train_baseline",
        "train_random_forest",
        "train_gradient_boosting",
        "select_best_candidate",
        "refit_winner_on_train_and_val",
        "evaluate_refit_winner_on_test",
        "build_and_save_final_model",
    )
    for name in forbidden:
        assert not hasattr(health_router_module, name), (
            f"backend.app.api.health must never bind {name!r} -- a health "
            "check never trains, selects, evaluates, or refits anything"
        )


def test_health_router_module_never_binds_a_calibration_or_importance_symbol():
    forbidden = ("analyze_random_forest_calibration", "analyze_random_forest_importance")
    for name in forbidden:
        assert not hasattr(health_router_module, name)


def test_health_router_module_never_binds_a_dataset_generation_or_loading_symbol():
    forbidden = (
        "load_medium_dataset",
        "load_ml_dataset",
        "build_ml_dataset",
        "generate_dataset",
        "write_dataset",
        "read_feature_records",
        "read_metadata_records",
    )
    for name in forbidden:
        assert not hasattr(health_router_module, name), (
            f"backend.app.api.health must never bind {name!r} -- a health "
            "check never generates, loads, or reads a dataset"
        )


def test_health_endpoint_accepts_no_query_parameters_that_select_a_path_or_model():
    baseline = None  # avoid depending on client fixture ordering; call directly
    with TestClient(app) as c:
        baseline = c.get("/health").json()
        with_bogus_params = c.get(
            "/health",
            params={"model_version": "../../etc/passwd", "path": "/etc/passwd"},
        ).json()
    assert with_bogus_params == baseline


def test_get_health_route_has_no_path_or_query_parameters(client):
    openapi = client.get("/openapi.json").json()
    operation = openapi["paths"]["/health"]["get"]
    assert not operation.get("parameters")


def test_health_endpoint_does_not_access_the_test_split(client, monkeypatch):
    # Even indirectly: the loader's test-split accessor path must never
    # be touched by a health check.
    import ml.stentguard_ml.features.loader as loader_module

    def _forbidden(*args, **kwargs):
        raise AssertionError("GET /health must never access any dataset split")

    monkeypatch.setattr(loader_module, "load_medium_dataset", _forbidden)
    monkeypatch.setattr(loader_module, "load_ml_dataset", _forbidden)
    monkeypatch.setattr(loader_module, "build_ml_dataset", _forbidden)

    response = client.get("/health")
    assert response.status_code == 200


# --------------------------------------------------------------------------
# Artifact integrity: no artifact of any kind is modified.
# --------------------------------------------------------------------------


def test_health_endpoint_does_not_modify_any_artifact(client):
    payload = {name: 1.0 for name in MODEL_FEATURE_COLUMNS}
    # Warm the singleton first (so model_service_loaded is exercised as
    # both False and True across repeated calls) without this itself
    # being what's under test.
    client.post("/ml/predict", json=payload)

    paths = [
        _REPO_ROOT / "models" / "random_forest_v1" / "model.joblib",
        _REPO_ROOT / "models" / "random_forest_v1" / "manifest.json",
        _REPO_ROOT / "experiments" / "exp_0.1.0_random_forest_v1" / "manifest.json",
        _REPO_ROOT / "experiments" / "exp_0.1.0_random_forest_v1" / "metrics.json",
        _REPO_ROOT / "experiments" / "exp_0.1.0_medium_seed20260823" / "manifest.json",
    ]
    before = {p: _sha256_of(p) for p in paths}

    for _ in range(5):
        client.get("/health")

    for path, digest_before in before.items():
        assert _sha256_of(path) == digest_before, f"{path} was modified by GET /health"


def test_health_endpoint_does_not_modify_persisted_dataset_artifacts(client):
    from ml.stentguard_ml.features.loader import DEFAULT_FEATURES_PARQUET, DEFAULT_METADATA_JSON

    before_features = _sha256_of(DEFAULT_FEATURES_PARQUET)
    before_metadata = _sha256_of(DEFAULT_METADATA_JSON)

    client.get("/health")

    assert _sha256_of(DEFAULT_FEATURES_PARQUET) == before_features
    assert _sha256_of(DEFAULT_METADATA_JSON) == before_metadata


# --------------------------------------------------------------------------
# Deterministic / repeated calls.
# --------------------------------------------------------------------------


def test_repeated_calls_are_deterministic_given_the_same_singleton_state(client):
    first = client.get("/health").json()
    second = client.get("/health").json()
    assert first == second


# --------------------------------------------------------------------------
# OpenAPI verification (actually fetched, not just source inspection).
# --------------------------------------------------------------------------


def test_openapi_contains_get_health(client):
    openapi = client.get("/openapi.json").json()
    assert "/health" in openapi["paths"]
    assert "get" in openapi["paths"]["/health"]


def test_openapi_documents_the_health_response_schema(client):
    openapi = client.get("/openapi.json").json()
    operation = openapi["paths"]["/health"]["get"]
    response_schema_ref = operation["responses"]["200"]["content"]["application/json"]["schema"]
    assert response_schema_ref

    schemas = openapi["components"]["schemas"]
    assert "HealthResponse" in schemas
    props = schemas["HealthResponse"]["properties"]
    assert set(props) == {"status", "model_service_loaded", "model_error"}


def test_openapi_summary_and_description_are_present(client):
    openapi = client.get("/openapi.json").json()
    operation = openapi["paths"]["/health"]["get"]
    assert operation["summary"]
    assert operation["description"]


def test_openapi_still_contains_all_previously_implemented_endpoints(client):
    openapi = client.get("/openapi.json").json()
    for path in ("/ml/predict", "/ml/models", "/datasets", "/health"):
        assert path in openapi["paths"], f"{path} missing from OpenAPI"


# --------------------------------------------------------------------------
# No filesystem paths/secrets/internal stack traces exposed.
# --------------------------------------------------------------------------


def test_response_does_not_expose_filesystem_paths_or_internals(client):
    response_text = client.get("/health").text
    assert str(_REPO_ROOT) not in response_text
    assert ".joblib" not in response_text
    assert "Traceback" not in response_text


def test_unexpected_internal_error_does_not_leak_a_traceback(monkeypatch):
    def _boom():
        raise RuntimeError("simulated unexpected internal failure with /some/secret/path")

    monkeypatch.setattr(health_router_module, "is_inference_service_loaded", _boom)
    with TestClient(app, raise_server_exceptions=False) as raw_client:
        response = raw_client.get("/health")

    assert response.status_code == 500
    assert "Traceback" not in response.text
    assert "/some/secret/path" not in response.text
    assert str(_REPO_ROOT) not in response.text


# --------------------------------------------------------------------------
# Existing endpoints/tests unaffected by adding this router.
# --------------------------------------------------------------------------


def test_ml_predict_still_works_after_adding_health_router(client):
    payload = {name: 1.0 for name in MODEL_FEATURE_COLUMNS}
    response = client.post("/ml/predict", json=payload)
    assert response.status_code == 200
    assert response.json()["model_version"] == "random_forest_v1" == DEFAULT_MODEL_VERSION


def test_ml_models_still_works_after_adding_health_router(client):
    response = client.get("/ml/models")
    assert response.status_code == 200
    assert response.json()["models"][0]["model_version"] == "random_forest_v1"


def test_datasets_still_works_after_adding_health_router(client):
    response = client.get("/datasets")
    assert response.status_code == 200
    assert response.json()["datasets"][0]["dataset_version"] == "0.1.0"
