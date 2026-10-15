"""Server-side session runner: one loop per session, shared by its viewers.

The stream loop runs as a task owned by ``SessionRunner``, not by a WebSocket.
These tests check the sharing rules: viewers receive the same frames, monitoring
is recorded once, pause and stop act on the runner, and the session stops when
the last viewer leaves.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services import simulation_stream
from backend.app.schemas.scenario import ScenarioConfig, StenosisConfig, StentConfig, VesselConfig
from backend.app.services.scenario_registry import get_scenario_registry, reset_scenario_registry_cache
from backend.app.services.simulation_session import get_session_store, reset_session_store
from backend.app.services.simulation_stream import reset_stream_state
from backend.app.services.inference import reset_inference_service_cache

FAST_ID = "runner-test-scenario"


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
    config = ScenarioConfig(
        id=FAST_ID,
        label="Runner test scenario",
        vessel=VesselConfig(radius_mm=2.0, length_mm=40.0),
        stenosis=StenosisConfig(severity_pct=55.0, length_mm=6.0),
        stent=StentConfig(present=False),
        heart_rate_bpm=600.0,
        duration_s=1.0,
    )
    get_scenario_registry()[config.id] = config
    return config


def _start(client) -> str:
    return client.post("/simulation/start", json={"scenario_id": FAST_ID}).json()["session_id"]


def test_two_viewers_receive_the_same_frames(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as first:
        with client.websocket_connect(f"/simulation/{session_id}/stream") as second:
            first_frames = [first.receive_json() for _ in range(5)]
            second_frames = [second.receive_json() for _ in range(5)]
    by_t = {frame["t"]: frame for frame in first_frames}
    overlap = [frame for frame in second_frames if frame["t"] in by_t]
    assert overlap, "the second viewer should share at least one frame with the first"
    for frame in overlap:
        assert frame == by_t[frame["t"]]


def test_frames_are_computed_once_however_many_viewers(client, fast_scenario, monkeypatch):
    calls = {"n": 0}
    real_build = simulation_stream._build_frame

    def counting_build(*args, **kwargs):
        calls["n"] += 1
        return real_build(*args, **kwargs)

    monkeypatch.setattr(simulation_stream, "_build_frame", counting_build)
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as first:
        with client.websocket_connect(f"/simulation/{session_id}/stream") as second:
            seen = 0
            for _ in range(6):
                first.receive_json()
                second.receive_json()
                seen += 1
            computed = calls["n"]
    # One loop: each frame is built once, not once per viewer. Allow a few frames of slack
    # for frames built between the last read and the close.
    assert computed <= seen + 4, f"built {computed} frames for {seen} frames delivered to two viewers"


def test_second_viewer_attaches_to_the_running_runner(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as first:
        first.receive_json()
        runner = simulation_stream._runners[session_id]
        with client.websocket_connect(f"/simulation/{session_id}/stream") as second:
            second.receive_json()
            assert simulation_stream._runners[session_id] is runner
            assert runner.viewer_count == 2


def test_last_viewer_disconnect_stops_the_session(client, fast_scenario):
    session_id = _start(client)
    store = get_session_store()
    with client.websocket_connect(f"/simulation/{session_id}/stream") as first:
        with client.websocket_connect(f"/simulation/{session_id}/stream") as second:
            first.receive_json()
            second.receive_json()
        # The second viewer left; one viewer remains, so the session keeps running.
        assert store.get(session_id).status.value == "running"
    # Leaving the first viewer too stops the session.
    assert store.get(session_id).status.value == "stopped"


def test_pause_and_resume_act_on_the_runner_for_every_viewer(client, fast_scenario):
    session_id = _start(client)
    with client.websocket_connect(f"/simulation/{session_id}/stream") as first:
        with client.websocket_connect(f"/simulation/{session_id}/stream") as second:
            first.receive_json()
            second.receive_json()
            runner = simulation_stream._runners[session_id]
            assert runner._not_paused.is_set()
            first.send_json({"action": "pause"})
            _wait_until(lambda: not runner._not_paused.is_set())
            # Paused for both viewers: a resume from the other viewer resumes the one runner.
            second.send_json({"action": "resume"})
            _wait_until(lambda: runner._not_paused.is_set())
            second.receive_json()
            first.receive_json()
            first.send_json({"action": "stop"})


def _wait_until(predicate, timeout_s: float = 2.0) -> None:
    import time

    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError("condition not met in time")
