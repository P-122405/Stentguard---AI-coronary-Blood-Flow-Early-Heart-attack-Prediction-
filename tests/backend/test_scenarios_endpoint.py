"""Tests for GET /scenarios and GET /scenarios/{id} (Phase 5 Step 6A;
Section 26).

Uses FastAPI's TestClient against the real `backend.app.main.app`,
including the app's `lifespan` context (so startup-time scenario
validation actually runs, matching production behavior) where that
distinction matters. The underlying data is the real, already-created
`config/scenarios/*.yaml` files, read-only.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sklearn.ensemble import RandomForestClassifier

import backend.app.api.scenarios as scenarios_router_module
import backend.app.services.scenario_registry as registry_module
from backend.app.main import app, lifespan
from backend.app.services.inference import is_inference_service_loaded, reset_inference_service_cache
from backend.app.services.scenario_registry import (
    SCENARIOS_DIR,
    ScenarioRegistryError,
    reset_scenario_registry_cache,
)
from ml.stentguard_ml.features.loader import MODEL_FEATURE_COLUMNS

_REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _clear_caches():
    reset_scenario_registry_cache()
    reset_inference_service_cache()
    yield
    reset_scenario_registry_cache()
    reset_inference_service_cache()


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def _sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------------------
# GET /scenarios
# --------------------------------------------------------------------------


def test_list_scenarios_returns_200(client):
    response = client.get("/scenarios")
    assert response.status_code == 200


def test_list_scenarios_returns_all_five_canonical_scenarios(client):
    body = client.get("/scenarios").json()
    ids = {entry["id"] for entry in body["scenarios"]}
    assert ids == {"healthy", "mild", "moderate", "severe", "stented"}


def test_list_scenarios_entries_have_exactly_the_summary_fields(client):
    body = client.get("/scenarios").json()
    for entry in body["scenarios"]:
        assert set(entry.keys()) == {"id", "label", "tags"}


def test_list_scenarios_ordering_is_deterministic(client):
    first = client.get("/scenarios").json()
    second = client.get("/scenarios").json()
    assert [s["id"] for s in first["scenarios"]] == [s["id"] for s in second["scenarios"]]
    assert first == second


# --------------------------------------------------------------------------
# GET /scenarios/{id}
# --------------------------------------------------------------------------


@pytest.mark.parametrize("scenario_id", ["healthy", "mild", "moderate", "severe", "stented"])
def test_get_scenario_returns_200_for_each_canonical_scenario(client, scenario_id):
    response = client.get(f"/scenarios/{scenario_id}")
    assert response.status_code == 200
    assert response.json()["id"] == scenario_id


def test_get_scenario_returns_the_complete_config(client):
    body = client.get("/scenarios/severe").json()
    assert set(body.keys()) == {
        "id",
        "label",
        "vessel",
        "stenosis",
        "stent",
        "heart_rate_bpm",
        "duration_s",
        "tags",
    }
    assert body["vessel"]["radius_mm"] == 2.0
    assert body["stenosis"]["severity_pct"] == 80.0
    assert body["stent"]["present"] is False


def test_get_stented_scenario_has_stent_details(client):
    body = client.get("/scenarios/stented").json()
    assert body["stent"]["present"] is True
    assert body["stent"]["effectiveness"] == 0.85


# --------------------------------------------------------------------------
# Nonexistent scenario -> appropriate 4xx.
# --------------------------------------------------------------------------


def test_nonexistent_scenario_returns_404(client):
    response = client.get("/scenarios/does-not-exist")
    assert response.status_code == 404


def test_nonexistent_scenario_error_body_is_clean(client):
    response = client.get("/scenarios/does-not-exist")
    assert "Traceback" not in response.text
    assert str(_REPO_ROOT) not in response.text


# --------------------------------------------------------------------------
# Path traversal / arbitrary filesystem access attempts.
# --------------------------------------------------------------------------


def test_path_traversal_with_encoded_slashes_never_reaches_the_filesystem(client, monkeypatch):
    def _forbidden(*args, **kwargs):
        raise AssertionError("must never touch the filesystem for a scenario request")

    monkeypatch.setattr(Path, "open", _forbidden)
    response = client.get("/scenarios/..%2F..%2Fetc%2Fpasswd")
    assert response.status_code == 404


def test_path_traversal_single_segment_dotdot_never_returns_scenario_data(client):
    # The HTTP client (and a browser) resolves "/scenarios/.." to "/" before the
    # request reaches the server. "/" is now the dashboard, so the answer is the
    # page, not a 404 and not scenario data.
    response = client.get("/scenarios/..")
    assert response.status_code in (200, 404)
    assert "severity_pct" not in response.text


def test_scenario_id_containing_slashes_cannot_select_a_real_file(client, monkeypatch):
    def _forbidden(*args, **kwargs):
        raise AssertionError("must never touch the filesystem for a scenario request")

    monkeypatch.setattr(Path, "read_text", _forbidden)
    response = client.get("/scenarios/%2e%2e%2fconfig%2fscenarios%2fhealthy.yaml")
    assert response.status_code == 404


def test_get_scenario_never_opens_any_file(client, monkeypatch):
    # {scenario_id} is a pure dict-key lookup into the already-loaded
    # registry -- proves zero filesystem access happens per-request,
    # for both a hit and a miss.
    def _forbidden(*args, **kwargs):
        raise AssertionError("GET /scenarios/{id} must never touch the filesystem")

    monkeypatch.setattr(Path, "read_text", _forbidden)
    monkeypatch.setattr(Path, "open", _forbidden)

    hit = client.get("/scenarios/healthy")
    assert hit.status_code == 200
    miss = client.get("/scenarios/nonexistent")
    assert miss.status_code == 404


def test_list_scenarios_never_opens_any_file(client, monkeypatch):
    def _forbidden(*args, **kwargs):
        raise AssertionError("GET /scenarios must never touch the filesystem")

    monkeypatch.setattr(Path, "read_text", _forbidden)
    monkeypatch.setattr(Path, "open", _forbidden)

    response = client.get("/scenarios")
    assert response.status_code == 200


# --------------------------------------------------------------------------
# Safeguards: cannot train, regenerate a dataset, select an arbitrary
# model, or execute a simulation.
# --------------------------------------------------------------------------


def test_scenario_endpoints_never_call_fit(client, monkeypatch):
    def _forbidden_fit(self, *args, **kwargs):
        raise AssertionError("scenario endpoints must never call .fit()")

    monkeypatch.setattr(RandomForestClassifier, "fit", _forbidden_fit)
    assert client.get("/scenarios").status_code == 200
    assert client.get("/scenarios/healthy").status_code == 200


def test_scenario_router_never_binds_a_training_or_selection_symbol():
    forbidden = (
        "train_baseline",
        "train_random_forest",
        "train_gradient_boosting",
        "select_best_candidate",
        "refit_winner_on_train_and_val",
        "build_and_save_final_model",
    )
    for name in forbidden:
        assert not hasattr(scenarios_router_module, name)


def test_scenario_router_never_binds_a_dataset_generation_symbol():
    forbidden = (
        "generate_dataset",
        "write_dataset",
        "load_medium_dataset",
        "load_ml_dataset",
        "build_ml_dataset",
    )
    for name in forbidden:
        assert not hasattr(scenarios_router_module, name)
    for name in forbidden:
        assert not hasattr(registry_module, name)


def test_scenario_router_never_binds_a_simulate_function():
    forbidden = ("simulate_scenario", "simulate", "run_simulation", "simulate_after_stent")
    for name in forbidden:
        assert not hasattr(scenarios_router_module, name)
        assert not hasattr(registry_module, name)


def test_scenario_endpoints_never_execute_a_simulation(client, monkeypatch):
    import simulation.stentguard_sim.scenarios.presets as presets_module
    import simulation.stentguard_sim.solver as solver_module

    def _forbidden(*args, **kwargs):
        raise AssertionError("scenario endpoints must never run a simulation")

    monkeypatch.setattr(presets_module, "simulate_scenario", _forbidden)
    monkeypatch.setattr(solver_module, "run_simulation", _forbidden)

    assert client.get("/scenarios").status_code == 200
    assert client.get("/scenarios/stented").status_code == 200


def test_scenario_endpoints_cannot_be_used_to_select_an_arbitrary_model_version(client):
    # {scenario_id} has no relationship to ml model_version selection --
    # there is no query/path parameter on any scenario route that
    # reaches the model-loading code at all.
    response = client.get("/scenarios/random_forest_v1")
    assert response.status_code == 404  # not a registered scenario id


def test_scenario_endpoints_do_not_mutate_any_scenario_file(client):
    before = {path: _sha256_of(path) for path in SCENARIOS_DIR.glob("*.yaml")}

    client.get("/scenarios")
    for scenario_id in ("healthy", "mild", "moderate", "severe", "stented"):
        client.get(f"/scenarios/{scenario_id}")
    client.get("/scenarios/does-not-exist")

    after = {path: _sha256_of(path) for path in SCENARIOS_DIR.glob("*.yaml")}
    assert before == after


def test_scenario_endpoints_do_not_touch_the_ml_model_or_dataset(client):
    model_path = _REPO_ROOT / "models" / "random_forest_v1" / "model.joblib"
    manifest_path = _REPO_ROOT / "models" / "random_forest_v1" / "manifest.json"
    exp_manifest = _REPO_ROOT / "experiments" / "exp_0.1.0_random_forest_v1" / "manifest.json"
    exp_metrics = _REPO_ROOT / "experiments" / "exp_0.1.0_random_forest_v1" / "metrics.json"
    dataset_exp_manifest = _REPO_ROOT / "experiments" / "exp_0.1.0_medium_seed20260823" / "manifest.json"
    from ml.stentguard_ml.features.loader import DEFAULT_FEATURES_PARQUET, DEFAULT_METADATA_JSON

    paths = [
        model_path,
        manifest_path,
        exp_manifest,
        exp_metrics,
        dataset_exp_manifest,
        DEFAULT_FEATURES_PARQUET,
        DEFAULT_METADATA_JSON,
    ]
    before = {p: _sha256_of(p) for p in paths}

    client.get("/scenarios")
    client.get("/scenarios/severe")

    for p, digest_before in before.items():
        assert _sha256_of(p) == digest_before, f"{p} was modified"


# --------------------------------------------------------------------------
# Startup / lifespan behavior.
# --------------------------------------------------------------------------


def test_lifespan_validates_the_real_scenario_registry_successfully():
    with TestClient(app):
        pass  # must not raise -- the real config/scenarios/ is valid


def test_health_reports_the_model_loaded_at_startup_after_scenario_validation(client):
    # The lifespan hook validates scenarios, then loads the frozen model once.
    assert is_inference_service_loaded()
    body = client.get("/health").json()
    assert body["model_service_loaded"] is True
    assert body["model_error"] is None


def test_malformed_scenario_fails_application_startup(tmp_path, monkeypatch):
    # Plain asyncio.run() rather than @pytest.mark.asyncio: pytest-asyncio
    # is declared as a dev dependency but not installed in this
    # environment (see the Step 6A report's dependency section), and
    # this test doesn't need the plugin -- lifespan is just an async
    # context manager, drivable directly.
    import asyncio

    (tmp_path / "broken.yaml").write_text("id: [not valid: yaml")
    monkeypatch.setattr(registry_module, "SCENARIOS_DIR", tmp_path)

    broken_app = FastAPI(lifespan=lifespan)

    async def _start_and_stop() -> None:
        async with lifespan(broken_app):
            pass

    with pytest.raises(ScenarioRegistryError):
        asyncio.run(_start_and_stop())


def test_valid_registry_does_not_prevent_startup(tmp_path, monkeypatch):
    import yaml as _yaml

    (tmp_path / "ok.yaml").write_text(
        _yaml.safe_dump(
            {
                "id": "ok",
                "label": "OK",
                "vessel": {"radius_mm": 2.0, "length_mm": 40.0},
                "stenosis": {"severity_pct": 10.0, "length_mm": 6.0},
                "stent": {"present": False},
                "heart_rate_bpm": 75.0,
                "duration_s": 10.0,
            }
        )
    )
    monkeypatch.setattr(registry_module, "SCENARIOS_DIR", tmp_path)
    registry = registry_module.get_scenario_registry()
    assert set(registry) == {"ok"}


# --------------------------------------------------------------------------
# OpenAPI verification (actually fetched, not just source inspection).
# --------------------------------------------------------------------------


def test_openapi_contains_get_scenarios(client):
    openapi = client.get("/openapi.json").json()
    assert "/scenarios" in openapi["paths"]
    assert "get" in openapi["paths"]["/scenarios"]


def test_openapi_contains_get_scenarios_by_id_with_path_parameter(client):
    openapi = client.get("/openapi.json").json()
    assert "/scenarios/{scenario_id}" in openapi["paths"]
    operation = openapi["paths"]["/scenarios/{scenario_id}"]["get"]
    parameters = operation.get("parameters", [])
    assert any(p["name"] == "scenario_id" and p["in"] == "path" for p in parameters)


def test_openapi_documents_response_schemas(client):
    openapi = client.get("/openapi.json").json()
    schemas = openapi["components"]["schemas"]
    assert "ScenarioListResponse" in schemas
    assert "ScenarioSummary" in schemas
    assert "ScenarioConfig" in schemas
    assert "VesselConfig" in schemas
    assert "StenosisConfig" in schemas
    assert "StentConfig" in schemas


def test_openapi_summary_and_description_present_for_both_routes(client):
    openapi = client.get("/openapi.json").json()
    list_op = openapi["paths"]["/scenarios"]["get"]
    detail_op = openapi["paths"]["/scenarios/{scenario_id}"]["get"]
    assert list_op["summary"]
    assert list_op["description"]
    assert detail_op["summary"]
    assert detail_op["description"]


def test_openapi_documents_404_for_scenario_detail(client):
    openapi = client.get("/openapi.json").json()
    detail_op = openapi["paths"]["/scenarios/{scenario_id}"]["get"]
    assert "404" in detail_op["responses"]


def test_openapi_still_contains_all_previously_implemented_endpoints(client):
    openapi = client.get("/openapi.json").json()
    for path in ("/ml/predict", "/ml/models", "/datasets", "/health", "/scenarios", "/scenarios/{scenario_id}"):
        assert path in openapi["paths"], f"{path} missing from OpenAPI"


# --------------------------------------------------------------------------
# Existing endpoints unaffected by adding the scenarios router.
# --------------------------------------------------------------------------


def test_ml_predict_still_works(client):
    payload = {name: 1.0 for name in MODEL_FEATURE_COLUMNS}
    response = client.post("/ml/predict", json=payload)
    assert response.status_code == 200
    assert response.json()["model_version"] == "random_forest_v1"


def test_ml_models_still_works(client):
    response = client.get("/ml/models")
    assert response.status_code == 200


def test_datasets_still_works(client):
    response = client.get("/datasets")
    assert response.status_code == 200


def test_health_still_works(client):
    response = client.get("/health")
    assert response.status_code == 200
