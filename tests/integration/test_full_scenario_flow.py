"""Cross-cutting integration tests (Phase 7 Step 1; Section 35:
"Integration | pytest | Full scenario run through the real API, not
mocks"). This package has been reserved, empty, since the Phase 1
scaffold -- its own module docstring already says "Populated starting
Phase 10-11" (the architecture document's own phase numbers for
"Integration" and "E2E testing"; our project's Phase 5 = its Phase 7
"Backend API", our Phase 6 = its Phases 8-9 "WebSocket streaming" +
"Frontend dashboard", so our Phase 7 lands exactly on its Phase 10).

Distinct from `tests/backend/`'s per-router contract tests (Section
35's own separate "Backend API" row: "Contract tests, WebSocket
message shape") -- those verify one endpoint's shape/behavior in
isolation. These verify one continuous user journey spanning every
router together (health, scenario discovery, session start, live
WebSocket streaming with the real frozen model's `ml_prediction`,
derived metrics, session stop), exactly as a real frontend client
would traverse them, with zero mocking anywhere: the real simulation
engine, the real frozen Phase 4 model, and the real in-process FastAPI
app throughout. No new production code exists to support this file --
every endpoint it calls already exists and is already individually
tested; this file's job is only to prove the seams between them hold.

Reuses `tests/backend/test_simulation_stream.py`'s own established
"fast scenario" technique (a short, high-heart-rate scenario injected
directly into the real in-memory registry, never written to
`config/scenarios/*.yaml`) purely so this suite doesn't have to wait
out full 10-second real-scenario durations -- not a second, competing
testing convention.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.app.main import app
from backend.app.schemas.scenario import ScenarioConfig, StenosisConfig, StentConfig, VesselConfig
from backend.app.services.inference import reset_inference_service_cache
from backend.app.services.scenario_registry import get_scenario_registry, reset_scenario_registry_cache
from backend.app.services.simulation_session import reset_session_store
from backend.app.services.simulation_stream import reset_stream_state

_REPO_ROOT = Path(__file__).resolve().parents[2]

FAST_SCENARIO_ID = "fast-integration-scenario"

# The frozen artifacts this project has committed to preserving byte-
# identical since Phase 3/4 (see e.g. tests/ml/test_train_baseline_cli.py's
# own canonical-artifact-hash convention, reused here rather than
# reinvented) -- an integration flow through the real API has no
# legitimate reason to touch any of them.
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


@pytest.fixture()
def fast_scenario(client) -> ScenarioConfig:
    """Same technique as tests/backend/test_simulation_stream.py's own
    `fast_scenario` fixture: a short, high-heart-rate scenario injected
    directly into the real registry -- test-only, never written to
    config/scenarios/*.yaml, never presented as a real canonical
    scenario."""
    config = ScenarioConfig(
        id=FAST_SCENARIO_ID,
        label="Fast integration-test scenario",
        vessel=VesselConfig(radius_mm=2.0, length_mm=40.0),
        stenosis=StenosisConfig(severity_pct=55.0, length_mm=6.0),
        stent=StentConfig(present=False),
        heart_rate_bpm=600.0,
        duration_s=1.0,
    )
    registry = get_scenario_registry()
    registry[config.id] = config
    return config


def _sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snapshot_frozen_artifacts() -> dict[Path, str]:
    return {path: _sha256_of(path) for path in FROZEN_ARTIFACTS if path.exists()}


def _start(client, scenario_id: str = FAST_SCENARIO_ID) -> str:
    return client.post("/simulation/start", json={"scenario_id": scenario_id}).json()["session_id"]


# --------------------------------------------------------------------------
# The full real user journey, one continuous flow, no mocks.
# --------------------------------------------------------------------------


def test_health_is_ok_and_reports_the_model_loaded_at_startup(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "model_service_loaded": True, "model_error": None}


def test_full_scenario_flow_start_stream_metrics_stop(client, fast_scenario):
    """List scenarios -> fetch one scenario's full config -> start a
    session -> stream real frames (including the real frozen model's
    `ml_prediction` once warmup completes) -> fetch derived metrics ->
    stop the session -- cross-checking that data stays consistent
    across every hop, and that nothing frozen was touched along the way.
    """
    artifacts_before = _snapshot_frozen_artifacts()

    scenarios = client.get("/scenarios").json()["scenarios"]
    assert any(s["id"] == FAST_SCENARIO_ID for s in scenarios)

    detail = client.get(f"/scenarios/{FAST_SCENARIO_ID}").json()
    assert detail["stent"]["present"] is False
    assert detail["vessel"]["radius_mm"] == 2.0

    start_response = client.post("/simulation/start", json={"scenario_id": FAST_SCENARIO_ID})
    assert start_response.status_code == 200
    start_body = start_response.json()
    session_id = start_body["session_id"]
    assert start_body["status"] == "running"
    assert start_body["ws_url"] == f"/simulation/{session_id}/stream"

    observed_ml_prediction = None
    with client.websocket_connect(start_body["ws_url"]) as ws:
        first_frame = ws.receive_json()
        assert first_frame["geometry"]["baseline_radius_mm"] == detail["vessel"]["radius_mm"]
        for _ in range(40):
            frame = ws.receive_json()
            if frame["ml_prediction"] is not None:
                observed_ml_prediction = frame["ml_prediction"]
                break
        ws.send_json({"action": "stop"})

    assert observed_ml_prediction is not None, "ml_prediction never appeared during the real stream"
    assert observed_ml_prediction["flow_state"] in {"healthy", "mild", "moderate", "severe"}
    assert 0.0 <= observed_ml_prediction["confidence"] <= 1.0
    # Phase 10 Step 2 (Section 6/38): the non-clinical disclaimer must
    # reach a real, non-mocked WS client as part of this same journey --
    # exact-wording/cross-surface equality is already covered by
    # tests/backend/test_simulation_stream.py's own dedicated tests.
    assert observed_ml_prediction["disclaimer"]

    models = client.get("/ml/models").json()["models"]
    assert len(models) == 1
    assert observed_ml_prediction["flow_state"] in models[0]["class_labels"]

    metrics_response = client.get(f"/metrics/{session_id}")
    assert metrics_response.status_code == 200
    metrics = metrics_response.json()
    assert metrics["session_id"] == session_id
    assert metrics["status"] == "stopped"  # the WS "stop" control already ended the session
    assert metrics["min_pressure"] <= metrics["mean_pressure"] <= metrics["max_pressure"]
    assert metrics["min_flow"] <= metrics["mean_flow"] <= metrics["peak_flow"]

    stop_response = client.post(f"/simulation/{session_id}/stop")
    assert stop_response.status_code == 200
    assert stop_response.json() == {"session_id": session_id, "status": "stopped"}  # idempotent

    assert _snapshot_frozen_artifacts() == artifacts_before, "the integration flow modified a frozen artifact"


def test_stream_frame_keys_match_the_documented_frontend_contract(client, fast_scenario):
    """Guards against silent backend/frontend contract drift:
    `frontend/src/api/types.ts`'s `StreamFrame` (Phase 6 Step 3) mirrors
    exactly these keys. Frontend tests mock the WS payload shape, so
    only a real, non-mocked integration test like this one would catch
    the backend accidentally changing it out from under the frontend.
    """
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        frame = ws.receive_json()
        ws.send_json({"action": "stop"})

    assert set(frame.keys()) == {
        "t", "pressure", "flow", "geometry", "ml_prediction", "ml_available", "vessel_geometry",
        "velocity", "reference", "comparison", "ml_window_index",
    }
    assert set(frame["pressure"].keys()) == {"proximal", "distal"}
    assert set(frame["flow"].keys()) == {"proximal", "distal"}
    assert set(frame["geometry"].keys()) == {
        "baseline_radius_mm",
        "effective_radius_mm",
        "vessel_length_mm",
        "stenosis_length_mm",
    }
    # Core Phase 2F: the additive vessel_geometry field mirrors exactly
    # these keys on frontend/src/api/types.ts's VesselGeometryPayload.
    assert set(frame["vessel_geometry"].keys()) == {
        "points",
        "stenosis_s_start_frac",
        "stenosis_s_end_frac",
        "stent_present",
        "stent_effectiveness",
    }
    assert set(frame["vessel_geometry"]["points"][0].keys()) == {
        "s_frac",
        "upper_x_mm",
        "upper_y_mm",
        "lower_x_mm",
        "lower_y_mm",
    }


def test_two_sessions_of_the_same_scenario_produce_identical_metrics(client, fast_scenario):
    """Determinism, verified end-to-end through the real API rather
    than by calling the simulator directly."""
    session_a = _start(client)
    session_b = _start(client)

    metrics_a = client.get(f"/metrics/{session_a}").json()
    metrics_b = client.get(f"/metrics/{session_b}").json()
    for key in ("mean_flow", "mean_pressure", "mean_velocity_baseline", "stenosis_percentage"):
        assert metrics_a[key] == metrics_b[key]

    client.post(f"/simulation/{session_a}/stop")
    client.post(f"/simulation/{session_b}/stop")


# --------------------------------------------------------------------------
# Error paths / security boundaries, exercised across the real API.
# --------------------------------------------------------------------------


def test_starting_an_unknown_scenario_returns_404_without_leaking_internals(client):
    response = client.post("/simulation/start", json={"scenario_id": "does-not-exist"})

    assert response.status_code == 404
    detail = response.json().get("detail", "")
    assert "does-not-exist" in detail
    assert "/home/" not in detail
    assert "Traceback" not in detail


def test_metrics_for_an_unknown_session_returns_404(client):
    response = client.get("/metrics/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404


def test_stopping_an_unknown_session_returns_404(client):
    response = client.post("/simulation/00000000-0000-0000-0000-000000000000/stop")
    assert response.status_code == 404


def test_stream_closes_with_4404_for_an_unknown_session(client):
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/simulation/00000000-0000-0000-0000-000000000000/stream") as ws:
            ws.receive_json()

    assert exc_info.value.code == 4404


def test_stream_closes_with_4409_for_an_already_stopped_session(client, fast_scenario):
    session_id = _start(client)
    client.post(f"/simulation/{session_id}/stop")

    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
            ws.receive_json()

    assert exc_info.value.code == 4409


def test_stopping_an_already_stopped_session_via_rest_is_idempotent(client, fast_scenario):
    session_id = _start(client)

    first = client.post(f"/simulation/{session_id}/stop")
    second = client.post(f"/simulation/{session_id}/stop")

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == second.json()
