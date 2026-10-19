"""Ward monitor: alarm rules, start and stop, the idle timeout, and sharing runners
with single-patient viewers."""

from __future__ import annotations

import importlib.util
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.app.core.db as db_module
from backend.app.core.db import init_db
from backend.app.main import app
from backend.app.services import simulation_stream
from backend.app.services.monitoring_repository import reset_monitoring_repository
from backend.app.services.patient_repository import reset_patient_repository
from backend.app.services.procedure_repository import reset_procedure_repository
from backend.app.services.vessel_repository import reset_vessel_repository
from backend.app.services.ward import (
    EVENT_ACKNOWLEDGED,
    EVENT_CLEARED,
    EVENT_RAISED,
    WARD_IDLE_TIMEOUT_S,
    AlarmEngine,
    get_ward_monitor,
    reset_ward_monitor,
)

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "seed_demo_patients.py"
_spec = importlib.util.spec_from_file_location("seed_demo_patients", _SCRIPT)
seed = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = seed
_spec.loader.exec_module(seed)


class _Sink:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, str]] = []

    def __call__(self, alarm, event_type, message) -> None:
        self.events.append((event_type, alarm.patient_name, alarm.level))


def _engine() -> tuple[AlarmEngine, _Sink]:
    sink = _Sink()
    return AlarmEngine(sink=sink), sink


# --------------------------------------------------------------------------
# Alarm rules (pure engine).
# --------------------------------------------------------------------------


def test_deviating_raises_a_warning_and_is_recorded():
    engine, sink = _engine()
    engine.update("p1", "Patient X", "within healthy range", "m1")
    engine.update("p1", "Patient X", "deviating", "m1")
    alarm = engine.active_for("p1")
    assert alarm is not None and alarm.level == "warning" and not alarm.acknowledged
    assert sink.events == [(EVENT_RAISED, "Patient X", "warning")]


def test_significantly_deviating_raises_a_critical_alarm():
    engine, sink = _engine()
    engine.update("p1", "Patient X", "within healthy range", "m1")
    engine.update("p1", "Patient X", "significantly deviating", "m1")
    assert engine.active_for("p1").level == "critical"


def test_a_patient_already_deviating_at_start_raises_at_start():
    engine, _ = _engine()
    engine.update("p1", "Patient X", "significantly deviating", "m1")
    alarm = engine.active_for("p1")
    assert alarm.level == "critical"
    assert alarm.cause == "Significantly deviating at ward start"


def test_a_warning_present_at_start_says_deviating_at_ward_start():
    engine, _ = _engine()
    engine.update("p1", "Patient X", "deviating", "m1")
    assert engine.active_for("p1").cause == "Deviating at ward start"


def test_a_change_during_monitoring_says_from_x_to_y():
    engine, _ = _engine()
    engine.update("p1", "Patient X", "within healthy range", "m1")
    engine.update("p1", "Patient X", "deviating", "m1")
    assert engine.active_for("p1").cause == "from within healthy range to deviating"


def test_acknowledged_alarm_stays_visible_while_the_condition_lasts():
    engine, sink = _engine()
    engine.update("p1", "Patient X", "deviating", "m1")
    alarm = engine.acknowledge(engine.active_for("p1").id)
    assert alarm.acknowledged and alarm.acknowledged_at is not None
    engine.update("p1", "Patient X", "deviating", "m1")  # condition continues
    assert engine.active_for("p1") is alarm
    # Acknowledging again changes nothing and records no second event.
    engine.acknowledge(alarm.id)
    assert [e[0] for e in sink.events] == [EVENT_RAISED, EVENT_ACKNOWLEDGED]


def test_worsening_raises_a_new_critical_even_after_the_warning_was_acknowledged():
    engine, sink = _engine()
    engine.update("p1", "Patient X", "deviating", "m1")
    warning = engine.acknowledge(engine.active_for("p1").id)
    engine.update("p1", "Patient X", "significantly deviating", "m1")
    critical = engine.active_for("p1")
    assert critical.id != warning.id
    assert critical.level == "critical" and not critical.acknowledged
    assert warning.clear_reason == "escalated"
    assert (EVENT_CLEARED, "Patient X", "warning") in sink.events


def test_improvement_clears_the_alarm_and_a_remaining_deviation_raises_a_warning():
    engine, _ = _engine()
    engine.update("p1", "Patient X", "significantly deviating", "m1")
    critical = engine.active_for("p1")
    engine.update("p1", "Patient X", "deviating", "m1")
    assert critical.clear_reason == "improved"
    assert engine.active_for("p1").level == "warning"


def test_returning_to_the_healthy_range_clears_the_alarm():
    engine, sink = _engine()
    engine.update("p1", "Patient X", "deviating", "m1")
    alarm = engine.active_for("p1")
    engine.update("p1", "Patient X", "within healthy range", "m1")
    assert engine.active_for("p1") is None
    assert alarm.clear_reason == "returned to healthy range" and alarm.cleared_at is not None
    assert sink.events[-1][0] == EVENT_CLEARED


def test_acknowledging_an_unknown_alarm_is_an_error():
    engine, _ = _engine()
    with pytest.raises(LookupError):
        engine.acknowledge("no-such-alarm")


# --------------------------------------------------------------------------
# Ward start, stop, idle timeout, and the endpoints (seeded in-memory database).
# --------------------------------------------------------------------------


@pytest.fixture()
def seeded_client(monkeypatch):
    monkeypatch.setattr(db_module, "DB_PATH", Path(":memory:"))
    for reset in (
        db_module.reset_connection,
        reset_patient_repository,
        reset_procedure_repository,
        reset_vessel_repository,
        reset_monitoring_repository,
        reset_ward_monitor,
    ):
        reset()
    seed.seed_demo_patients(db_module.get_connection())
    with TestClient(app) as client:
        yield client
    reset_ward_monitor()


def _wait_for(predicate, timeout_s: float = 20.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError("condition not met in time")


def test_ward_start_monitors_every_stented_patient_and_stop_ends_them(seeded_client):
    started = seeded_client.post("/ward/start").json()
    assert started["running"] is True
    assert started["patient_count"] == 7
    assert "not a clinical alarm system" in started["disclaimer"]

    _wait_for(lambda: all(p["elapsed_s"] is not None for p in seeded_client.get("/ward/snapshot").json()["patients"]))
    snapshot = seeded_client.get("/ward/snapshot").json()
    assert {p["name"][:9] for p in snapshot["patients"]} == {"Patient A", "Patient B", "Patient C", "Patient D", "Patient E", "Patient F", "Patient G"}
    for patient in snapshot["patients"]:
        assert patient["status"] is not None
        assert patient["stent_model"]
        assert len(patient["ratio_history"]) <= 60

    stopped = seeded_client.post("/ward/stop").json()
    assert stopped["running"] is False


def test_a_single_patient_viewer_attaches_to_the_ward_runner_without_a_second_loop(seeded_client):
    seeded_client.post("/ward/start")
    ward = get_ward_monitor()
    member = ward._members[0]
    runner = simulation_stream._runners[member.simulation_session_id]
    assert runner.ward_owned is True
    with seeded_client.websocket_connect(f"/simulation/{member.simulation_session_id}/stream") as ws:
        ws.receive_json()
        assert simulation_stream._runners[member.simulation_session_id] is runner
        assert runner.viewer_count == 1
    seeded_client.post("/ward/stop")


def test_ward_keeps_running_when_its_viewers_leave_until_the_idle_timeout(seeded_client):
    seeded_client.post("/ward/start")
    ward = get_ward_monitor()
    with seeded_client.websocket_connect("/ward/stream") as ws:
        ws.receive_json()
        assert ward.viewers == 1
    # The viewer has gone; the ward is still running, and the idle clock has started.
    _wait_for(lambda: ward.viewers == 0)
    assert ward.running is True
    ward.tick(now=time.monotonic() + WARD_IDLE_TIMEOUT_S - 1)
    assert ward.running is True
    ward.tick(now=time.monotonic() + WARD_IDLE_TIMEOUT_S + 1)
    assert ward.running is False


def test_ward_acknowledge_endpoint_404s_for_an_unknown_alarm(seeded_client):
    response = seeded_client.post("/ward/alarms/does-not-exist/acknowledge")
    assert response.status_code == 404


def test_patient_d_raises_a_critical_alarm_at_start_and_it_is_recorded(seeded_client):
    from backend.app.services.monitoring_repository import get_monitoring_repository

    seeded_client.post("/ward/start")
    _wait_for(lambda: all(p["elapsed_s"] is not None for p in seeded_client.get("/ward/snapshot").json()["patients"]))
    snapshot = seeded_client.get("/ward/snapshot").json()
    patient_d = next(p for p in snapshot["patients"] if p["name"].startswith("Patient D"))
    assert patient_d["alarm"]["level"] == "critical"
    assert patient_d["alarm"]["cause"] == "Significantly deviating at ward start"
    acknowledged = seeded_client.post(f"/ward/alarms/{patient_d['alarm']['id']}/acknowledge")
    assert acknowledged.status_code == 200 and acknowledged.json()["alarm"]["acknowledged"] is True
    events = get_monitoring_repository().list_events(patient_d["monitoring_session_id"])
    types = [e["event_type"] for e in events]
    assert EVENT_RAISED in types and EVENT_ACKNOWLEDGED in types
    seeded_client.post("/ward/stop")


def test_a_restarted_ward_reads_its_first_readings_as_at_ward_start(seeded_client):
    # Regression: the previous run's last status survived a stop, so a restart produced "X to X".
    seeded_client.post("/ward/start")
    _wait_for(lambda: all(p["elapsed_s"] is not None for p in seeded_client.get("/ward/snapshot").json()["patients"]))
    seeded_client.post("/ward/stop")
    seeded_client.post("/ward/start")
    _wait_for(lambda: len(seeded_client.get("/ward/snapshot").json()["alarms"]) > 0)
    causes = [a["cause"] for a in seeded_client.get("/ward/snapshot").json()["alarms"]]
    assert causes and all(c.endswith("at ward start") for c in causes)
    assert not any(" to " in c for c in causes)
    seeded_client.post("/ward/stop")


def test_stopping_the_ward_clears_its_alarms_with_the_ward_stopped_reason(seeded_client):
    from backend.app.services.monitoring_repository import get_monitoring_repository

    seeded_client.post("/ward/start")
    _wait_for(lambda: len(seeded_client.get("/ward/snapshot").json()["alarms"]) > 0)
    patient_d = next(p for p in seeded_client.get("/ward/snapshot").json()["patients"] if p["name"].startswith("Patient D"))
    seeded_client.post("/ward/stop")
    messages = [
        e["message"]
        for e in get_monitoring_repository().list_events(patient_d["monitoring_session_id"])
        if e["event_type"] == EVENT_CLEARED
    ]
    assert messages and all(m.endswith("cleared: ward stopped") for m in messages)
