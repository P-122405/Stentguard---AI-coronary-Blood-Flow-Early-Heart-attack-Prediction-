"""Tests for POST /simulation/start and POST /simulation/{id}/stop
(Phase 5 Step 6B; Section 26).

Uses FastAPI's TestClient against the real `backend.app.main.app`,
including the app's `lifespan` context. The underlying scenarios are
the real, already-created `config/scenarios/*.yaml` files (Step 6A);
the underlying model/dataset artifacts are read-only throughout.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sklearn.ensemble import RandomForestClassifier

import backend.app.api.simulation as simulation_router_module
import backend.app.services.simulation_session as session_module
from backend.app.main import app
from backend.app.services.inference import is_inference_service_loaded, reset_inference_service_cache
from backend.app.services.scenario_registry import SCENARIOS_DIR, reset_scenario_registry_cache
from backend.app.services.simulation_session import get_session_store, reset_session_store

_REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _clear_caches():
    reset_scenario_registry_cache()
    reset_session_store()
    reset_inference_service_cache()
    yield
    reset_scenario_registry_cache()
    reset_session_store()
    reset_inference_service_cache()


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def _sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _start(client, scenario_id: str = "severe"):
    return client.post("/simulation/start", json={"scenario_id": scenario_id})


# --------------------------------------------------------------------------
# POST /simulation/start
# --------------------------------------------------------------------------


def test_start_returns_200(client):
    response = _start(client)
    assert response.status_code == 200


def test_start_response_has_exactly_the_expected_fields(client):
    body = _start(client).json()
    assert set(body.keys()) == {"session_id", "scenario_id", "status", "ws_url"}


def test_start_response_status_is_running(client):
    body = _start(client).json()
    assert body["status"] == "running"


def test_start_response_scenario_id_matches_request(client):
    body = _start(client, "moderate").json()
    assert body["scenario_id"] == "moderate"


def test_start_response_ws_url_references_the_session(client):
    body = _start(client).json()
    assert body["ws_url"] == f"/simulation/{body['session_id']}/stream"


@pytest.mark.parametrize("scenario_id", ["healthy", "mild", "moderate", "severe", "stented"])
def test_start_succeeds_for_every_canonical_scenario(client, scenario_id):
    response = _start(client, scenario_id)
    assert response.status_code == 200
    assert response.json()["scenario_id"] == scenario_id


def test_start_with_unknown_scenario_id_returns_404(client):
    response = _start(client, "not-a-real-scenario")
    assert response.status_code == 404


def test_start_session_ids_are_unique_across_calls(client):
    first = _start(client).json()["session_id"]
    second = _start(client).json()["session_id"]
    assert first != second


def test_start_requires_scenario_id_field(client):
    response = client.post("/simulation/start", json={})
    assert response.status_code == 422


def test_start_rejects_unknown_request_fields(client):
    response = client.post("/simulation/start", json={"scenario_id": "severe", "extra": 1})
    assert response.status_code == 422


def test_start_rejects_malformed_json(client):
    response = client.post(
        "/simulation/start", content=b"{not valid json", headers={"content-type": "application/json"}
    )
    assert response.status_code == 422


# --------------------------------------------------------------------------
# POST /simulation/{id}/stop
# --------------------------------------------------------------------------


def test_stop_returns_200_for_a_running_session(client):
    session_id = _start(client).json()["session_id"]
    response = client.post(f"/simulation/{session_id}/stop")
    assert response.status_code == 200


def test_stop_response_status_is_stopped(client):
    session_id = _start(client).json()["session_id"]
    body = client.post(f"/simulation/{session_id}/stop").json()
    assert body == {"session_id": session_id, "status": "stopped"}


def test_stop_is_safe_to_call_repeatedly(client):
    session_id = _start(client).json()["session_id"]
    first = client.post(f"/simulation/{session_id}/stop")
    second = client.post(f"/simulation/{session_id}/stop")
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == second.json()


def test_stop_unknown_session_id_returns_404(client):
    response = client.post("/simulation/does-not-exist/stop")
    assert response.status_code == 404


def test_stop_error_body_is_clean(client):
    response = client.post("/simulation/does-not-exist/stop")
    assert "Traceback" not in response.text
    assert str(_REPO_ROOT) not in response.text


def test_stopping_one_session_does_not_affect_another(client):
    session_a = _start(client, "severe").json()["session_id"]
    session_b = _start(client, "mild").json()["session_id"]
    client.post(f"/simulation/{session_a}/stop")

    store = get_session_store()
    assert store.get(session_a).status.value == "stopped"
    assert store.get(session_b).status.value == "running"


# --------------------------------------------------------------------------
# Safeguards: no training, no dataset regeneration, no arbitrary model
# selection, no arbitrary filesystem access, no test-set evaluation.
# --------------------------------------------------------------------------


def test_simulation_endpoints_never_call_fit(client, monkeypatch):
    def _forbidden_fit(self, *args, **kwargs):
        raise AssertionError("simulation endpoints must never call .fit()")

    monkeypatch.setattr(RandomForestClassifier, "fit", _forbidden_fit)
    session_id = _start(client).json()["session_id"]
    client.post(f"/simulation/{session_id}/stop")


def test_simulation_router_never_binds_a_training_or_selection_symbol():
    forbidden = (
        "train_baseline",
        "train_random_forest",
        "train_gradient_boosting",
        "select_best_candidate",
        "refit_winner_on_train_and_val",
        "build_and_save_final_model",
    )
    for module in (simulation_router_module, session_module):
        for name in forbidden:
            assert not hasattr(module, name)


def test_simulation_router_never_binds_a_dataset_generation_symbol():
    forbidden = (
        "generate_dataset",
        "write_dataset",
        "load_medium_dataset",
        "load_ml_dataset",
        "build_ml_dataset",
    )
    for module in (simulation_router_module, session_module):
        for name in forbidden:
            assert not hasattr(module, name)


def test_simulation_endpoints_never_call_the_ml_persistence_layer(client, monkeypatch):
    import ml.stentguard_ml.persistence as persistence_module

    def _forbidden(*args, **kwargs):
        raise AssertionError("simulation session endpoints must never touch the ML model")

    monkeypatch.setattr(persistence_module, "load_model", _forbidden)
    reset_inference_service_cache()  # the startup load is not part of this test
    session_id = _start(client).json()["session_id"]
    client.post(f"/simulation/{session_id}/stop")
    assert not is_inference_service_loaded()


def test_start_cannot_be_used_to_select_an_arbitrary_model_version(client):
    # scenario_id has no relationship to ML model_version selection --
    # no field on the request reaches model-loading code at all.
    response = _start(client, "random_forest_v1")
    assert response.status_code == 404  # not a registered scenario id


def test_stop_session_id_cannot_be_used_for_path_traversal(client, monkeypatch):
    def _forbidden(*args, **kwargs):
        raise AssertionError("must never touch the filesystem for a stop request")

    monkeypatch.setattr(Path, "open", _forbidden)
    monkeypatch.setattr(Path, "read_text", _forbidden)
    response = client.post("/simulation/..%2F..%2Fetc%2Fpasswd/stop")
    assert response.status_code == 404


def test_simulation_endpoints_do_not_mutate_scenario_files(client):
    before = {p: _sha256_of(p) for p in SCENARIOS_DIR.glob("*.yaml")}

    session_id = _start(client).json()["session_id"]
    client.post(f"/simulation/{session_id}/stop")

    after = {p: _sha256_of(p) for p in SCENARIOS_DIR.glob("*.yaml")}
    assert before == after


def test_simulation_endpoints_do_not_touch_ml_or_dataset_artifacts(client):
    from ml.stentguard_ml.features.loader import DEFAULT_FEATURES_PARQUET, DEFAULT_METADATA_JSON

    paths = [
        _REPO_ROOT / "models" / "random_forest_v1" / "model.joblib",
        _REPO_ROOT / "models" / "random_forest_v1" / "manifest.json",
        _REPO_ROOT / "experiments" / "exp_0.1.0_random_forest_v1" / "manifest.json",
        _REPO_ROOT / "experiments" / "exp_0.1.0_random_forest_v1" / "metrics.json",
        _REPO_ROOT / "experiments" / "exp_0.1.0_medium_seed20260823" / "manifest.json",
        DEFAULT_FEATURES_PARQUET,
        DEFAULT_METADATA_JSON,
    ]
    before = {p: _sha256_of(p) for p in paths}

    session_id = _start(client, "stented").json()["session_id"]
    client.post(f"/simulation/{session_id}/stop")

    for p, digest_before in before.items():
        assert _sha256_of(p) == digest_before, f"{p} was modified"


def test_health_unaffected_by_simulation_session_activity(client):
    reset_inference_service_cache()  # the startup load is not part of this test
    _start(client)
    _start(client, "stented")
    assert not is_inference_service_loaded()
    assert client.get("/health").json()["model_service_loaded"] is False


# --------------------------------------------------------------------------
# OpenAPI verification (actually fetched).
# --------------------------------------------------------------------------


def test_openapi_contains_post_simulation_start(client):
    openapi = client.get("/openapi.json").json()
    assert "/simulation/start" in openapi["paths"]
    assert "post" in openapi["paths"]["/simulation/start"]


def test_openapi_contains_post_simulation_stop_with_path_parameter(client):
    openapi = client.get("/openapi.json").json()
    assert "/simulation/{session_id}/stop" in openapi["paths"]
    operation = openapi["paths"]["/simulation/{session_id}/stop"]["post"]
    parameters = operation.get("parameters", [])
    assert any(p["name"] == "session_id" and p["in"] == "path" for p in parameters)


def test_openapi_documents_simulation_schemas(client):
    openapi = client.get("/openapi.json").json()
    schemas = openapi["components"]["schemas"]
    assert "SimulationStartRequest" in schemas
    assert "SimulationStartResponse" in schemas
    assert "SimulationStopResponse" in schemas


def test_openapi_summary_and_description_present(client):
    openapi = client.get("/openapi.json").json()
    start_op = openapi["paths"]["/simulation/start"]["post"]
    stop_op = openapi["paths"]["/simulation/{session_id}/stop"]["post"]
    assert start_op["summary"]
    assert start_op["description"]
    assert stop_op["summary"]
    assert stop_op["description"]


def test_openapi_still_contains_all_previously_implemented_endpoints(client):
    openapi = client.get("/openapi.json").json()
    for path in (
        "/ml/predict",
        "/ml/models",
        "/datasets",
        "/health",
        "/scenarios",
        "/scenarios/{scenario_id}",
        "/simulation/start",
        "/simulation/{session_id}/stop",
    ):
        assert path in openapi["paths"], f"{path} missing from OpenAPI"


# --------------------------------------------------------------------------
# Existing endpoints unaffected.
# --------------------------------------------------------------------------


def test_ml_predict_still_works(client):
    from ml.stentguard_ml.features.loader import MODEL_FEATURE_COLUMNS

    payload = {name: 1.0 for name in MODEL_FEATURE_COLUMNS}
    response = client.post("/ml/predict", json=payload)
    assert response.status_code == 200


def test_scenarios_still_works(client):
    assert client.get("/scenarios").status_code == 200
    assert client.get("/scenarios/severe").status_code == 200


def test_datasets_and_health_still_work(client):
    assert client.get("/datasets").status_code == 200
    assert client.get("/health").status_code == 200
