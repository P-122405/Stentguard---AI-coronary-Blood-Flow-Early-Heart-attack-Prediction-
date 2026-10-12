"""Simulated progression (time-compressed, synthetic): the step plan, the
time-varying stream, the trend, and the events it drives."""
from __future__ import annotations

import inspect
import time
from collections import deque

import pytest
from fastapi.testclient import TestClient

import backend.app.services.simulation_stream as stream_module
from backend.app.api import monitoring as monitoring_api
from backend.app.main import app
from backend.app.schemas.scenario import ScenarioConfig, StenosisConfig, StentConfig, VesselConfig
from backend.app.schemas.simulation import MLPredictionFrame, TrendFrame
from backend.app.services.comparison import DEVIATING_MAX_RATIO, WITHIN_HEALTHY_RANGE_MAX_RATIO
from backend.app.services.inference import reset_inference_service_cache
from backend.app.services.progression import (
    MAX_STEP_PP,
    TREND_ENTER_RATE_PER_S,
    TREND_EXIT_RATE_PER_S,
    TREND_WINDOW_S,
    ProgressionSpec,
    build_progression_plan,
    compute_trend,
    flow_minimum_offset_s,
    progression_sample,
    push_ratio,
    schedule_fraction,
    scheduled_effectiveness,
)
from backend.app.services.scenario_registry import reset_scenario_registry_cache
from backend.app.services.simulation_session import (
    SimulationSessionStore,
    _run_scenario,
    get_session_store,
    reset_session_store,
)
from backend.app.services.simulation_stream import reset_stream_state
from backend.app.services.vessel_geometry_payload import build_vessel_geometry_payload
from simulation.stentguard_sim.physics.stent import apply_stent

PATIENT_E = ProgressionSpec(start_effectiveness=0.90, final_effectiveness=0.25, duration_s=120.0, shape="sigmoid")
THRESHOLDS = (WITHIN_HEALTHY_RANGE_MAX_RATIO, DEVIATING_MAX_RATIO)
FRAME_DT = 0.04  # 25 Hz


def _config(effectiveness: float = 0.85) -> ScenarioConfig:
    return ScenarioConfig(
        id="test-progression",
        label="Test progression",
        vessel=VesselConfig(radius_mm=2.0, length_mm=40.0),
        stenosis=StenosisConfig(severity_pct=80.0, length_mm=6.0),
        stent=StentConfig(present=True, effectiveness=effectiveness),
        heart_rate_bpm=75.0,
        duration_s=10.0,
    )


@pytest.fixture(scope="module")
def plan_e():
    return build_progression_plan(_config(PATIENT_E.start_effectiveness), PATIENT_E, _run_scenario)


@pytest.fixture()
def client():
    for reset in (reset_session_store, reset_stream_state, reset_scenario_registry_cache, reset_inference_service_cache):
        reset()
    with TestClient(app) as c:
        yield c
    for reset in (reset_session_store, reset_stream_state, reset_scenario_registry_cache, reset_inference_service_cache):
        reset()


# --------------------------------------------------------------------------
# Schedule
# --------------------------------------------------------------------------


@pytest.mark.parametrize("shape", ["linear", "sigmoid"])
def test_schedule_runs_from_0_to_1_monotonically(shape):
    values = [schedule_fraction(shape, i / 100) for i in range(101)]
    assert values[0] == pytest.approx(0.0)
    assert values[-1] == pytest.approx(1.0)
    assert all(b >= a for a, b in zip(values, values[1:]))
    assert schedule_fraction(shape, -1) == pytest.approx(0.0)
    assert schedule_fraction(shape, 2) == pytest.approx(1.0)


def test_sigmoid_is_symmetric_and_slow_at_the_ends():
    assert schedule_fraction("sigmoid", 0.5) == pytest.approx(0.5)
    assert schedule_fraction("sigmoid", 0.1) < 0.1
    assert schedule_fraction("sigmoid", 0.9) > 0.9


def test_scheduled_effectiveness_declines_from_start_to_final():
    assert scheduled_effectiveness(PATIENT_E, 0) == pytest.approx(0.90)
    assert scheduled_effectiveness(PATIENT_E, 60) == pytest.approx(0.575)
    assert scheduled_effectiveness(PATIENT_E, 120) == pytest.approx(0.25)
    assert scheduled_effectiveness(PATIENT_E, 500) == pytest.approx(0.25)


# --------------------------------------------------------------------------
# Plan
# --------------------------------------------------------------------------


def test_plan_steps_change_narrowing_by_at_most_one_point_and_end_at_the_final_value(plan_e):
    residuals = [step.result.scenario.stenosis_percentage for step in plan_e.steps]
    assert residuals[0] == pytest.approx(8.0)
    assert residuals[-1] == pytest.approx(60.0)
    assert max(abs(b - a) for a, b in zip(residuals, residuals[1:])) <= MAX_STEP_PP + 1e-9
    assert all(b >= a for a, b in zip(residuals, residuals[1:]))
    # Each step's recorded narrowing is what the simulator actually ran.
    for step in plan_e.steps:
        assert step.residual_stenosis_pct == pytest.approx(step.result.scenario.stenosis_percentage)
        assert step.residual_stenosis_pct == pytest.approx(apply_stent(80.0, step.effectiveness))


def test_plan_step_zero_is_exactly_the_run_without_a_progression(plan_e):
    plain = _run_scenario(_config(PATIENT_E.start_effectiveness))
    assert plan_e.steps[0].result.pressure == plain.pressure
    assert plan_e.steps[0].result.velocity.stenosis == plain.velocity.stenosis


def test_steps_switch_only_at_heartbeat_boundaries_taken_at_the_flow_minimum(plan_e):
    period = plan_e.period_s
    first = plan_e.steps[0].result
    assert plan_e.beat_offset_s == pytest.approx(flow_minimum_offset_s(first, period))
    n = round(period / 0.01)
    assert first.flow[round(plan_e.beat_offset_s / 0.01)] == pytest.approx(min(first.flow[:n]))
    for j, step in enumerate(plan_e.steps[1:]):
        assert step.start_s == pytest.approx(plan_e.beat_offset_s + j * period)


def test_a_schedule_too_fast_for_one_point_per_beat_is_stretched_not_jumped():
    spec = ProgressionSpec(start_effectiveness=0.85, final_effectiveness=0.05, duration_s=30.0, shape="linear")
    plan = build_progression_plan(_config(), spec, _run_scenario)
    residuals = [step.residual_stenosis_pct for step in plan.steps]
    assert max(abs(b - a) for a, b in zip(residuals, residuals[1:])) == pytest.approx(MAX_STEP_PP)
    assert residuals[-1] == pytest.approx(76.0)
    assert plan.final_step_start_s > spec.duration_s


def test_precomputing_patient_e_progression_is_fast():
    t0 = time.perf_counter()
    build_progression_plan(_config(PATIENT_E.start_effectiveness), PATIENT_E, _run_scenario)
    assert time.perf_counter() - t0 < 5.0  # ~0.15 s measured


def test_the_monitoring_start_route_runs_in_the_threadpool_not_on_the_event_loop():
    # FastAPI runs a plain `def` route in its threadpool, so precomputing a
    # progression there never blocks the event loop.
    assert not inspect.iscoroutinefunction(monitoring_api.start_monitoring_session)


# --------------------------------------------------------------------------
# Streaming position, continuity, reference
# --------------------------------------------------------------------------


def _values(plan, elapsed):
    k, idx, t_wire = progression_sample(plan, elapsed)
    r = plan.steps[k].result
    return k, idx, t_wire, r.pressure[idx], r.velocity.stenosis[idx]


def test_wire_time_increases_monotonically_through_every_step(plan_e):
    times = [progression_sample(plan_e, i * FRAME_DT + 0.013)[2] for i in range(int(190 / FRAME_DT))]
    assert all(b > a for a, b in zip(times, times[1:]))


def test_the_progression_holds_at_the_final_value(plan_e):
    k_end = progression_sample(plan_e, plan_e.final_step_start_s + 1)[0]
    assert k_end == len(plan_e.steps) - 1
    assert progression_sample(plan_e, 3600)[0] == k_end
    assert plan_e.is_active(k_end) is False
    assert plan_e.fraction_complete(k_end) == pytest.approx(1.0)
    assert plan_e.fraction_complete(0) == pytest.approx(0.0)


@pytest.mark.parametrize("quantity", [3, 4], ids=["pressure", "velocity_at_narrowing"])
def test_jump_at_a_step_switch_is_no_larger_than_the_largest_jump_inside_a_heartbeat(plan_e, quantity):
    """Frames 40 ms apart, at every 10 ms phase, through the whole
    progression: each frame-to-frame jump across a step switch is no
    larger than the largest frame-to-frame jump inside a heartbeat of the
    step being switched to."""
    period = plan_e.period_s
    inside_by_step: dict[int, float] = {}
    crossings: list[tuple[int, float]] = []
    for phase in range(4):
        prev = _values(plan_e, phase * 0.01)
        n = 1
        while True:
            elapsed = phase * 0.01 + n * FRAME_DT
            if elapsed > plan_e.final_step_start_s + 2 * period:
                break
            cur = _values(plan_e, elapsed)
            jump = abs(cur[quantity] - prev[quantity])
            if cur[0] == prev[0]:
                inside_by_step[cur[0]] = max(inside_by_step.get(cur[0], 0.0), jump)
            else:
                crossings.append((cur[0], jump))
            prev = cur
            n += 1
    assert len(crossings) >= len(plan_e.steps) - 1
    for k, jump in crossings:
        assert jump <= inside_by_step[k], (k, jump, inside_by_step[k])


def _frame_at(session, plan, elapsed, history=None, ml=(None, True), previous="stable"):
    """Build a frame the way the stream loop does for a progressive session."""
    k, idx, t_wire = progression_sample(plan, elapsed)
    step = plan.steps[k]
    view = stream_module._StepView(step.result, session.reference_result, step.effectiveness, session.session_id)
    frame = stream_module._build_frame(view, idx, t_wire, ml, build_vessel_geometry_payload(view))
    if history is not None:
        push_ratio(history, t_wire, frame.comparison.pressure_drop_ratio)
        trend = compute_trend(history, THRESHOLDS, previous)
        frame.comparison.trend = TrendFrame(**trend.__dict__)
    frame.comparison.progression = stream_module._progression_frame(plan, k)
    return frame


def test_the_healthy_reference_stays_constant_while_the_patient_changes(plan_e):
    session = SimulationSessionStore().start(_config(PATIENT_E.start_effectiveness), progression=PATIENT_E)
    reference = session.reference_result
    patient_drops = set()
    for elapsed in (0.3, 20.3, 40.3, 60.3, 80.3, 100.3):
        frame = _frame_at(session, session.progression, elapsed)
        idx = round((elapsed % 0.8) / 0.01)
        assert frame.reference.pressure.proximal == reference.pressure[idx]
        assert frame.reference.velocity.stenosis_m_s == reference.velocity.stenosis[idx]
        assert frame.reference.geometry.effective_radius_mm == pytest.approx(2.0)
        assert frame.comparison.reference_pressure_drop_mmhg == reference.pressure_drop.total[idx]
        patient_drops.add(round(frame.comparison.patient_pressure_drop_mmhg, 6))
    assert len(patient_drops) == 6  # the patient did change at the same phase


def test_frames_report_the_progression_and_the_vessel_tightens(plan_e):
    session = SimulationSessionStore().start(_config(PATIENT_E.start_effectiveness), progression=PATIENT_E)
    early = _frame_at(session, session.progression, 0.3)  # before the first switch at 0.6 s
    late = _frame_at(session, session.progression, 150.0)
    assert early.comparison.progression.residual_stenosis_pct == pytest.approx(8.0)
    assert early.comparison.progression.active is True
    assert early.comparison.progression.label == "Simulated progression (time-compressed, synthetic)"
    assert late.comparison.progression.residual_stenosis_pct == pytest.approx(60.0)
    assert late.comparison.progression.active is False
    assert late.comparison.progression.fraction_complete == pytest.approx(1.0)
    assert late.geometry.effective_radius_mm < early.geometry.effective_radius_mm
    assert late.comparison.summary.patient_min_lumen_diameter_mm == pytest.approx(1.6)
    assert late.comparison.pressure_drop_ratio > early.comparison.pressure_drop_ratio


# --------------------------------------------------------------------------
# Trend
# --------------------------------------------------------------------------


def test_trend_of_a_steadily_rising_ratio_extrapolates_to_the_next_threshold():
    history = [(t, 1.5 + 0.05 * t) for t in range(0, 11)]  # 1.5 -> 2.0 over 10 s
    trend = compute_trend(history, THRESHOLDS)
    assert trend.direction == "rising"
    assert trend.rate_per_s == pytest.approx(0.05)
    assert trend.window_s == pytest.approx(10.0)
    assert trend.next_threshold == DEVIATING_MAX_RATIO
    assert trend.seconds_to_next_threshold == pytest.approx((3.25 - 2.0) / 0.05)


def test_trend_below_the_first_threshold_targets_it():
    trend = compute_trend([(0.0, 1.0), (10.0, 1.05)], THRESHOLDS)
    assert trend.next_threshold == WITHIN_HEALTHY_RANGE_MAX_RATIO
    assert trend.seconds_to_next_threshold == pytest.approx((1.08 - 1.05) / 0.005)


@pytest.mark.parametrize(
    "history, direction",
    [
        ([(0.0, 2.0), (10.0, 2.0)], "stable"),
        ([(0.0, 2.0), (10.0, 2.005)], "stable"),  # 0.0005/s, below the stable band
        ([(0.0, 2.0), (10.0, 1.5)], "falling"),
    ],
)
def test_trend_reports_no_estimate_when_stable_or_falling(history, direction):
    trend = compute_trend(history, THRESHOLDS)
    assert trend.direction == direction
    assert trend.seconds_to_next_threshold is None


def test_trend_reports_no_estimate_in_the_top_band():
    trend = compute_trend([(0.0, 4.0), (10.0, 4.5)], THRESHOLDS)
    assert trend.direction == "rising"
    assert trend.next_threshold is None
    assert trend.seconds_to_next_threshold is None


def test_trend_label_has_hysteresis_and_changes_at_most_once_for_a_rate_hovering_at_the_threshold():
    # The rate oscillates +-20% around the enter threshold, every frame.
    assert TREND_EXIT_RATE_PER_S == pytest.approx(TREND_ENTER_RATE_PER_S / 2)
    history: deque = deque()
    ratio, t, direction = 1.0, 0.0, "stable"
    labels = []
    for n in range(1, 600):
        rate = TREND_ENTER_RATE_PER_S * (1.2 if n % 2 else 0.8)
        t += FRAME_DT
        ratio += rate * FRAME_DT
        push_ratio(history, t, ratio)
        direction = compute_trend(history, THRESHOLDS, direction).direction
        labels.append(direction)
    changes = sum(a != b for a, b in zip(labels, labels[1:]))
    assert changes <= 1
    # Without hysteresis the same input flips the label every frame once
    # the window is short enough to see the oscillation.
    flicker = [compute_trend([(0.0, 1.0), (1.0, 1.0 + TREND_ENTER_RATE_PER_S * f)], THRESHOLDS).direction
               for f in (1.2, 0.8, 1.2, 0.8)]
    assert flicker == ["rising", "stable", "rising", "stable"]
    held = []
    direction = "stable"
    for f in (1.2, 0.8, 1.2, 0.8):
        direction = compute_trend([(0.0, 1.0), (1.0, 1.0 + TREND_ENTER_RATE_PER_S * f)], THRESHOLDS, direction).direction
        held.append(direction)
    assert held == ["rising"] * 4


def test_trend_returns_to_stable_only_below_half_the_threshold():
    def at(rate, previous):
        return compute_trend([(0.0, 1.0), (1.0, 1.0 + rate)], THRESHOLDS, previous).direction

    assert at(0.6 * TREND_ENTER_RATE_PER_S, "rising") == "rising"
    assert at(0.4 * TREND_ENTER_RATE_PER_S, "rising") == "stable"
    assert at(-0.6 * TREND_ENTER_RATE_PER_S, "falling") == "falling"
    assert at(-0.4 * TREND_ENTER_RATE_PER_S, "falling") == "stable"
    assert at(0.6 * TREND_ENTER_RATE_PER_S, "stable") == "stable"
    assert at(-1.2 * TREND_ENTER_RATE_PER_S, "rising") == "falling"


def test_trend_needs_at_least_a_heartbeat_of_history():
    assert compute_trend([], THRESHOLDS).direction == "stable"
    assert compute_trend([(0.0, 1.0)], THRESHOLDS).direction == "stable"
    short = compute_trend([(0.0, 1.0), (0.4, 2.0)], THRESHOLDS)
    assert short.direction == "stable"
    assert short.rate_per_s == 0.0


def test_ratio_history_keeps_only_the_last_ten_seconds():
    history: deque = deque()
    for i in range(300):
        push_ratio(history, i * 0.1, 1.0 + i * 0.001)
    assert history[-1][0] - history[0][0] <= TREND_WINDOW_S + 1e-9
    assert history[-1][0] - history[0][0] == pytest.approx(TREND_WINDOW_S)


# --------------------------------------------------------------------------
# Events: status changes, trend warnings, severe
# --------------------------------------------------------------------------


class _FakeMonitoring:
    def __init__(self):
        self.events: list[dict] = []

    def record_measurement(self, **_):
        pass

    def record_prediction(self, **_):
        pass

    def record_event(self, **kwargs):
        self.events.append(kwargs)


def _run_events(spec: ProgressionSpec, until_s: float, ml_for=None):
    session = SimulationSessionStore().start(_config(spec.start_effectiveness), progression=spec)
    monitoring = _FakeMonitoring()
    state = stream_module._MonitoringRecordState(monitoring_session_id="m1")
    history: deque = deque()
    statuses = []
    n = 1
    while n * FRAME_DT <= until_s:
        elapsed = n * FRAME_DT
        ml = ml_for(session.progression, elapsed) if ml_for else (None, True)
        previous = frame.comparison.trend.direction if n > 1 else "stable"
        frame = _frame_at(session, session.progression, elapsed, history, ml, previous)
        stream_module._record_monitoring_snapshot(monitoring, state, frame, "test-model")
        if not statuses or statuses[-1] != frame.comparison.status:
            statuses.append(frame.comparison.status)
        n += 1
    return monitoring.events, statuses


def test_one_status_event_per_threshold_crossing_and_one_trend_warning_per_threshold():
    # 0.95 -> 0.05 crosses both thresholds: 4% -> 76% narrowing.
    spec = ProgressionSpec(start_effectiveness=0.95, final_effectiveness=0.05, duration_s=60.0, shape="linear")
    events, statuses = _run_events(spec, until_s=80.0)
    assert statuses == ["within healthy range", "deviating", "significantly deviating"]
    status_events = [e for e in events if e["event_type"] == "comparison_status_changed"]
    assert [e["severity"] for e in status_events] == ["warning", "critical"]
    warnings = [e for e in events if e["event_type"] == "trend_warning"]
    assert len(warnings) == 2
    assert "1.08" in warnings[0]["message"] and "3.25" in warnings[1]["message"]
    assert all("linear estimate" in e["message"] for e in warnings)
    # Each trend warning precedes the crossing it warns about.
    order = [e["event_type"] for e in events]
    assert order.index("trend_warning") < order.index("comparison_status_changed")


def test_patient_e_starts_within_range_and_crosses_both_thresholds_live():
    events, statuses = _run_events(PATIENT_E, until_s=150.0)
    assert statuses == ["within healthy range", "deviating", "significantly deviating"]
    status_events = [e for e in events if e["event_type"] == "comparison_status_changed"]
    # No event for the starting status; one for each crossing, 1.08 then 3.25.
    assert [e["severity"] for e in status_events] == ["warning", "critical"]
    # One trend warning ahead of each threshold.
    warnings = [e for e in events if e["event_type"] == "trend_warning"]
    assert len(warnings) == 2
    assert "1.08" in warnings[0]["message"] and "3.25" in warnings[1]["message"]


def test_the_severe_ml_event_still_fires_when_a_progression_reaches_the_severe_class():
    spec = ProgressionSpec(start_effectiveness=0.6, final_effectiveness=0.05, duration_s=40.0, shape="linear")

    def ml_for(plan, elapsed):
        narrowing = plan.steps[plan.step_index_at(elapsed)].residual_stenosis_pct
        flow_state = "severe" if narrowing >= 70 else "moderate" if narrowing >= 50 else "mild"
        return MLPredictionFrame(flow_state=flow_state, confidence=0.9), True

    events, _ = _run_events(spec, until_s=60.0, ml_for=ml_for)
    assert len([e for e in events if e["event_type"] == "flow_state_severe"]) == 1


# --------------------------------------------------------------------------
# ML on progression steps
# --------------------------------------------------------------------------


def test_progression_window_index_follows_the_same_cadence_as_a_plain_session():
    assert stream_module._progression_window_index(3.1, 0.8) is None
    assert stream_module._progression_window_index(3.2, 0.8) == 0
    assert stream_module._progression_window_index(4.0, 0.8) == 1
    assert stream_module._progression_window_index(100.0, 0.8) == 121


def test_ml_scores_each_progression_step_on_its_own_narrowing(plan_e, client):
    from backend.app.services.inference import get_inference_service

    service = get_inference_service()
    early = stream_module._score_progression_step(plan_e.steps[0], "t", service)[0]
    late = stream_module._score_progression_step(plan_e.steps[-1], "t", service)[0]
    assert early is not None and late is not None
    assert early.flow_state != late.flow_state
    assert late.flow_state == "moderate"


# --------------------------------------------------------------------------
# Live stream: pause/resume, and a stent without a progression
# --------------------------------------------------------------------------


def test_pause_pauses_the_progression_and_resume_continues_from_the_same_point(client):
    spec = ProgressionSpec(start_effectiveness=0.85, final_effectiveness=0.25, duration_s=30.0, shape="linear")
    session = get_session_store().start(_config(), progression=spec)
    with client.websocket_connect(f"/simulation/{session.session_id}/stream") as ws:
        before = None
        while before is None or before["t"] < 2.5:
            before = ws.receive_json()
        ws.send_json({"action": "pause"})
        time.sleep(1.5)
        ws.send_json({"action": "resume"})
        after = ws.receive_json()
        while after["t"] <= before["t"]:  # a frame already in flight at the pause
            after = ws.receive_json()
        ws.send_json({"action": "stop"})
    # Simulated time, and the progression with it, resumes where it paused.
    assert after["t"] - before["t"] < 0.5
    p_before = before["comparison"]["progression"]
    p_after = after["comparison"]["progression"]
    assert p_after["residual_stenosis_pct"] - p_before["residual_stenosis_pct"] <= MAX_STEP_PP
    assert p_after["fraction_complete"] >= p_before["fraction_complete"]


def test_a_stent_without_a_progression_streams_exactly_as_before(client):
    session = get_session_store().start(_config())
    assert session.progression is None
    with client.websocket_connect(f"/simulation/{session.session_id}/stream") as ws:
        frames = [ws.receive_json() for _ in range(30)]
        ws.send_json({"action": "stop"})
    plain = _run_scenario(_config())
    for frame in frames:
        idx = round(frame["t"] / 0.01)
        assert frame["pressure"]["proximal"] == plain.pressure[idx]
        assert frame["comparison"]["progression"] is None
        assert frame["comparison"]["trend"]["direction"] == "stable"
        assert frame["comparison"]["trend"]["seconds_to_next_threshold"] is None


def test_starting_monitoring_for_seeded_patient_e_builds_its_progression(monkeypatch):
    from pathlib import Path

    import backend.app.core.db as db_module
    import scripts.seed_demo_patients as seed
    from backend.app.services.monitoring_repository import reset_monitoring_repository
    from backend.app.services.patient_repository import reset_patient_repository
    from backend.app.services.procedure_repository import reset_procedure_repository
    from backend.app.services.vessel_repository import reset_vessel_repository

    resets = (db_module.reset_connection, reset_patient_repository, reset_procedure_repository,
              reset_vessel_repository, reset_monitoring_repository, reset_session_store, reset_stream_state)
    monkeypatch.setattr(db_module, "DB_PATH", Path(":memory:"))
    for reset in resets:
        reset()
    try:
        seed.seed_demo_patients(db_module.get_connection())
        with TestClient(app) as client:
            overview = client.get("/monitoring/patient-overview").json()["patients"]
            e = next(p for p in overview if p["label"].startswith("Patient E"))
            assert (e["progression_final_effectiveness"], e["progression_duration_s"], e["progression_shape"]) == (
                0.25, 120.0, "sigmoid")
            created = client.post("/monitoring/sessions", json={
                "patient_id": e["patient_id"], "procedure_id": e["procedure_id"], "vessel_id": e["vessel_id"]}).json()
            started = client.post(f"/monitoring/sessions/{created['session_id']}/start").json()
            plan = get_session_store().get(started["simulation_session_id"]).progression
            assert plan is not None
            assert plan.steps[0].residual_stenosis_pct == pytest.approx(8.0)
            assert plan.steps[-1].residual_stenosis_pct == pytest.approx(60.0)
            # Patients A-D still start without one.
            a = next(p for p in overview if p["label"].startswith("Patient A"))
            created_a = client.post("/monitoring/sessions", json={
                "patient_id": a["patient_id"], "procedure_id": a["procedure_id"], "vessel_id": a["vessel_id"]}).json()
            started_a = client.post(f"/monitoring/sessions/{created_a['session_id']}/start").json()
            assert get_session_store().get(started_a["simulation_session_id"]).progression is None
    finally:
        for reset in resets:
            reset()
