"""Cross-cutting integration tests, Phase 7 Step 2 (Section 35:
"Integration | pytest | Full scenario run through the real API, not
mocks"). Builds on Step 1's `test_full_scenario_flow.py` -- that file
already covers the primary happy-path journey (health -> scenarios ->
start -> stream -> ml_prediction -> metrics -> stop) plus a handful of
error paths and one contract-drift check (`StreamFrame`'s keys). This
file deliberately does not repeat that journey; it covers two
categories of gap Step 1 left open:

1. **Contract boundary verification** -- Step 1 checked `StreamFrame`
   (the WS payload) against `frontend/src/api/types.ts`. It never
   checked the REST response shapes that same frontend also types
   field-for-field: `SimulationStartResponse`, the full `ScenarioConfig`
   detail response, and `SessionMetrics`. A silent drift in any of
   these would break the frontend without any frontend test catching
   it (the frontend's own tests mock these response bodies).

2. **Lifecycle/cross-boundary behavior Step 1 never exercised**: Step
   1's flow only ever used the WS "stop" control message to end a
   session. It never touched pause/resume, never let a trajectory
   complete naturally, never ran two sessions concurrently, and never
   cross-checked the WS stream's own observed values against
   `GET /metrics/{id}`'s independently-computed summary. Each of these
   is directly motivated by documented backend behavior (see each
   test's own docstring for the exact citation) rather than invented.

Reuses the exact same fixture conventions as Step 1's own file and
`tests/backend/test_simulation_stream.py`/`test_metrics_endpoint.py`
(self-contained per-module fixtures -- this repository has no shared
`conftest.py`, so a new one is not introduced here either).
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

FAST_SCENARIO_ID = "fast-integration-scenario-2"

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
    """Same technique as Step 1's own fixture (and
    tests/backend/test_simulation_stream.py's original): a short,
    high-heart-rate scenario injected directly into the real registry,
    test-only, never written to config/scenarios/*.yaml. A distinct id
    from Step 1's own fast scenario purely so the two files' fixtures
    can never collide if ever imported into the same session."""
    config = ScenarioConfig(
        id=FAST_SCENARIO_ID,
        label="Fast integration-test scenario 2",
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
# 1. Contract boundary verification -- REST response shapes vs
#    frontend/src/api/types.ts, beyond Step 1's StreamFrame-only check.
# --------------------------------------------------------------------------


def test_simulation_start_response_keys_match_the_documented_frontend_contract(client, fast_scenario):
    """`frontend/src/api/types.ts`'s `SimulationStartResponse` interface
    (Phase 6 Step 2) mirrors exactly these four keys."""
    body = client.post("/simulation/start", json={"scenario_id": FAST_SCENARIO_ID}).json()

    assert set(body.keys()) == {"session_id", "scenario_id", "status", "ws_url"}
    assert body["status"] in {"running", "stopped"}


def test_scenario_config_detail_keys_match_the_documented_frontend_contract(client, fast_scenario):
    """`frontend/src/api/types.ts`'s `ScenarioConfig`/`VesselConfig`/
    `StenosisConfig`/`StentConfig` interfaces (Phase 6 Step 5) mirror
    exactly this nested shape -- added specifically because Step 5's
    `VesselCanvas` stent-presence display depends on it."""
    detail = client.get(f"/scenarios/{FAST_SCENARIO_ID}").json()

    assert set(detail.keys()) == {
        "id",
        "label",
        "vessel",
        "stenosis",
        "stent",
        "heart_rate_bpm",
        "duration_s",
        "tags",
    }
    assert set(detail["vessel"].keys()) == {"radius_mm", "length_mm"}
    assert set(detail["stenosis"].keys()) == {"severity_pct", "length_mm"}
    assert set(detail["stent"].keys()) == {"present", "effectiveness"}


def test_session_metrics_keys_match_the_documented_frontend_contract(client, fast_scenario):
    """`frontend/src/api/types.ts`'s `SessionMetrics` interface (Phase 6
    Step 6) mirrors exactly this key set -- added specifically because
    Step 6's `MetricsPanel`/`useMetricsHistory` render every one of
    these fields verbatim."""
    session_id = _start(client)
    metrics = client.get(f"/metrics/{session_id}").json()

    assert set(metrics.keys()) == {
        "session_id",
        "scenario_id",
        "status",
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
        "resistance_total_pa_s_m3",
        "units",
        "reference",
    }

    client.post(f"/simulation/{session_id}/stop")


# --------------------------------------------------------------------------
# 2. Lifecycle/cross-boundary behavior Step 1 did not exercise.
# --------------------------------------------------------------------------


def test_pause_is_stream_runtime_only_and_never_widens_the_rest_visible_session_status(client, fast_scenario):
    """`backend/app/schemas/simulation.py`'s own `SessionStatus`
    docstring: pause/resume is "a stream-runtime concept scoped to one
    live WS connection" and "deliberately does not widen" the
    REST-visible session lifecycle (only `running`/`stopped` exist
    there). Verified here through the real stack, across both
    surfaces at once -- something neither a WS-only nor a REST-only
    test could show by itself.
    """
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        ws.receive_json()
        ws.send_json({"action": "pause"})

        # REST must still report "running" while paused -- pause never
        # appears as a third session status.
        metrics_while_paused = client.get(f"/metrics/{session_id}").json()
        assert metrics_while_paused["status"] == "running"

        ws.send_json({"action": "resume"})
        resumed_frame = ws.receive_json()
        assert resumed_frame is not None

        ws.send_json({"action": "stop"})

    final_metrics = client.get(f"/metrics/{session_id}").json()
    assert final_metrics["status"] == "stopped"


def _register_sub_cycle_scenario() -> str:
    """A trajectory shorter than one cardiac cycle (600 bpm -> 0.1 s
    period, 0.05 s duration): the only kind of session that still ends
    on its own, because there is no whole cycle to repeat."""
    config = ScenarioConfig(
        id="sub-cycle-integration-scenario",
        label="Sub-cycle integration scenario",
        vessel=VesselConfig(radius_mm=2.0, length_mm=40.0),
        stenosis=StenosisConfig(severity_pct=55.0, length_mm=6.0),
        stent=StentConfig(present=False),
        heart_rate_bpm=600.0,
        duration_s=0.05,
    )
    get_scenario_registry()[config.id] = config
    return config.id


def test_natural_completion_only_happens_for_a_sub_cycle_trajectory(client):
    """`backend/app/services/simulation_stream.py`'s module docstring:
    every normal session streams continuously until stopped, but a
    degenerate trajectory shorter than one cardiac cycle keeps the
    original "ends with the trajectory" behaviour. This verifies that
    auto-stop path, and that REST behaves correctly for a session that
    ended entirely on its own.
    """
    session_id = _start(client, _register_sub_cycle_scenario())

    received = 0
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        with pytest.raises(WebSocketDisconnect) as exc_info:
            while True:
                ws.receive_json()
                received += 1

    assert received > 0, "the sub-cycle trajectory never delivered a single frame"
    assert exc_info.value.code == 1000  # normal close, not an error code

    metrics = client.get(f"/metrics/{session_id}")
    assert metrics.status_code == 200
    assert metrics.json()["status"] == "stopped"

    stop_response = client.post(f"/simulation/{session_id}/stop")
    assert stop_response.status_code == 200
    assert stop_response.json()["status"] == "stopped"  # idempotent -- already ended naturally


def test_a_normal_session_does_not_end_on_its_own(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        last_t = 0.0
        while last_t <= fast_scenario.duration_s + 0.3:
            last_t = ws.receive_json()["t"]
        assert client.get(f"/metrics/{session_id}").json()["status"] == "running"
        ws.send_json({"action": "stop"})
    assert client.get(f"/metrics/{session_id}").json()["status"] == "stopped"


def test_stream_observed_pressure_values_stay_within_the_metrics_reported_bounds(client, fast_scenario):
    """Cross-checks two independently-read data sources against each
    other -- the live WS stream and `GET /metrics/{id}` -- rather than
    each one's own internal consistency (already covered by Step 1's
    `min_pressure <= mean_pressure <= max_pressure` check). Both are
    read from the exact same cached `SimulationResult`
    (`backend/app/schemas/metrics.py::SessionMetrics.from_result`), so
    every value the client actually observed while streaming must fall
    within the full-trajectory bounds the metrics summary reports.
    Uses bound checks rather than an equality/approx check because the
    WS stream is a paced *subsample* of the full trajectory
    (`_trajectory_index_at`), not every underlying grid point --
    asserting exact/approximate equality against a subsample would be
    a flaky test, not a stronger one.
    """
    session_id = _start(client)
    observed_pressures: list[float] = []
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        # Stream for longer than the cached 1 s trajectory: values on
        # every pass after the first are replayed from the same cached
        # result, so the bounds must still hold.
        while True:
            frame = ws.receive_json()
            observed_pressures.append(frame["pressure"]["proximal"])
            if frame["t"] > fast_scenario.duration_s + 0.5:
                break
        ws.send_json({"action": "stop"})

    assert len(observed_pressures) > 5, "the stream did not deliver enough real samples to check"

    metrics = client.get(f"/metrics/{session_id}").json()
    assert metrics["min_pressure"] <= min(observed_pressures)
    assert metrics["max_pressure"] >= max(observed_pressures)


def test_two_concurrent_sessions_of_different_scenarios_do_not_leak_state(client, fast_scenario):
    """Isolation under concurrency: Step 1's own determinism test ran
    two sessions of the *same* scenario sequentially. This runs two
    *different* scenarios' sessions with simultaneously-open WS
    connections and confirms neither their stream data nor their
    session-level state (`_connection_states`/`SimulationSessionStore`,
    both keyed by session_id) cross-contaminate.
    """
    artifacts_before = _snapshot_frozen_artifacts()

    session_a = _start(client, scenario_id=FAST_SCENARIO_ID)
    session_b = _start(client, scenario_id="healthy")

    with client.websocket_connect(f"/simulation/{session_a}/stream") as ws_a:
        with client.websocket_connect(f"/simulation/{session_b}/stream") as ws_b:
            frame_a = ws_a.receive_json()
            frame_b = ws_b.receive_json()

            # Different scenarios (55% stenosis vs. healthy/0%) -> distinct
            # effective radius -- proof the two streams aren't cross-wired.
            assert frame_a["geometry"]["effective_radius_mm"] != frame_b["geometry"]["effective_radius_mm"]

            # Pausing session A must not affect session B's own delivery.
            ws_a.send_json({"action": "pause"})
            frame_b_again = ws_b.receive_json()
            assert frame_b_again["t"] >= frame_b["t"]

            ws_a.send_json({"action": "stop"})
            ws_b.send_json({"action": "stop"})

    metrics_a = client.get(f"/metrics/{session_a}").json()
    metrics_b = client.get(f"/metrics/{session_b}").json()
    assert metrics_a["scenario_id"] == FAST_SCENARIO_ID
    assert metrics_b["scenario_id"] == "healthy"
    assert metrics_a["session_id"] != metrics_b["session_id"]

    assert _snapshot_frozen_artifacts() == artifacts_before, "concurrent sessions modified a frozen artifact"


# --------------------------------------------------------------------------
# Malformed client input, exercised through the real Pydantic validation
# boundary (not a hand-rolled duplicate check).
# --------------------------------------------------------------------------


def test_malformed_start_request_bodies_return_422_without_leaking_internals(client):
    """`backend/app/schemas/simulation.py`'s `SimulationStartRequest`
    has `extra="forbid"` and `scenario_id: str = Field(..., min_length=1)`
    -- both enforced by FastAPI's own Pydantic validation, not custom
    code. Verified here through the real HTTP boundary, for two
    distinct violations at once.
    """
    empty_id_response = client.post("/simulation/start", json={"scenario_id": ""})
    assert empty_id_response.status_code == 422
    assert "/home/" not in empty_id_response.text
    assert "Traceback" not in empty_id_response.text

    extra_field_response = client.post(
        "/simulation/start", json={"scenario_id": "severe", "unexpected_field": True}
    )
    assert extra_field_response.status_code == 422
