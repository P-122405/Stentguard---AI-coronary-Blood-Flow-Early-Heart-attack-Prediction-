"""Patient detail history: the rolling series each simulation session keeps (full-resolution samples for
5 minutes, one point per second up to 30 minutes, and one aggregate per cardiac cycle), the single publish
clock, and the `GET /simulation/{id}/history` endpoint that serves it."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services import simulation_stream
from backend.app.services.simulation_session import SessionNotFoundError, get_session_store
from backend.app.services.simulation_stream import (
    HISTORY_FULL_RES_S,
    HISTORY_INTERVAL_S,
    HISTORY_WINDOW_S,
    SessionRunner,
    history_point_from_frame,
)


def _frame(t: float, ratio: float = 1.5) -> dict:
    """The few fields of a published frame the history reads."""
    return {
        "t": t,
        "flow": {"proximal": 2.0, "distal": 2.0},
        "velocity": {"baseline_m_s": 0.1, "stenosis_m_s": 0.4},
        "reference": {
            "flow": {"proximal": 2.0, "distal": 2.0},
            "velocity": {"baseline_m_s": 0.1, "stenosis_m_s": 0.2},
        },
        "comparison": {
            "patient_pressure_drop_mmhg": 12.0 * ratio,
            "reference_pressure_drop_mmhg": 12.0,
            "pressure_drop_ratio": ratio,
            "status": "deviating",
            "ml_flow_state": "mild",
            "ml_agrees_with_status": True,
        },
    }


def _publish_all(runner: SessionRunner, frames: list[dict]) -> None:
    async def go() -> None:
        for frame in frames:
            await runner._publish(frame)

    asyncio.run(go())


class _Store:
    """Stands in for the session store: one session at the given heart rate."""

    def __init__(self, heart_rate_bpm: float) -> None:
        self._hr = heart_rate_bpm

    def get(self, session_id: str):
        return SimpleNamespace(result=SimpleNamespace(scenario=SimpleNamespace(heart_rate_bpm=self._hr)))


def test_a_point_copies_the_frame_values_and_carries_the_publish_time():
    point = history_point_from_frame(_frame(3.0, ratio=2.0), wall_time=1_700_000_000.0)
    assert point["t"] == 3.0
    assert point["at"].startswith("2023-11-14T22:13:20")
    assert point["patient_pressure_drop_mmhg"] == 24.0
    assert point["reference_pressure_drop_mmhg"] == 12.0
    assert point["pressure_drop_ratio"] == 2.0
    assert point["status"] == "deviating"
    assert point["ml_flow_state"] == "mild"
    assert point["ml_agrees_with_status"] is True
    assert point["patient_velocity_m_s"] == 0.4
    assert point["reference_velocity_m_s"] == 0.2


def test_a_frame_without_a_reference_is_not_recorded():
    frame = _frame(1.0)
    del frame["comparison"]
    assert history_point_from_frame(frame, wall_time=0.0) is None


def test_the_runner_samples_about_four_points_a_second_of_simulated_time():
    runner = SessionRunner("s-sample", store=None)  # type: ignore[arg-type]
    _publish_all(runner, [_frame(t) for t in (0.0, 0.1, 0.2, 0.25, 0.3, 0.5, 0.6)])
    assert [p["t"] for p in runner.history_points()] == [0.0, 0.25, 0.5]


def test_every_frame_gets_the_one_publish_clock_and_no_beat_without_a_session():
    runner = SessionRunner("s-clock", store=None)  # type: ignore[arg-type]
    frame = _frame(0.0)
    _publish_all(runner, [frame])
    assert frame["published_at"].endswith("+00:00")
    assert runner.history_points()[0]["at"] == frame["published_at"]
    assert frame["beat"] is None


def test_a_coarse_point_pairs_its_simulated_time_with_the_publish_time_of_its_first_sample():
    from backend.app.services.simulation_stream import _mean_point

    samples = [
        {"t": 10.0, "at": "2026-10-19T10:00:10.100+00:00", "status": "deviating", "ml_flow_state": None,
         "ml_agrees_with_status": None, **{k: 1.0 for k in simulation_stream._MEAN_KEYS}},
        {"t": 10.25, "at": "2026-10-19T10:00:10.350+00:00", "status": "deviating", "ml_flow_state": None,
         "ml_agrees_with_status": None, **{k: 3.0 for k in simulation_stream._MEAN_KEYS}},
    ]
    point = _mean_point(samples)
    assert point["t"] == 10.0
    assert point["at"] == "2026-10-19T10:00:10.100+00:00"
    assert point["pressure_drop_ratio"] == 2.0


def test_samples_are_full_resolution_for_five_minutes_then_one_point_a_second():
    runner = SessionRunner("s-tiers", store=None)  # type: ignore[arg-type]
    total_s = 700.0
    _publish_all(runner, [_frame(k * 0.05) for k in range(int(total_s / 0.05))])
    points = runner.history_points()
    newest = points[-1]["t"]
    recent = [p for p in points if newest - p["t"] <= HISTORY_FULL_RES_S]
    older = [p for p in points if newest - p["t"] > HISTORY_FULL_RES_S]
    # Full resolution: about 4 points a second in the newest five minutes.
    recent_gaps = [b["t"] - a["t"] for a, b in zip(recent, recent[1:])]
    assert recent_gaps and max(recent_gaps) <= HISTORY_INTERVAL_S + 1e-9
    # Older data: about one point a second.
    older_gaps = [b["t"] - a["t"] for a, b in zip(older, older[1:])]
    assert older and min(older_gaps) >= 0.99
    assert max(older_gaps) <= 1.01 + 1e-9


def test_memory_is_bounded_by_the_thirty_minute_window():
    runner = SessionRunner("s-cap", store=None)  # type: ignore[arg-type]
    _publish_all(runner, [_frame(k * 0.25) for k in range(int(3600 / 0.25))])  # an hour of frames
    points = runner.history_points()
    newest = points[-1]["t"]
    assert newest - points[0]["t"] <= HISTORY_WINDOW_S
    # 5 minutes at 4 a second, plus at most one point a second for the rest of the 30 minutes.
    assert len(points) <= (HISTORY_FULL_RES_S / HISTORY_INTERVAL_S) + (HISTORY_WINDOW_S - HISTORY_FULL_RES_S) + 2


def test_a_beat_summarises_one_cardiac_cycle_with_mean_min_and_max():
    runner = SessionRunner("s-beats", store=_Store(heart_rate_bpm=60))  # type: ignore[arg-type]  # 1 s per beat
    frames = []
    for k in range(50):  # 5 s at 10 frames a second
        t = k * 0.1
        frames.append(_frame(t, ratio=1.0 + k * 0.01))
    _publish_all(runner, frames)
    beats = list(runner.beats)
    assert [b["index"] for b in beats] == [0, 1, 2, 3]  # beat 4 is still open
    first = beats[0]
    assert first["sample_count"] == 10
    assert first["t"] == 0.5
    assert first["patient_pressure_drop_mmhg_min"] <= first["patient_pressure_drop_mmhg_mean"] <= first["patient_pressure_drop_mmhg_max"]
    assert first["patient_pressure_drop_mmhg_min"] == 12.0 * 1.0
    assert abs(first["patient_pressure_drop_mmhg_max"] - 12.0 * 1.09) < 1e-9


def test_the_latest_completed_beat_rides_on_every_published_frame():
    runner = SessionRunner("s-latest", store=_Store(heart_rate_bpm=60))  # type: ignore[arg-type]
    frames = [_frame(k * 0.1) for k in range(25)]
    _publish_all(runner, frames)
    assert frames[-1]["beat"] is not None
    assert frames[-1]["beat"]["index"] == 1  # beat 0 finished at t=1.0, beat 1 at t=2.0
    assert runner.latest_beat is frames[-1]["beat"] or runner.latest_beat == frames[-1]["beat"]


class _FakeStore:
    def __init__(self, known: set[str]) -> None:
        self._known = known

    def get(self, session_id: str):
        if session_id not in self._known:
            raise SessionNotFoundError(session_id)
        return object()


def _client_with(known: set[str]) -> TestClient:
    app.dependency_overrides[get_session_store] = lambda: _FakeStore(known)
    return TestClient(app)


def test_history_404s_for_an_unknown_session():
    try:
        with _client_with(set()) as client:
            response = client.get("/simulation/no-such-session/history")
        assert response.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_history_returns_the_window_oldest_first_with_beats():
    runner = SessionRunner("s-http", store=_Store(heart_rate_bpm=60))  # type: ignore[arg-type]
    _publish_all(runner, [_frame(k * 0.25) for k in range(800)])  # 200 simulated seconds
    simulation_stream._runners["s-http"] = runner
    try:
        with _client_with({"s-http"}) as client:
            response = client.get("/simulation/s-http/history", params={"window_s": 60})
        body = response.json()
        assert response.status_code == 200
        assert body["sample_interval_s"] == HISTORY_INTERVAL_S
        points = body["points"]
        assert points[-1]["t"] == 799 * HISTORY_INTERVAL_S  # the newest sample is always kept
        assert all(points[i]["t"] < points[i + 1]["t"] for i in range(len(points) - 1))
        assert points[-1]["t"] - points[0]["t"] <= 60
        beats = body["beats"]
        assert beats and all(beats[-1]["t"] - b["t"] <= 60 for b in beats)
    finally:
        app.dependency_overrides.clear()
        simulation_stream._runners.pop("s-http", None)


def test_history_is_empty_for_a_session_with_no_runner_yet():
    try:
        with _client_with({"s-idle"}) as client:
            response = client.get("/simulation/s-idle/history")
        assert response.status_code == 200
        assert response.json()["points"] == []
        assert response.json()["beats"] == []
    finally:
        app.dependency_overrides.clear()
