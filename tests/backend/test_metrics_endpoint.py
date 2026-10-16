"""Tests for GET /metrics/{session_id} (Phase 5 Step 8; Section 26).

Uses FastAPI's TestClient against the real `backend.app.main.app`.
Reuses Step 6B's real session store and the real canonical scenarios
(Step 6A) -- no fabricated data; every expected metric value is
cross-checked directly against the underlying
`simulation.stentguard_sim.results.SimulationResult.summary_metrics`
dict, never hand-typed.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sklearn.ensemble import RandomForestClassifier

import backend.app.api.metrics as metrics_router_module
from backend.app.main import app
from backend.app.services.inference import is_inference_service_loaded, reset_inference_service_cache
from backend.app.services.scenario_registry import reset_scenario_registry_cache
from backend.app.services.simulation_session import get_session_store, reset_session_store
from backend.app.services.simulation_stream import reset_stream_state

_REPO_ROOT = Path(__file__).resolve().parents[2]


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


def _start(client, scenario_id="severe") -> str:
    return client.post("/simulation/start", json={"scenario_id": scenario_id}).json()["session_id"]


METRIC_FIELDS = {
    "mean_flow",
    "peak_flow",
    "min_flow",
    "mean_pressure",
    "min_pressure",
    "max_pressure",
    "mean_velocity_baseline",
    "peak_velocity_baseline",
    "mean_velocity_stenosis",
    "peak_velocity_stenosis",
    "mean_pressure_drop",
    "max_pressure_drop",
    "mean_pressure_drop_baseline",
    "mean_pressure_drop_stenosis_extra",
    "stenosis_percentage",
}


# --------------------------------------------------------------------------
# Valid session.
# --------------------------------------------------------------------------


def test_metrics_returns_200_for_a_valid_session(client):
    session_id = _start(client)
    response = client.get(f"/metrics/{session_id}")
    assert response.status_code == 200


def test_metrics_response_has_exactly_the_expected_fields(client):
    session_id = _start(client)
    body = client.get(f"/metrics/{session_id}").json()
    assert set(body.keys()) == {
        "session_id",
        "scenario_id",
        "status",
        "resistance_total_pa_s_m3",
        "units",
        "reference",
        *METRIC_FIELDS,
    }


def test_metrics_identifies_the_session_and_scenario(client):
    session_id = _start(client, "moderate")
    body = client.get(f"/metrics/{session_id}").json()
    assert body["session_id"] == session_id
    assert body["scenario_id"] == "moderate"


def test_metrics_units_match_the_real_simulation_units_constant(client):
    from simulation.stentguard_sim.results import UNITS

    session_id = _start(client)
    body = client.get(f"/metrics/{session_id}").json()
    assert body["units"] == dict(UNITS)


# --------------------------------------------------------------------------
# Exact metric values against the underlying trajectory (not hand-typed).
# --------------------------------------------------------------------------


def test_metric_values_match_the_cached_simulation_result_exactly(client):
    session_id = _start(client, "severe")
    body = client.get(f"/metrics/{session_id}").json()

    store = get_session_store()
    session = store.get(session_id)
    expected = session.result.summary_metrics

    for field in METRIC_FIELDS:
        assert body[field] == pytest.approx(expected[field]), field


def test_resistance_total_matches_the_cached_result_parameters(client):
    session_id = _start(client, "severe")
    body = client.get(f"/metrics/{session_id}").json()

    store = get_session_store()
    session = store.get(session_id)
    assert body["resistance_total_pa_s_m3"] == pytest.approx(
        session.result.parameters.resistance_total_pa_s_m3
    )


@pytest.mark.parametrize("scenario_id", ["healthy", "mild", "moderate", "severe", "stented"])
def test_metrics_available_for_every_canonical_scenario(client, scenario_id):
    session_id = _start(client, scenario_id)
    response = client.get(f"/metrics/{session_id}")
    assert response.status_code == 200
    assert response.json()["scenario_id"] == scenario_id


def test_stented_scenario_metrics_use_the_residual_stenosis_percentage(client):
    from simulation.stentguard_sim.physics.stent import apply_stent

    from backend.app.services.scenario_registry import get_scenario_registry

    scenario = get_scenario_registry()["stented"]
    session_id = _start(client, "stented")
    body = client.get(f"/metrics/{session_id}").json()

    expected_residual = apply_stent(scenario.stenosis.severity_pct, scenario.stent.effectiveness)
    assert body["stenosis_percentage"] == pytest.approx(expected_residual)
    assert body["stenosis_percentage"] < scenario.stenosis.severity_pct


# --------------------------------------------------------------------------
# Unknown session.
# --------------------------------------------------------------------------


def test_metrics_for_unknown_session_returns_404(client):
    response = client.get("/metrics/does-not-exist")
    assert response.status_code == 404


def test_metrics_404_body_is_clean(client):
    response = client.get("/metrics/does-not-exist")
    assert "Traceback" not in response.text
    assert str(_REPO_ROOT) not in response.text


def test_metrics_path_traversal_attempt_returns_404(client, monkeypatch):
    def _forbidden(*args, **kwargs):
        raise AssertionError("must never touch the filesystem for a metrics request")

    monkeypatch.setattr(Path, "open", _forbidden)
    monkeypatch.setattr(Path, "read_text", _forbidden)
    response = client.get("/metrics/..%2F..%2Fetc%2Fpasswd")
    assert response.status_code == 404


# --------------------------------------------------------------------------
# Running vs. stopped vs. naturally-completed sessions.
# --------------------------------------------------------------------------


def test_metrics_available_while_running(client):
    session_id = _start(client)
    body = client.get(f"/metrics/{session_id}").json()
    assert body["status"] == "running"


def test_metrics_available_and_unchanged_after_explicit_stop(client):
    session_id = _start(client)
    before = client.get(f"/metrics/{session_id}").json()

    client.post(f"/simulation/{session_id}/stop")

    after = client.get(f"/metrics/{session_id}").json()
    assert after["status"] == "stopped"
    # every field except status must be identical -- the trajectory
    # never changes after the session was started.
    for field in METRIC_FIELDS:
        assert after[field] == before[field]
    assert after["resistance_total_pa_s_m3"] == before["resistance_total_pa_s_m3"]


def test_metrics_available_after_naturally_completed_session(client):
    # Drain a short WS stream to completion (Step 7 marks the session
    # "stopped" once the full trajectory has played) using a fast
    # synthetic scenario, then confirm metrics are still available.
    from backend.app.schemas.scenario import ScenarioConfig, StenosisConfig, StentConfig, VesselConfig
    from backend.app.services.scenario_registry import get_scenario_registry
    from starlette.websockets import WebSocketDisconnect

    fast = ScenarioConfig(
        id="fast-metrics-test",
        label="Fast metrics test scenario",
        vessel=VesselConfig(radius_mm=2.0, length_mm=40.0),
        stenosis=StenosisConfig(severity_pct=55.0, length_mm=6.0),
        stent=StentConfig(present=False),
        heart_rate_bpm=600.0,
        # Shorter than one 0.1 s cardiac cycle: the only kind of session
        # that still ends on its own now that streaming is continuous.
        duration_s=0.05,
    )
    get_scenario_registry()[fast.id] = fast

    session_id = _start(client, fast.id)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        try:
            while True:
                ws.receive_json()
        except WebSocketDisconnect:
            pass

    store = get_session_store()
    assert store.get(session_id).status.value == "stopped"

    response = client.get(f"/metrics/{session_id}")
    assert response.status_code == 200
    assert response.json()["status"] == "stopped"


# --------------------------------------------------------------------------
# Repeated calls: read-only, deterministic, no mutation.
# --------------------------------------------------------------------------


def test_repeated_calls_return_identical_results(client):
    session_id = _start(client)
    first = client.get(f"/metrics/{session_id}").json()
    second = client.get(f"/metrics/{session_id}").json()
    third = client.get(f"/metrics/{session_id}").json()
    assert first == second == third


def test_repeated_calls_do_not_mutate_the_session(client):
    session_id = _start(client)
    store = get_session_store()
    session_before = store.get(session_id)
    result_before = session_before.result

    for _ in range(5):
        client.get(f"/metrics/{session_id}")

    session_after = store.get(session_id)
    assert session_after.result is result_before
    assert session_after.status == session_before.status


# --------------------------------------------------------------------------
# No simulation rerun, no dataset regeneration, no model training/loading.
# --------------------------------------------------------------------------


def test_metrics_never_calls_fit(client, monkeypatch):
    def _forbidden_fit(self, *args, **kwargs):
        raise AssertionError("GET /metrics must never call .fit()")

    monkeypatch.setattr(RandomForestClassifier, "fit", _forbidden_fit)
    session_id = _start(client)
    response = client.get(f"/metrics/{session_id}")
    assert response.status_code == 200


def test_metrics_never_loads_the_ml_model(client, monkeypatch):
    import backend.app.services.inference as inference_module

    def _forbidden(*args, **kwargs):
        raise AssertionError("GET /metrics must never load the ML model")

    monkeypatch.setattr(inference_module, "load_inference_service", _forbidden)
    reset_inference_service_cache()  # the startup load is not part of this test
    session_id = _start(client)
    response = client.get(f"/metrics/{session_id}")
    assert response.status_code == 200
    assert not is_inference_service_loaded()


def test_metrics_never_calls_the_dataset_loader(client, monkeypatch):
    import ml.stentguard_ml.features.loader as loader_module

    def _forbidden(*args, **kwargs):
        raise AssertionError("GET /metrics must never read a dataset split")

    monkeypatch.setattr(loader_module, "load_medium_dataset", _forbidden)
    monkeypatch.setattr(loader_module, "load_ml_dataset", _forbidden)
    monkeypatch.setattr(loader_module, "build_ml_dataset", _forbidden)
    session_id = _start(client)
    response = client.get(f"/metrics/{session_id}")
    assert response.status_code == 200


def test_metrics_never_reruns_the_simulation(client, monkeypatch):
    import simulation.stentguard_sim.scenarios.presets as presets_module
    import simulation.stentguard_sim.solver as solver_module

    def _forbidden(*args, **kwargs):
        raise AssertionError("GET /metrics must never run a simulation")

    session_id = _start(client)  # simulate() runs here, before the patch

    monkeypatch.setattr(presets_module, "simulate_scenario", _forbidden)
    monkeypatch.setattr(presets_module, "simulate", _forbidden)
    monkeypatch.setattr(presets_module, "simulate_after_stent", _forbidden)
    monkeypatch.setattr(solver_module, "run_simulation", _forbidden)

    for _ in range(3):
        response = client.get(f"/metrics/{session_id}")
        assert response.status_code == 200


def test_metrics_router_never_binds_a_training_or_selection_symbol():
    forbidden = (
        "train_baseline",
        "train_random_forest",
        "train_gradient_boosting",
        "select_best_candidate",
        "refit_winner_on_train_and_val",
        "build_and_save_final_model",
        "generate_dataset",
        "write_dataset",
        "load_medium_dataset",
        "load_ml_dataset",
        "build_ml_dataset",
    )
    for name in forbidden:
        assert not hasattr(metrics_router_module, name)


def test_metrics_router_never_imports_run_simulation_directly():
    assert not hasattr(metrics_router_module, "run_simulation")
    assert not hasattr(metrics_router_module, "simulate")
    assert not hasattr(metrics_router_module, "simulate_after_stent")


# --------------------------------------------------------------------------
# No filesystem paths/secrets leaked.
# --------------------------------------------------------------------------


def test_metrics_response_does_not_expose_filesystem_paths(client):
    session_id = _start(client)
    response_text = client.get(f"/metrics/{session_id}").text
    assert str(_REPO_ROOT) not in response_text
    assert ".joblib" not in response_text
    assert "Traceback" not in response_text


# --------------------------------------------------------------------------
# Artifact immutability.
# --------------------------------------------------------------------------


def test_metrics_does_not_mutate_any_artifact(client):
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

    session_id = _start(client)
    for _ in range(5):
        client.get(f"/metrics/{session_id}")
    client.post(f"/simulation/{session_id}/stop")
    client.get(f"/metrics/{session_id}")

    for p, digest_before in before.items():
        assert _sha256_of(p) == digest_before, f"{p} was modified"


def test_metrics_does_not_mutate_scenario_files(client):
    from backend.app.services.scenario_registry import SCENARIOS_DIR

    before = {p: _sha256_of(p) for p in SCENARIOS_DIR.glob("*.yaml")}
    session_id = _start(client)
    client.get(f"/metrics/{session_id}")
    after = {p: _sha256_of(p) for p in SCENARIOS_DIR.glob("*.yaml")}
    assert before == after


# --------------------------------------------------------------------------
# OpenAPI contract (actually fetched).
# --------------------------------------------------------------------------


def test_openapi_contains_get_metrics_with_path_parameter(client):
    openapi = client.get("/openapi.json").json()
    assert "/metrics/{session_id}" in openapi["paths"]
    operation = openapi["paths"]["/metrics/{session_id}"]["get"]
    parameters = operation.get("parameters", [])
    assert any(p["name"] == "session_id" and p["in"] == "path" for p in parameters)


def test_openapi_documents_the_session_metrics_schema(client):
    openapi = client.get("/openapi.json").json()
    schemas = openapi["components"]["schemas"]
    assert "SessionMetrics" in schemas
    props = schemas["SessionMetrics"]["properties"]
    assert set(props) >= {"mean_flow", "peak_flow", "resistance_total_pa_s_m3", "units"}


def test_openapi_summary_and_description_present(client):
    openapi = client.get("/openapi.json").json()
    operation = openapi["paths"]["/metrics/{session_id}"]["get"]
    assert operation["summary"]
    assert operation["description"]


def test_openapi_documents_404_for_metrics(client):
    openapi = client.get("/openapi.json").json()
    operation = openapi["paths"]["/metrics/{session_id}"]["get"]
    assert "404" in operation["responses"]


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
        "/metrics/{session_id}",
    ):
        assert path in openapi["paths"], f"{path} missing from OpenAPI"


# --------------------------------------------------------------------------
# Existing endpoints unaffected.
# --------------------------------------------------------------------------


def test_other_endpoints_still_work(client):
    from ml.stentguard_ml.features.loader import MODEL_FEATURE_COLUMNS

    assert client.post(
        "/ml/predict", json={name: 1.0 for name in MODEL_FEATURE_COLUMNS}
    ).status_code == 200
    assert client.get("/ml/models").status_code == 200
    assert client.get("/datasets").status_code == 200
    assert client.get("/health").status_code == 200
    assert client.get("/scenarios").status_code == 200


# --------------------------------------------------------------------------
# Monitoring redesign: the healthy reference's summary rides along.
# --------------------------------------------------------------------------


def test_metrics_carry_the_healthy_reference_summary_from_the_cached_reference_run(client):
    session_id = _start(client, "severe")
    body = client.get(f"/metrics/{session_id}").json()

    session = get_session_store().get(session_id)
    reference = body["reference"]
    assert reference is not None
    assert reference["scenario_id"] == "severe--healthy-reference"
    assert reference["reference"] is None
    expected = session.reference_result.summary_metrics
    for field in METRIC_FIELDS:
        assert reference[field] == pytest.approx(expected[field]), field
    assert reference["stenosis_percentage"] == pytest.approx(0.0)
    assert reference["resistance_total_pa_s_m3"] < body["resistance_total_pa_s_m3"]
    # Flow is the model's imposed input, so it is identical; pressure drop is not.
    assert reference["mean_flow"] == pytest.approx(body["mean_flow"])
    assert reference["mean_pressure_drop"] < body["mean_pressure_drop"]
