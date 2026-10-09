"""Monitoring redesign: healthy reference + comparison block in every
StreamFrame (backend/app/services/healthy_reference.py, comparison.py,
simulation_stream.py)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import backend.app.services.simulation_stream as stream_module
from backend.app.main import app
from backend.app.schemas.scenario import ScenarioConfig, StenosisConfig, StentConfig, VesselConfig
from backend.app.services.comparison import (
    DEVIATING_MAX_RATIO,
    STATUS_DEVIATING,
    STATUS_SIGNIFICANTLY_DEVIATING,
    STATUS_WITHIN_HEALTHY_RANGE,
    WITHIN_HEALTHY_RANGE_MAX_RATIO,
    difference,
    status_for_pressure_drop_ratio,
)
from backend.app.services.healthy_reference import REFERENCE_LABEL, healthy_reference_config
from backend.app.services.inference import reset_inference_service_cache
from backend.app.services.scenario_registry import get_scenario_registry, reset_scenario_registry_cache
from backend.app.services.simulation_session import (
    SimulationSessionStore,
    get_session_store,
    reset_session_store,
)
from backend.app.services.simulation_stream import reset_stream_state
from backend.app.services.vessel_geometry_payload import (
    build_reference_vessel_geometry_payload,
    build_vessel_geometry_payload,
)
from simulation.stentguard_sim.scenarios.presets import simulate, simulate_after_stent


@pytest.fixture()
def client():
    reset_session_store()
    reset_stream_state()
    reset_scenario_registry_cache()
    reset_inference_service_cache()
    with TestClient(app) as c:
        yield c
    reset_session_store()
    reset_stream_state()
    reset_scenario_registry_cache()
    reset_inference_service_cache()


def _stented_config(effectiveness: float = 0.6) -> ScenarioConfig:
    return ScenarioConfig(
        id="test-stented-patient",
        label="Test stented patient",
        vessel=VesselConfig(radius_mm=2.0, length_mm=40.0),
        stenosis=StenosisConfig(severity_pct=80.0, length_mm=6.0),
        stent=StentConfig(present=True, effectiveness=effectiveness),
        heart_rate_bpm=75.0,
        duration_s=10.0,
    )


def _frame(session, idx: int):
    return stream_module._build_frame(
        session,
        idx,
        session.result.time[idx],
        (None, True),
        build_vessel_geometry_payload(session),
        build_reference_vessel_geometry_payload(session.reference_result),
    )


# --------------------------------------------------------------------------
# Healthy reference config and run.
# --------------------------------------------------------------------------


def test_reference_config_keeps_the_vessel_and_conditions_and_removes_lesion_and_stent():
    config = _stented_config()
    reference = healthy_reference_config(config)
    assert reference.vessel == config.vessel
    assert reference.heart_rate_bpm == config.heart_rate_bpm
    assert reference.duration_s == config.duration_s
    assert reference.stenosis.severity_pct == 0.0
    assert reference.stent.present is False
    assert reference.stent.effectiveness is None
    assert reference.label == REFERENCE_LABEL == "Healthy reference (simulated)"


def test_every_session_gets_a_reference_run_on_the_same_time_grid():
    session = SimulationSessionStore().start(_stented_config())
    assert session.reference_result is not None
    assert session.reference_result.time == session.result.time
    assert session.reference_result.scenario.stenosis_percentage == 0.0


def test_reference_values_equal_an_independent_healthy_simulation_of_the_same_vessel():
    config = _stented_config()
    session = SimulationSessionStore().start(config)
    independent = simulate(
        0.0,
        name="independent-healthy",
        baseline_radius_mm=config.vessel.radius_mm,
        vessel_length_mm=config.vessel.length_mm,
        stenosis_length_mm=config.stenosis.length_mm,
        heart_rate_bpm=config.heart_rate_bpm,
        duration_s=config.duration_s,
    )
    for idx in (0, 137, 500, 999):
        frame = _frame(session, idx)
        assert frame.reference is not None
        assert frame.reference.label == REFERENCE_LABEL
        assert frame.reference.pressure.proximal == independent.pressure[idx]
        assert frame.reference.flow.proximal == independent.flow[idx]
        assert frame.reference.velocity.baseline_m_s == independent.velocity.baseline[idx]
        assert frame.reference.velocity.stenosis_m_s == independent.velocity.stenosis[idx]
        assert frame.reference.geometry.effective_radius_mm == pytest.approx(config.vessel.radius_mm)
    assert frame.reference.vessel_geometry is not None
    assert frame.reference.vessel_geometry.stenosis_s_start_frac is None
    assert frame.reference.vessel_geometry.stent_present is False


def test_patient_values_are_unchanged_by_adding_a_reference():
    config = _stented_config()
    session = SimulationSessionStore().start(config)
    patient = simulate_after_stent(
        80.0,
        stent_effectiveness=0.6,
        name="independent-patient",
        baseline_radius_mm=2.0,
        vessel_length_mm=40.0,
        stenosis_length_mm=6.0,
        heart_rate_bpm=75.0,
        duration_s=10.0,
    )
    frame = _frame(session, 321)
    assert frame.pressure.proximal == patient.pressure[321]
    assert frame.velocity.stenosis_m_s == patient.velocity.stenosis[321]


# --------------------------------------------------------------------------
# Comparison numbers and status thresholds.
# --------------------------------------------------------------------------


def test_comparison_numbers_are_patient_minus_reference():
    session = SimulationSessionStore().start(_stented_config())
    frame = _frame(session, 400)
    c = frame.comparison
    assert c is not None
    ref = frame.reference
    assert c.pressure_difference_mmhg == pytest.approx(frame.pressure.proximal - ref.pressure.proximal)
    assert c.pressure_difference_pct == pytest.approx(
        100.0 * (frame.pressure.proximal - ref.pressure.proximal) / ref.pressure.proximal
    )
    assert c.flow_difference_ml_s == pytest.approx(frame.flow.proximal - ref.flow.proximal)
    assert c.patient_pressure_drop_mmhg == session.result.pressure_drop.total[400]
    assert c.reference_pressure_drop_mmhg == session.reference_result.pressure_drop.total[400]
    assert c.pressure_drop_ratio == pytest.approx(c.patient_pressure_drop_mmhg / c.reference_pressure_drop_mmhg)


def test_flow_difference_is_zero_because_flow_is_the_imposed_input():
    session = SimulationSessionStore().start(_stented_config())
    for idx in (10, 400, 800):
        assert _frame(session, idx).comparison.flow_difference_ml_s == 0.0


def test_pressure_drop_ratio_and_status_are_constant_over_a_session():
    session = SimulationSessionStore().start(_stented_config())
    ratios = {round(_frame(session, idx).comparison.pressure_drop_ratio, 9) for idx in range(0, 1000, 37)}
    statuses = {_frame(session, idx).comparison.status for idx in range(0, 1000, 37)}
    assert len(ratios) == 1
    assert len(statuses) == 1


def test_comparison_carries_the_ml_prediction():
    session = SimulationSessionStore().start(_stented_config())
    prediction = stream_module.MLPredictionFrame(flow_state="mild", confidence=0.7)
    frame = stream_module._build_frame(
        session, 500, 5.0, (prediction, True), build_vessel_geometry_payload(session), None, 3
    )
    assert frame.comparison.ml_flow_state == "mild"
    assert frame.comparison.ml_confidence == 0.7
    assert frame.ml_window_index == 3


@pytest.mark.parametrize(
    ("ratio", "expected"),
    [
        (1.0, STATUS_WITHIN_HEALTHY_RANGE),
        (WITHIN_HEALTHY_RANGE_MAX_RATIO, STATUS_WITHIN_HEALTHY_RANGE),
        (WITHIN_HEALTHY_RANGE_MAX_RATIO + 1e-6, STATUS_DEVIATING),
        (DEVIATING_MAX_RATIO, STATUS_DEVIATING),
        (DEVIATING_MAX_RATIO + 1e-6, STATUS_SIGNIFICANTLY_DEVIATING),
        (50.0, STATUS_SIGNIFICANTLY_DEVIATING),
    ],
)
def test_status_thresholds(ratio, expected):
    assert status_for_pressure_drop_ratio(ratio) == expected


@pytest.mark.parametrize(
    ("severity_pct", "threshold"),
    [(10.0, WITHIN_HEALTHY_RANGE_MAX_RATIO), (50.0, DEVIATING_MAX_RATIO)],
)
def test_thresholds_match_the_synthetic_class_boundaries_for_the_default_vessel(severity_pct, threshold):
    """The documented derivation: each threshold is the default demo
    vessel's pressure-drop ratio at a severity-class boundary
    (docs/mathematical_model.md §7), rounded to two decimals."""
    patient = simulate(severity_pct, name="boundary")
    healthy = simulate(0.0, name="healthy")
    ratio = patient.pressure_drop.total[300] / healthy.pressure_drop.total[300]
    assert ratio == pytest.approx(threshold, abs=0.005)


@pytest.mark.parametrize(
    ("effectiveness", "expected"),
    [
        (0.95, STATUS_WITHIN_HEALTHY_RANGE),  # 4% residual
        (0.85, STATUS_DEVIATING),  # 12% residual
        (0.60, STATUS_DEVIATING),  # 32% residual
        (0.30, STATUS_SIGNIFICANTLY_DEVIATING),  # 56% residual
    ],
)
def test_status_for_the_four_demo_stent_effectiveness_values(effectiveness, expected):
    session = SimulationSessionStore().start(_stented_config(effectiveness))
    assert _frame(session, 500).comparison.status == expected


def test_difference_handles_a_zero_reference():
    assert difference(1.0, 0.0) == (1.0, 0.0)


# --------------------------------------------------------------------------
# Status-change events (in addition to flow_state_severe).
# --------------------------------------------------------------------------


class _RecordingRepo:
    def __init__(self):
        self.events = []
        self.measurements = 0

    def record_measurement(self, **kwargs):
        self.measurements += 1

    def record_prediction(self, **kwargs):
        pass

    def record_event(self, **kwargs):
        self.events.append(kwargs)


def _record(effectiveness: float, n_frames: int = 50):
    session = SimulationSessionStore().start(_stented_config(effectiveness))
    repo = _RecordingRepo()
    state = stream_module._MonitoringRecordState(monitoring_session_id="monitoring-1")
    for idx in range(n_frames):
        stream_module._record_monitoring_snapshot(repo, state, _frame(session, idx * 10), "random_forest_v1")
    return repo


def test_a_deviating_session_records_one_status_event():
    repo = _record(0.30)
    status_events = [e for e in repo.events if e["event_type"] == "comparison_status_changed"]
    assert len(status_events) == 1
    assert status_events[0]["severity"] == "critical"
    assert "significantly deviating" in status_events[0]["message"]
    assert "non-clinical" in status_events[0]["message"]


def test_a_session_within_healthy_range_records_no_status_event():
    repo = _record(0.95)
    assert [e for e in repo.events if e["event_type"] == "comparison_status_changed"] == []


def test_a_status_change_mid_session_records_an_event_for_each_change():
    repo = _RecordingRepo()
    state = stream_module._MonitoringRecordState(monitoring_session_id="monitoring-1")
    frames = [
        _frame(SimulationSessionStore().start(_stented_config(e)), 500)
        for e in (0.95, 0.60, 0.60, 0.30, 0.95)
    ]
    for i, frame in enumerate(frames):
        frame = frame.model_copy(update={"t": float(i)})
        stream_module._record_monitoring_snapshot(repo, state, frame, "random_forest_v1")
    severities = [e["severity"] for e in repo.events if e["event_type"] == "comparison_status_changed"]
    assert severities == ["warning", "critical", "info"]


# --------------------------------------------------------------------------
# End to end over the real WebSocket.
# --------------------------------------------------------------------------


def test_every_streamed_frame_carries_reference_and_comparison(client):
    config = _stented_config(0.30).model_copy(update={"id": "ws-reference-test", "heart_rate_bpm": 600.0, "duration_s": 1.0})
    get_scenario_registry()[config.id] = config
    session_id = client.post("/simulation/start", json={"scenario_id": config.id}).json()["session_id"]
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        for _ in range(10):
            frame = ws.receive_json()
            assert frame["reference"]["label"] == "Healthy reference (simulated)"
            assert frame["reference"]["pressure"]["proximal"] < frame["pressure"]["proximal"]
            assert frame["comparison"]["status"] == "significantly deviating"
            assert frame["comparison"]["pressure_drop_ratio"] > DEVIATING_MAX_RATIO
            assert set(frame["velocity"]) == {"baseline_m_s", "stenosis_m_s"}
        ws.send_json({"action": "stop"})
    assert get_session_store().get(session_id).status.value == "stopped"


# --------------------------------------------------------------------------
# Comparison view: per-frame differences, the session summary, and
# physics-vs-ML agreement. Every expected value below is read straight
# from the two cached simulator runs.
# --------------------------------------------------------------------------

from backend.app.schemas.simulation import MLPredictionFrame  # noqa: E402
from backend.app.services.comparison import (  # noqa: E402
    build_comparison_summary,
    ml_agrees_with_status,
)


def test_frame_carries_pressure_drop_and_narrowing_velocity_differences():
    session = SimulationSessionStore().start(_stented_config(0.6))
    patient, reference = session.result, session.reference_result
    for idx in (0, 137, 512, 999):
        c = _frame(session, idx).comparison
        assert c.pressure_drop_difference_mmhg == pytest.approx(
            patient.pressure_drop.total[idx] - reference.pressure_drop.total[idx]
        )
        assert c.stenosis_velocity_difference_m_s == pytest.approx(
            patient.velocity.stenosis[idx] - reference.velocity.stenosis[idx]
        )
        assert c.stenosis_velocity_ratio == pytest.approx(
            patient.velocity.stenosis[idx] / reference.velocity.stenosis[idx]
        )


def test_summary_is_read_from_the_two_simulator_runs():
    session = SimulationSessionStore().start(_stented_config(0.6))
    patient, reference = session.result, session.reference_result
    s = _frame(session, 400).comparison.summary
    assert s.patient_stenosis_pct == pytest.approx(32.0)
    assert s.reference_stenosis_pct == 0.0
    assert s.patient_min_lumen_diameter_mm == pytest.approx(2 * patient.parameters.effective_radius_m * 1e3)
    assert s.reference_min_lumen_diameter_mm == pytest.approx(4.0)
    assert s.patient_lumen_area_mm2 == pytest.approx(patient.parameters.effective_area_m2 * 1e6)
    assert s.reference_lumen_area_mm2 == pytest.approx(reference.parameters.effective_area_m2 * 1e6)
    assert s.lumen_area_pct_of_reference == pytest.approx(46.24)  # (1 - 0.32)^2
    assert s.patient_peak_pressure_drop_mmhg == pytest.approx(max(patient.pressure_drop.total))
    assert s.reference_peak_pressure_drop_mmhg == pytest.approx(max(reference.pressure_drop.total))
    assert s.patient_peak_stenosis_velocity_m_s == pytest.approx(max(patient.velocity.stenosis))
    assert s.reference_peak_stenosis_velocity_m_s == pytest.approx(max(reference.velocity.stenosis))
    assert s.resistance_ratio == pytest.approx(
        patient.parameters.resistance_total_pa_s_m3 / reference.parameters.resistance_total_pa_s_m3
    )
    assert s.within_healthy_range_max_ratio == WITHIN_HEALTHY_RANGE_MAX_RATIO
    assert s.deviating_max_ratio == DEVIATING_MAX_RATIO


def test_summary_peak_ratio_equals_resistance_ratio_and_every_frame_ratio():
    """In this 0D model pressure drop = flow x fixed resistance, so the
    peak-drop ratio, the resistance ratio and each frame's ratio agree."""
    session = SimulationSessionStore().start(_stented_config(0.3))
    s = build_comparison_summary(session.result, session.reference_result)
    assert s.peak_pressure_drop_ratio == pytest.approx(s.resistance_ratio)
    assert _frame(session, 321).comparison.pressure_drop_ratio == pytest.approx(s.peak_pressure_drop_ratio)


@pytest.mark.parametrize(
    "effectiveness, area_pct, drop_ratio, velocity_ratio",
    [
        (0.95, 92.16, 1.0266, 1.0851),
        (0.85, 77.44, 1.1001, 1.2913),
        (0.60, 46.24, 1.5515, 2.1626),
        (0.30, 19.36, 4.8520, 5.1653),
    ],
)
def test_summary_values_for_the_four_demo_patients(effectiveness, area_pct, drop_ratio, velocity_ratio):
    session = SimulationSessionStore().start(_stented_config(effectiveness))
    s = build_comparison_summary(session.result, session.reference_result)
    assert s.lumen_area_pct_of_reference == pytest.approx(area_pct, abs=0.01)
    assert s.peak_pressure_drop_ratio == pytest.approx(drop_ratio, abs=1e-4)
    assert s.peak_stenosis_velocity_ratio == pytest.approx(velocity_ratio, abs=1e-4)


@pytest.mark.parametrize(
    "ml_class, status, expected",
    [
        ("healthy", STATUS_WITHIN_HEALTHY_RANGE, True),
        ("healthy", STATUS_DEVIATING, False),  # Patient B: 12% residual, ratio 1.10
        ("mild", STATUS_DEVIATING, True),
        ("moderate", STATUS_SIGNIFICANTLY_DEVIATING, True),
        ("severe", STATUS_SIGNIFICANTLY_DEVIATING, True),
        ("mild", STATUS_SIGNIFICANTLY_DEVIATING, False),
        (None, STATUS_DEVIATING, None),
        ("unknown-class", STATUS_DEVIATING, None),
    ],
)
def test_ml_agrees_with_status(ml_class, status, expected):
    assert ml_agrees_with_status(ml_class, status) is expected


def test_frame_reports_disagreement_for_a_patient_b_like_prediction():
    session = SimulationSessionStore().start(_stented_config(0.85))
    healthy = (MLPredictionFrame(flow_state="healthy", confidence=0.68), True)
    frame = stream_module._build_frame(
        session,
        400,
        session.result.time[400],
        healthy,
        build_vessel_geometry_payload(session),
        build_reference_vessel_geometry_payload(session.reference_result),
    )
    assert frame.comparison.status == STATUS_DEVIATING
    assert frame.comparison.ml_agrees_with_status is False
    assert _frame(session, 400).comparison.ml_agrees_with_status is None
