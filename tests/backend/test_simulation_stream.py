"""Tests for WS /simulation/{session_id}/stream (Phase 5 Step 7;
Section 24) and backend/app/services/simulation_stream.py.

Uses a "fast" synthetic scenario (high heart rate, short duration --
clearly documented as test-only, never written to config/scenarios/ or
used to assert anything about a real scenario) for full-trajectory and
timing-sensitive tests, so the suite doesn't need to wait out full
10-second real-scenario durations. A handful of tests do exercise the
real 5 canonical scenarios, reading only the first few frames.
"""
from __future__ import annotations

import hashlib
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sklearn.ensemble import RandomForestClassifier
from starlette.websockets import WebSocketDisconnect

import backend.app.services.simulation_stream as stream_module
from backend.app.main import app
from backend.app.schemas.inference import NON_CLINICAL_DISCLAIMER
from backend.app.schemas.scenario import ScenarioConfig, StenosisConfig, StentConfig, VesselConfig
from backend.app.services.inference import is_inference_service_loaded, reset_inference_service_cache
from backend.app.services.scenario_registry import (
    get_scenario_registry,
    reset_scenario_registry_cache,
)
from backend.app.services.simulation_session import get_session_store, reset_session_store
from backend.app.services.simulation_stream import (
    BACKEND_EMIT_INTERVAL_S,
    DISCONNECT_TIMEOUT_S,
    _trajectory_index_at,
    reset_stream_state,
)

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


FAST_SCENARIO_ID = "fast-test-scenario"


@pytest.fixture()
def fast_scenario(client) -> ScenarioConfig:
    """A short, high-heart-rate scenario injected directly into the
    real (in-memory) registry -- test-only, never written to
    config/scenarios/*.yaml, never presented as a real canonical
    scenario. duration_s=1.0 keeps full-trajectory tests fast; a high
    heart rate keeps at least one post-warmup feature window available
    within that short duration."""
    config = ScenarioConfig(
        id=FAST_SCENARIO_ID,
        label="Fast test scenario",
        vessel=VesselConfig(radius_mm=2.0, length_mm=40.0),
        stenosis=StenosisConfig(severity_pct=55.0, length_mm=6.0),
        stent=StentConfig(present=False),
        heart_rate_bpm=600.0,
        duration_s=1.0,
    )
    registry = get_scenario_registry()
    registry[config.id] = config
    return config


def _start(client, scenario_id=FAST_SCENARIO_ID):
    return client.post("/simulation/start", json={"scenario_id": scenario_id}).json()["session_id"]


# --------------------------------------------------------------------------
# _trajectory_index_at: pure pacing function.
# --------------------------------------------------------------------------


def test_trajectory_index_at_start():
    assert _trajectory_index_at(0.0, [0.0, 0.5, 1.0]) == 0


def test_trajectory_index_at_before_start_clamps_to_zero():
    assert _trajectory_index_at(-1.0, [0.0, 0.5, 1.0]) == 0


def test_trajectory_index_at_exact_grid_point():
    assert _trajectory_index_at(0.5, [0.0, 0.5, 1.0]) == 1


def test_trajectory_index_at_between_grid_points_floors():
    assert _trajectory_index_at(0.6, [0.0, 0.5, 1.0]) == 1


def test_trajectory_index_at_beyond_end_clamps_to_last():
    assert _trajectory_index_at(100.0, [0.0, 0.5, 1.0]) == 2


def test_trajectory_index_at_empty_grid_raises():
    with pytest.raises(ValueError):
        _trajectory_index_at(0.0, [])


def test_trajectory_index_at_is_monotonic_non_decreasing():
    grid = [i * 0.01 for i in range(1001)]
    prev = -1
    for elapsed in (0.0, 1.0, 2.5, 4.999, 5.0, 5.001, 9.9, 10.0, 20.0):
        idx = _trajectory_index_at(elapsed, grid)
        assert idx >= prev
        prev = idx


# --------------------------------------------------------------------------
# Session/scenario setup sanity.
# --------------------------------------------------------------------------


def test_fast_scenario_fixture_is_registered(client, fast_scenario):
    body = client.get("/scenarios").json()
    ids = {s["id"] for s in body["scenarios"]}
    assert FAST_SCENARIO_ID in ids


# --------------------------------------------------------------------------
# Connect / basic frame delivery.
# --------------------------------------------------------------------------


def test_connect_and_receive_a_frame(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        frame = ws.receive_json()
        assert set(frame.keys()) == {
        "t", "pressure", "flow", "geometry", "ml_prediction", "ml_available", "vessel_geometry",
        "velocity", "reference", "comparison", "ml_window_index", "published_at", "beat",
    }
        assert frame["t"] > 0.0
        ws.send_json({"action": "stop"})


def test_frame_pressure_and_flow_have_proximal_and_distal(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        frame = ws.receive_json()
        assert set(frame["pressure"].keys()) == {"proximal", "distal"}
        assert set(frame["flow"].keys()) == {"proximal", "distal"}
        ws.send_json({"action": "stop"})


def test_flow_proximal_equals_distal(client, fast_scenario):
    # Conservation of flow along a non-compliant, non-branching lumped
    # segment (see schema docstring).
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        frame = ws.receive_json()
        assert frame["flow"]["proximal"] == frame["flow"]["distal"]
        ws.send_json({"action": "stop"})


def test_distal_pressure_equals_reference_pressure(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        frame = ws.receive_json()
        assert frame["pressure"]["distal"] == 60.0  # ScenarioParams.reference_pressure_mmhg default
        ws.send_json({"action": "stop"})


def test_geometry_reflects_the_scenario_configuration(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        frame = ws.receive_json()
        geometry = frame["geometry"]
        assert geometry["baseline_radius_mm"] == fast_scenario.vessel.radius_mm
        assert geometry["vessel_length_mm"] == fast_scenario.vessel.length_mm
        assert geometry["stenosis_length_mm"] == fast_scenario.stenosis.length_mm
        assert 0.0 < geometry["effective_radius_mm"] <= geometry["baseline_radius_mm"]
        ws.send_json({"action": "stop"})


# --------------------------------------------------------------------------
# Core Phase 2F: vessel_geometry (canonical backend-derived shape).
# --------------------------------------------------------------------------


def test_vessel_geometry_matches_the_dedicated_adapter(client, fast_scenario):
    from backend.app.services.simulation_session import get_session_store
    from backend.app.services.vessel_geometry_payload import build_vessel_geometry_payload

    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        frame = ws.receive_json()
        ws.send_json({"action": "stop"})

    session = get_session_store().get(session_id)
    expected = build_vessel_geometry_payload(session).model_dump()
    assert frame["vessel_geometry"] == expected


def test_vessel_geometry_is_identical_across_every_frame(client, fast_scenario):
    """The real 0D engine's vessel shape does not vary over a
    trajectory -- every emitted frame must carry the exact same
    `vessel_geometry` value, proving it is computed once per
    connection, never independently regenerated per tick."""
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        frames = [ws.receive_json() for _ in range(5)]
        ws.send_json({"action": "stop"})

    first = frames[0]["vessel_geometry"]
    assert first is not None
    for frame in frames[1:]:
        assert frame["vessel_geometry"] == first


def test_vessel_geometry_is_computed_exactly_once_per_connection(client, fast_scenario, monkeypatch):
    import backend.app.services.simulation_stream as stream_module

    calls = []
    real_builder = stream_module.build_vessel_geometry_payload

    def _spy(session):
        calls.append(1)
        return real_builder(session)

    monkeypatch.setattr(stream_module, "build_vessel_geometry_payload", _spy)

    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        for _ in range(10):
            ws.receive_json()
        ws.send_json({"action": "stop"})

    assert len(calls) == 1


def test_vessel_geometry_stenosis_interval_matches_stenosis_config(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        frame = ws.receive_json()
        ws.send_json({"action": "stop"})

    vessel_geometry = frame["vessel_geometry"]
    assert vessel_geometry["stenosis_s_start_frac"] is not None
    assert vessel_geometry["stenosis_s_end_frac"] is not None
    assert vessel_geometry["stenosis_s_start_frac"] < vessel_geometry["stenosis_s_end_frac"]

    s_fracs = [p["s_frac"] for p in vessel_geometry["points"]]
    assert s_fracs[0] == 0.0
    assert s_fracs[-1] == 1.0


def test_frames_advance_t_monotonically(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        t_values = [ws.receive_json()["t"] for _ in range(5)]
        assert t_values == sorted(t_values)
        assert len(set(t_values)) > 1
        ws.send_json({"action": "stop"})


def test_slow_ml_scoring_does_not_stall_frame_delivery(client, monkeypatch):
    """ML scoring runs in a worker thread: a scorer that takes 300 ms (real
    scoring takes ~130-220 ms) must not open a gap in the frame stream --
    it did when scoring ran on the event loop -- and its prediction still
    arrives."""
    real = stream_module._latest_ml_prediction

    def _slow(windows, elapsed_s, service):
        time.sleep(0.3)
        return real(windows, elapsed_s, service)

    monkeypatch.setattr(stream_module, "_latest_ml_prediction", _slow)
    session_id = client.post("/simulation/start", json={"scenario_id": "moderate"}).json()["session_id"]
    wall: list[float] = []
    predictions = 0
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        while not wall or wall[-1] - wall[0] < 6.0:  # first window completes at 3.2 s, then one per 0.8 s
            frame = ws.receive_json()
            wall.append(time.monotonic())
            predictions += frame["ml_prediction"] is not None
        ws.send_json({"action": "stop"})
    assert predictions > 0
    assert max(b - a for a, b in zip(wall, wall[1:])) < 0.2


PACING_TEST_WALL_S = 30.0


def test_simulated_time_tracks_wall_clock_1_to_1_over_30_seconds(client):
    """Stream a real canonical scenario for 30 s of wall-clock time:
    simulated time must advance within 5% of wall-clock time, frames
    must keep coming at close to BACKEND_EMIT_HZ (the gap was ~19 Hz
    when the loop waited a full interval after each frame's work), and
    no frame repeats a sample. Takes ~30 s by design."""
    session_id = client.post("/simulation/start", json={"scenario_id": "moderate"}).json()["session_id"]
    t_values: list[float] = []
    wall: list[float] = []
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        while not wall or wall[-1] - wall[0] < PACING_TEST_WALL_S:
            t_values.append(ws.receive_json()["t"])
            wall.append(time.monotonic())
        ws.send_json({"action": "stop"})

    wall_s = wall[-1] - wall[0]
    sim_s = t_values[-1] - t_values[0]
    assert abs(sim_s / wall_s - 1.0) <= 0.05, (sim_s, wall_s)
    frames_per_s = (len(t_values) - 1) / wall_s
    assert frames_per_s >= 0.9 * stream_module.BACKEND_EMIT_HZ, frames_per_s
    assert all(b > a for a, b in zip(t_values, t_values[1:]))


# --------------------------------------------------------------------------
# ml_prediction: absent until warmup, then present and correct.
# --------------------------------------------------------------------------


def test_ml_prediction_is_null_before_the_first_window_completes(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        first = ws.receive_json()
        assert first["ml_prediction"] is None
        ws.send_json({"action": "stop"})


def test_ml_prediction_eventually_appears_and_is_well_formed(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        found = None
        for _ in range(40):
            frame = ws.receive_json()
            if frame["ml_prediction"] is not None:
                found = frame["ml_prediction"]
                break
        ws.send_json({"action": "stop"})
    assert found is not None, "ml_prediction never appeared within 40 frames"
    assert set(found.keys()) == {"flow_state", "confidence", "disclaimer"}
    assert found["flow_state"] in {"healthy", "mild", "moderate", "severe"}
    assert 0.0 <= found["confidence"] <= 1.0


# --------------------------------------------------------------------------
# Core ML integration: ml_available -- distinguishes "the inference
# subsystem itself is unavailable" from "no prediction yet" (still
# warming up), and proves an inference failure never crashes the
# unrelated pressure/flow/geometry stream around it.
# --------------------------------------------------------------------------


def test_ml_available_is_true_on_a_normal_frame(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        frame = ws.receive_json()
        assert frame["ml_available"] is True
        assert frame["ml_prediction"] is None  # still warming up -- not the same as unavailable
        ws.send_json({"action": "stop"})


def test_stream_survives_a_missing_model_reporting_ml_available_false(client, fast_scenario, monkeypatch):
    """The named 'missing model produces a safe unavailable state'
    requirement, proven at the real WS boundary: a model-load failure
    must not take down the pressure/flow/geometry stream around it."""

    def _raise():
        raise FileNotFoundError("model artifact not found (simulated for this test)")

    monkeypatch.setattr(stream_module, "get_inference_service", _raise)

    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        for _ in range(5):
            frame = ws.receive_json()
            assert frame["ml_available"] is False
            assert frame["ml_prediction"] is None
            # Real, unaffected values -- the rest of the stream is untouched.
            assert frame["pressure"]["proximal"] > 0.0
            assert frame["geometry"]["baseline_radius_mm"] == fast_scenario.vessel.radius_mm
        ws.send_json({"action": "stop"})


def test_stream_survives_an_inference_exception_mid_stream(client, fast_scenario, monkeypatch):
    """A model that loads fine but raises when actually scoring (a
    corrupted feature vector, an internal sklearn error, ...) must
    degrade only ml_prediction/ml_available for that frame, never the
    connection itself."""
    real_predict = stream_module._latest_ml_prediction

    def _flaky(windows, elapsed_s, service):
        raise RuntimeError("simulated inference failure")

    monkeypatch.setattr(stream_module, "_latest_ml_prediction", _flaky)

    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        for _ in range(5):
            frame = ws.receive_json()
            assert frame["ml_available"] is False
            assert frame["ml_prediction"] is None
        ws.send_json({"action": "stop"})

    assert real_predict is not None  # sanity: the real function still exists, just bypassed above


class TestSafeLatestMlPrediction:
    """Unit-level coverage of `_safe_latest_ml_prediction` -- the exact
    crash-safety boundary the two integration tests above exercise
    through the real WS, tested here directly and deterministically."""

    def test_returns_unavailable_when_service_is_none(self):
        prediction, available = stream_module._safe_latest_ml_prediction([], 1.0, None)
        assert prediction is None
        assert available is False

    def test_returns_unavailable_on_any_exception(self):
        class _RaisingService:
            def predict(self, request):
                raise RuntimeError("boom")

        windows = [{"window_end_s": 0.5, **{name: 1.0 for name in stream_module.MODEL_FEATURE_COLUMNS}}]
        prediction, available = stream_module._safe_latest_ml_prediction(windows, 1.0, _RaisingService())
        assert prediction is None
        assert available is False

    def test_returns_available_with_no_prediction_before_warmup(self, client):
        from backend.app.services.inference import get_inference_service

        service = get_inference_service()
        prediction, available = stream_module._safe_latest_ml_prediction([], 1.0, service)
        assert prediction is None
        assert available is True


# --------------------------------------------------------------------------
# Phase 10 Step 2: the non-clinical disclaimer inside every emitted
# `ml_prediction` frame (Section 6/38's own requirement -- "must appear
# in ... API responses that carry a prediction").
# --------------------------------------------------------------------------


def test_ml_prediction_disclaimer_is_present_and_well_formed(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        found = None
        for _ in range(40):
            frame = ws.receive_json()
            if frame["ml_prediction"] is not None:
                found = frame["ml_prediction"]
                break
        ws.send_json({"action": "stop"})
    assert found is not None, "ml_prediction never appeared within 40 frames"
    assert isinstance(found["disclaimer"], str)
    assert found["disclaimer"] != ""
    assert found["disclaimer"] == NON_CLINICAL_DISCLAIMER


def test_ml_prediction_disclaimer_matches_the_canonical_rest_disclaimer(client, fast_scenario):
    """Cross-surface guarantee: the WebSocket's `ml_prediction.disclaimer`
    and `POST /ml/predict`'s own `disclaimer` field must be byte-identical
    -- both import the exact same
    `backend.app.schemas.inference.NON_CLINICAL_DISCLAIMER` constant, so
    this can never silently drift between the two prediction surfaces."""
    from ml.stentguard_ml.features.loader import MODEL_FEATURE_COLUMNS

    rest_body = client.post(
        "/ml/predict", json={name: 1.0 for name in MODEL_FEATURE_COLUMNS}
    ).json()

    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        found = None
        for _ in range(40):
            frame = ws.receive_json()
            if frame["ml_prediction"] is not None:
                found = frame["ml_prediction"]
                break
        ws.send_json({"action": "stop"})

    assert found is not None, "ml_prediction never appeared within 40 frames"
    assert found["disclaimer"] == rest_body["disclaimer"]


def test_ml_prediction_uses_the_frozen_production_model(client, fast_scenario, monkeypatch):
    calls = []
    import backend.app.services.inference as inference_module

    real_load = inference_module.load_inference_service

    def _spy(*args, **kwargs):
        calls.append(1)
        return real_load(*args, **kwargs)

    monkeypatch.setattr(inference_module, "load_inference_service", _spy)
    inference_module.reset_inference_service_cache()  # the startup load is not part of this test

    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        for _ in range(40):
            frame = ws.receive_json()
            if frame["ml_prediction"] is not None:
                break
        ws.send_json({"action": "stop"})

    assert len(calls) == 1  # loaded once (singleton), not once per prediction


# --------------------------------------------------------------------------
# Control messages: pause / resume / stop / malformed.
# --------------------------------------------------------------------------


def test_pause_stops_frame_delivery_until_resumed(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        ws.receive_json()
        ws.send_json({"action": "pause"})
        time.sleep(BACKEND_EMIT_INTERVAL_S * 5)
        ws.send_json({"action": "resume"})
        frame = ws.receive_json()  # must eventually arrive
        assert frame["t"] > 0
        ws.send_json({"action": "stop"})


def test_stop_control_message_ends_the_stream(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        ws.receive_json()
        ws.send_json({"action": "stop"})
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()

    store = get_session_store()
    assert store.get(session_id).status.value == "stopped"


def test_unknown_control_action_is_ignored_not_fatal(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        ws.receive_json()
        ws.send_json({"action": "not-a-real-action"})
        frame = ws.receive_json()  # stream continues
        assert frame["t"] > 0
        ws.send_json({"action": "stop"})


def test_malformed_control_message_is_ignored_not_fatal(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        ws.receive_json()
        ws.send_json({"totally": "unrelated", "shape": 1})
        frame = ws.receive_json()  # stream continues
        assert frame["t"] > 0
        ws.send_json({"action": "stop"})


def test_non_json_text_frame_is_ignored_not_fatal(client, fast_scenario):
    """Red-team QA regression: a text WS frame that isn't even valid JSON
    (distinct from `test_malformed_control_message_is_ignored_not_fatal`'s
    "valid JSON, wrong shape" case) used to raise `json.JSONDecodeError`
    straight out of `receive_json()`, uncaught by the loop's own
    `except asyncio.TimeoutError` -- killing the connection with no close
    frame at all, contradicting this module's own "a malformed control
    message is ignored, never crashes the connection" promise. Verified
    live against a real socket (not just this TestClient double) before
    the fix landed."""
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        ws.receive_json()
        ws.send_text("not-json-at-all{{{")
        frame = ws.receive_json()  # stream continues
        assert frame["t"] > 0
        ws.send_json({"action": "stop"})


def test_extra_fields_on_control_message_are_rejected_but_not_fatal(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        ws.receive_json()
        ws.send_json({"action": "pause", "extra": True})  # extra="forbid" -> validation fails
        frame = ws.receive_json()  # ignored, still running (not paused)
        assert frame["t"] > 0
        ws.send_json({"action": "stop"})


# --------------------------------------------------------------------------
# Unknown / already-stopped sessions.
# --------------------------------------------------------------------------


def test_connect_to_unknown_session_closes_with_4404(client):
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/simulation/does-not-exist/stream") as ws:
            ws.receive_json()
    assert exc_info.value.code == 4404


def test_unknown_session_close_accepts_the_handshake_before_closing():
    """Red-team QA regression: RFC 6455 has no way to deliver a WS close
    *code* before a successful opening handshake -- a close-before-accept
    sends no Close frame at all, so a real client (a real browser, or
    `websockets` over an actual socket) sees the handshake rejected at the
    bare HTTP level (403), never code 4404, even though
    `test_connect_to_unknown_session_closes_with_4404` above stays green:
    `TestClient`'s in-process double doesn't reproduce that real-transport
    distinction. Verified live against a real uvicorn socket before this
    fix (got HTTP 403); this test instead asserts the fix directly --
    `accept()` is called before `close(code=4404, ...)` -- against a mock
    `WebSocket`, independent of any test-double behavior.

    Plain `asyncio.run()` rather than `@pytest.mark.asyncio`, matching
    `test_malformed_scenario_fails_application_startup`'s own established
    convention: pytest-asyncio isn't installed in this environment.
    """
    import asyncio
    from unittest.mock import AsyncMock

    from backend.app.services.simulation_stream import WS_CLOSE_SESSION_NOT_FOUND, stream_session

    reset_session_store()
    store = get_session_store()
    websocket = AsyncMock()
    calls: list[str] = []
    websocket.accept.side_effect = lambda *a, **k: calls.append("accept")
    websocket.close.side_effect = lambda *a, **k: calls.append("close")

    asyncio.run(stream_session(websocket, "does-not-exist", store))

    assert calls == ["accept", "close"]
    websocket.close.assert_awaited_once_with(
        code=WS_CLOSE_SESSION_NOT_FOUND, reason="unknown session id: 'does-not-exist'"
    )


def test_connect_to_already_stopped_session_closes_with_4409(client, fast_scenario):
    session_id = _start(client)
    client.post(f"/simulation/{session_id}/stop")
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
            ws.receive_json()
    assert exc_info.value.code == 4409


def test_close_codes_do_not_leak_filesystem_paths(client, fast_scenario):
    session_id = _start(client)
    client.post(f"/simulation/{session_id}/stop")
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
            ws.receive_json()
    assert str(_REPO_ROOT) not in (exc_info.value.reason or "")


# --------------------------------------------------------------------------
# External (REST) stop while a WS connection is active.
# --------------------------------------------------------------------------


def test_external_rest_stop_closes_the_ws_within_one_tick(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        ws.receive_json()
        response = client.post(f"/simulation/{session_id}/stop")
        assert response.status_code == 200

        extra_frames = 0
        try:
            while True:
                ws.receive_json()
                extra_frames += 1
                assert extra_frames <= 1, "more than one frame delivered after external stop"
        except WebSocketDisconnect:
            pass


# --------------------------------------------------------------------------
# Continuous streaming (fast scenario: 1 s cached trajectory, 600 bpm).
# --------------------------------------------------------------------------


def test_stream_continues_past_the_trajectory_duration_until_stopped(client, fast_scenario):
    """Continuous monitoring: the fast scenario's cached trajectory is
    1.0 s long, but the stream keeps going (t keeps increasing) until
    the client sends "stop"."""
    session_id = _start(client)
    last_t = -1.0
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        for _ in range(500):
            frame = ws.receive_json()
            assert frame["t"] >= last_t
            last_t = frame["t"]
            if last_t > 2 * fast_scenario.duration_s:
                break
        store = get_session_store()
        assert store.get(session_id).status.value == "running"
        ws.send_json({"action": "stop"})
    assert last_t > 2 * fast_scenario.duration_s, "stream never went past the cached trajectory"
    assert get_session_store().get(session_id).status.value == "stopped"


def test_ml_prediction_keeps_being_scored_past_the_cached_trajectory(client, fast_scenario):
    session_id = _start(client)
    predictions_after_end = 0
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        for _ in range(500):
            frame = ws.receive_json()
            if frame["t"] > fast_scenario.duration_s + 0.2:
                assert frame["ml_prediction"] is not None
                predictions_after_end += 1
                if predictions_after_end >= 5:
                    break
        ws.send_json({"action": "stop"})
    assert predictions_after_end >= 5


# --------------------------------------------------------------------------
# Continuous streaming: loop segment, stream position, ML window index.
# --------------------------------------------------------------------------


def _canonical_result(scenario_id: str = "stented"):
    from backend.app.services.simulation_session import _run_scenario

    return _run_scenario(get_scenario_registry()[scenario_id])


def test_loop_segment_is_a_whole_number_of_post_warmup_cycles():
    result = _canonical_result()
    loop = stream_module.compute_loop_segment(result.time, result.scenario.heart_rate_bpm)
    assert loop is not None
    period = 60.0 / result.scenario.heart_rate_bpm
    assert loop.start_s == pytest.approx(2 * period)  # Phase 3's DEFAULT_WARMUP_CYCLES
    assert loop.length_s == pytest.approx(loop.n_cycles * period)
    assert loop.end_s <= result.time[-1] + 1e-9
    assert loop.end_s + period > result.time[-1]  # the largest whole number that fits


def test_loop_segment_is_none_for_a_trajectory_shorter_than_one_cycle():
    assert stream_module.compute_loop_segment([0.0, 0.01, 0.02], heart_rate_bpm=75.0) is None


def test_streaming_past_the_old_duration_has_no_discontinuity_at_the_loop_boundary():
    """Step through 120 s of stream time at the trajectory's own sample
    spacing. t must never decrease, and every change of sample -- across
    each loop boundary included -- must be no larger than the largest
    ordinary sample-to-sample step of the original trajectory."""
    result = _canonical_result()
    loop = stream_module.compute_loop_segment(result.time, result.scenario.heart_rate_bpm)
    max_dp = max(abs(b - a) for a, b in zip(result.pressure, result.pressure[1:]))
    max_dq = max(abs(b - a) for a, b in zip(result.flow, result.flow[1:]))

    dt = result.time[1] - result.time[0]
    prev_idx, prev_t, boundaries = None, -1.0, 0
    for n in range(int(120.0 / dt)):
        idx, t = stream_module.stream_position(n * dt + 1e-9, result.time, loop)
        assert t >= prev_t
        if prev_idx is not None:
            assert abs(result.pressure[idx] - result.pressure[prev_idx]) <= max_dp + 1e-12
            assert abs(result.flow[idx] - result.flow[prev_idx]) <= max_dq + 1e-12
            boundaries += idx < prev_idx
        prev_idx, prev_t = idx, t
    assert prev_t > 119.0
    assert boundaries >= 10


def test_the_sample_after_a_loop_boundary_is_the_periodic_continuation():
    """The pressure/flow pair across the wrap equals the pair the
    trajectory itself has at the same cardiac phase (loop start - one
    step -> loop start)."""
    result = _canonical_result()
    loop = stream_module.compute_loop_segment(result.time, result.scenario.heart_rate_bpm)
    dt = result.time[1] - result.time[0]
    before_idx, _ = stream_module.stream_position(loop.end_s - dt + 1e-9, result.time, loop)
    after_idx, after_t = stream_module.stream_position(loop.end_s + 1e-9, result.time, loop)
    assert after_t == pytest.approx(loop.end_s)
    assert result.pressure[after_idx] == pytest.approx(result.pressure[before_idx + 1], abs=1e-9)
    assert result.flow[after_idx] == pytest.approx(result.flow[before_idx + 1], abs=1e-9)


def test_ml_window_index_keeps_increasing_one_per_cycle_past_the_cached_windows():
    from datasets.stentguard_datasets.features import extract_features_from_result

    result = _canonical_result()
    loop = stream_module.compute_loop_segment(result.time, result.scenario.heart_rate_bpm)
    windows = extract_features_from_result(result, run_id="test")
    period = loop.period_s
    indices = []
    for k in range(1, 40):
        index, lookup = stream_module.ml_window_position(windows[-1]["window_end_s"] + k * period + 1e-6, windows, loop)
        indices.append(index)
        assert any(w["window_end_s"] == lookup for w in windows)
    assert indices == list(range(len(windows), len(windows) + 39))


# --------------------------------------------------------------------------
# Disconnect: a continuous session never runs on with no viewer.
# --------------------------------------------------------------------------


def test_disconnect_stops_the_session_immediately(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        ws.receive_json()
    # `with` block exited without sending "stop" -- a plain disconnect.
    store = get_session_store()
    for _ in range(50):
        if store.get(session_id).status.value == "stopped":
            break
        time.sleep(0.02)
    assert store.get(session_id).status.value == "stopped"


def test_reconnecting_after_a_disconnect_is_refused_as_already_stopped(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        ws.receive_json()
    time.sleep(0.1)
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(f"/simulation/{session_id}/stream") as ws2:
            ws2.receive_json()
    assert exc_info.value.code == 4409


# --------------------------------------------------------------------------
# Safeguards: no training, no dataset regeneration, no arbitrary access.
# --------------------------------------------------------------------------


def test_streaming_never_calls_fit(client, fast_scenario, monkeypatch):
    def _forbidden_fit(self, *args, **kwargs):
        raise AssertionError("streaming must never call .fit()")

    monkeypatch.setattr(RandomForestClassifier, "fit", _forbidden_fit)

    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        for _ in range(10):
            ws.receive_json()
        ws.send_json({"action": "stop"})


def test_stream_module_never_binds_a_training_or_selection_symbol():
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
        assert not hasattr(stream_module, name)


def test_stream_module_never_imports_run_simulation_or_scenario_params_directly():
    assert not hasattr(stream_module, "run_simulation")
    assert not hasattr(stream_module, "ScenarioParams")
    assert not hasattr(stream_module, "simulate")
    assert not hasattr(stream_module, "simulate_after_stent")


def test_streaming_does_not_mutate_scenario_or_dataset_or_model_artifacts(client, fast_scenario):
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
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        # The fast scenario's full trajectory is only ~25 frames at the
        # 25 Hz emit rate -- request fewer than that so this test
        # doesn't depend on outliving natural completion, then stop
        # explicitly.
        for _ in range(10):
            ws.receive_json()
        ws.send_json({"action": "stop"})

    for p, digest_before in before.items():
        assert _sha256_of(p) == digest_before, f"{p} was modified"


def test_streaming_uses_a_real_canonical_scenario_end_to_end(client):
    # One real (non-fast) scenario, only the first few frames -- proves
    # compatibility with the real config/scenarios/severe.yaml without
    # waiting out its full 10s duration.
    session_id = _start(client, "severe")
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        for _ in range(3):
            frame = ws.receive_json()
            assert frame["t"] > 0
        ws.send_json({"action": "stop"})


# --------------------------------------------------------------------------
# Existing endpoints unaffected.
# --------------------------------------------------------------------------


def test_ml_predict_scenarios_datasets_health_still_work(client):
    from ml.stentguard_ml.features.loader import MODEL_FEATURE_COLUMNS

    assert client.post(
        "/ml/predict", json={name: 1.0 for name in MODEL_FEATURE_COLUMNS}
    ).status_code == 200
    assert client.get("/scenarios").status_code == 200
    assert client.get("/datasets").status_code == 200
    assert client.get("/health").status_code == 200


def test_start_and_stop_rest_endpoints_still_work(client, fast_scenario):
    session_id = _start(client)
    assert client.post(f"/simulation/{session_id}/stop").status_code == 200


# --------------------------------------------------------------------------
# Real-time monitoring layer: _record_monitoring_snapshot (unit-level,
# real :memory: SQLite, hand-built frames so flow_state/timing are exact
# and deterministic -- never dependent on the real ML model's actual
# classification of any particular scenario).
# --------------------------------------------------------------------------


class TestRecordMonitoringSnapshot:
    """Isolated `:memory:` DB per test (not the file's shared `client`/
    `_clear_caches` fixtures, which never touch SQLite) -- see
    `simulation_stream.py`'s own module docstring: a plain session never
    calls `get_monitoring_repository()` at all, so no other test in this
    file needs this isolation; only these do."""

    @pytest.fixture()
    def monitoring(self, monkeypatch):
        import backend.app.core.db as db_module
        from backend.app.services.monitoring_repository import MonitoringRepository, reset_monitoring_repository
        from backend.app.services.patient_repository import PatientRepository, reset_patient_repository

        monkeypatch.setattr(db_module, "DB_PATH", Path(":memory:"))
        db_module.reset_connection()
        reset_patient_repository()
        reset_monitoring_repository()
        conn = db_module.get_connection()
        patient_id = PatientRepository(conn).create("Demo", None, None, None)["patient_id"]
        repo = MonitoringRepository(conn)
        session_id = repo.create_session(patient_id, None, "severe", None)["session_id"]
        yield repo, session_id
        db_module.reset_connection()
        reset_patient_repository()
        reset_monitoring_repository()

    def _frame(self, t, flow_state=None, confidence=0.9):
        from backend.app.schemas.simulation import FlowReading, GeometrySummary, MLPredictionFrame, PressureReading, StreamFrame

        return StreamFrame(
            t=t,
            pressure=PressureReading(proximal=110.0, distal=60.0),
            flow=FlowReading(proximal=4.0, distal=4.0),
            geometry=GeometrySummary(
                baseline_radius_mm=2.0, effective_radius_mm=1.5, vessel_length_mm=40.0, stenosis_length_mm=6.0
            ),
            ml_prediction=(
                MLPredictionFrame(flow_state=flow_state, confidence=confidence, disclaimer="d")
                if flow_state
                else None
            ),
        )

    def test_no_op_when_not_monitoring_linked(self, monitoring):
        repo, session_id = monitoring
        state = stream_module._MonitoringRecordState(monitoring_session_id=None)
        stream_module._record_monitoring_snapshot(repo, state, self._frame(1.0), "random_forest_v1")
        assert repo.list_measurements(session_id) == []

    def test_records_a_measurement_from_the_real_frame_values(self, monitoring):
        repo, session_id = monitoring
        state = stream_module._MonitoringRecordState(monitoring_session_id=session_id)
        stream_module._record_monitoring_snapshot(repo, state, self._frame(1.0), "random_forest_v1")

        rows = repo.list_measurements(session_id)
        assert len(rows) == 1
        assert rows[0]["sim_time_s"] == 1.0
        assert rows[0]["pressure_mmhg"] == 110.0
        assert rows[0]["flow_ml_s"] == 4.0
        assert rows[0]["geometry_json"] is None  # never duplicated -- see module docstring

    def test_throttles_measurements_to_at_most_one_per_interval(self, monitoring):
        repo, session_id = monitoring
        state = stream_module._MonitoringRecordState(monitoring_session_id=session_id)
        # 10 ticks spanning less than one MEASUREMENT_RECORD_INTERVAL_S.
        for i in range(10):
            t = i * (stream_module.MEASUREMENT_RECORD_INTERVAL_S / 20.0)
            stream_module._record_monitoring_snapshot(repo, state, self._frame(t), "random_forest_v1")
        assert len(repo.list_measurements(session_id)) == 1

        # Crossing the interval boundary records exactly one more.
        stream_module._record_monitoring_snapshot(
            repo, state, self._frame(stream_module.MEASUREMENT_RECORD_INTERVAL_S), "random_forest_v1"
        )
        assert len(repo.list_measurements(session_id)) == 2

    def test_records_a_prediction_only_when_it_actually_changes(self, monitoring):
        repo, session_id = monitoring
        state = stream_module._MonitoringRecordState(monitoring_session_id=session_id)

        stream_module._record_monitoring_snapshot(repo, state, self._frame(1.0, "moderate", 0.7), "random_forest_v1")
        stream_module._record_monitoring_snapshot(repo, state, self._frame(2.0, "moderate", 0.7), "random_forest_v1")
        assert len(repo.list_predictions(session_id)) == 1  # unchanged -- not re-recorded

        stream_module._record_monitoring_snapshot(repo, state, self._frame(3.0, "severe", 0.85), "random_forest_v1")
        predictions = repo.list_predictions(session_id)
        assert len(predictions) == 2
        assert predictions[-1]["flow_state"] == "severe"
        assert predictions[-1]["model_version"] == "random_forest_v1"

    def test_records_a_flow_state_severe_event_only_on_transition_into_severe(self, monitoring):
        repo, session_id = monitoring
        state = stream_module._MonitoringRecordState(monitoring_session_id=session_id)

        stream_module._record_monitoring_snapshot(repo, state, self._frame(1.0, "moderate", 0.7), "random_forest_v1")
        assert repo.list_events(session_id) == []

        stream_module._record_monitoring_snapshot(repo, state, self._frame(2.0, "severe", 0.85), "random_forest_v1")
        events = repo.list_events(session_id)
        assert len(events) == 1
        assert events[0]["event_type"] == "flow_state_severe"

        # Sustained severe on the next distinct reading does not add a
        # second event -- only the transition does.
        stream_module._record_monitoring_snapshot(repo, state, self._frame(3.0, "severe", 0.90), "random_forest_v1")
        assert len(repo.list_events(session_id)) == 1

    def test_no_prediction_or_event_recorded_while_ml_prediction_is_none(self, monitoring):
        repo, session_id = monitoring
        state = stream_module._MonitoringRecordState(monitoring_session_id=session_id)
        stream_module._record_monitoring_snapshot(repo, state, self._frame(1.0), "random_forest_v1")
        assert repo.list_predictions(session_id) == []
        assert repo.list_events(session_id) == []

    def test_a_persistence_failure_never_raises_out_of_the_function(self, monitoring):
        repo, session_id = monitoring
        state = stream_module._MonitoringRecordState(monitoring_session_id="does-not-exist-in-this-db")
        # record_measurement will raise (FK violation / no such session);
        # must be swallowed, never propagated into the streaming loop.
        stream_module._record_monitoring_snapshot(repo, state, self._frame(1.0), "random_forest_v1")
