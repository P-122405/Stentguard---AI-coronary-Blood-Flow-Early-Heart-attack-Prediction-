"""Ward alarm rules added in Part 2: hysteresis, doctor notification, the bounded log, and the
shared threshold config (config/alarm_thresholds.json)."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from backend.app.services import comparison
from backend.app.services.alarm_thresholds import ALARM_THRESHOLDS, AlarmThresholds, load_alarm_thresholds
from backend.app.services.ward import (
    EVENT_CLEARED,
    EVENT_DOCTOR_NOTIFIED,
    EVENT_RAISED,
    AlarmEngine,
)
from backend.app.schemas.ward import WARD_LOG_MAX_ENTRIES


class _Sink:
    def __init__(self) -> None:
        self.events: list[str] = []

    def __call__(self, alarm, event_type, message) -> None:
        self.events.append(event_type)


def _engine(clear_after_s: float = 10.0) -> tuple[AlarmEngine, _Sink]:
    sink = _Sink()
    return AlarmEngine(sink=sink, clear_after_s=clear_after_s), sink


# --------------------------------------------------------------------------
# Hysteresis: escalation is immediate, improvement must hold.
# --------------------------------------------------------------------------


def test_escalation_from_warning_to_critical_is_immediate_even_with_hysteresis():
    engine, _ = _engine()
    engine.update("p", "X", "deviating", "m", at_s=0.0, deviation_pct=20)
    engine.update("p", "X", "significantly deviating", "m", at_s=0.5, deviation_pct=300)
    assert engine.active_for("p").level == "critical"


def test_an_improvement_is_not_cleared_until_it_has_held_for_clear_after_s():
    engine, sink = _engine(clear_after_s=10)
    engine.update("p", "X", "significantly deviating", "m", at_s=0.0)
    engine.update("p", "X", "deviating", "m", at_s=5.0)  # improving, hold starts
    engine.update("p", "X", "deviating", "m", at_s=14.9)  # 9.9 s held: still critical
    assert engine.active_for("p").level == "critical"
    engine.update("p", "X", "deviating", "m", at_s=15.0)  # 10 s held: lowered to a warning
    assert engine.active_for("p").level == "warning"
    assert sink.events == [EVENT_RAISED, EVENT_CLEARED, EVENT_RAISED]


def test_a_flicker_back_to_the_worse_state_restarts_the_hold():
    engine, sink = _engine(clear_after_s=10)
    engine.update("p", "X", "significantly deviating", "m", at_s=0.0)
    engine.update("p", "X", "deviating", "m", at_s=5.0)
    engine.update("p", "X", "significantly deviating", "m", at_s=7.0)  # back up: hold forgotten
    engine.update("p", "X", "deviating", "m", at_s=12.0)  # a new hold starts here
    engine.update("p", "X", "deviating", "m", at_s=21.0)  # only 9 s since the new hold
    assert engine.active_for("p").level == "critical"
    assert sink.events == [EVENT_RAISED]


def test_a_patient_hovering_at_the_healthy_threshold_does_not_flicker_the_alarm():
    engine, sink = _engine(clear_after_s=10)
    engine.update("p", "X", "deviating", "m", at_s=0.0)
    for k in range(1, 40):
        status = "within healthy range" if k % 2 else "deviating"
        engine.update("p", "X", status, "m", at_s=float(k))
    assert engine.active_for("p").level == "warning"
    assert sink.events == [EVENT_RAISED]


def test_returning_to_healthy_clears_only_after_the_hold():
    engine, _ = _engine(clear_after_s=10)
    engine.update("p", "X", "deviating", "m", at_s=0.0)
    engine.update("p", "X", "within healthy range", "m", at_s=3.0)
    engine.update("p", "X", "within healthy range", "m", at_s=12.0)
    assert engine.active_for("p") is not None
    engine.update("p", "X", "within healthy range", "m", at_s=13.0)
    assert engine.active_for("p") is None


def test_without_a_simulated_time_nothing_is_held():
    engine, _ = _engine(clear_after_s=10)
    engine.update("p", "X", "deviating", "m")
    engine.update("p", "X", "within healthy range", "m")
    assert engine.active_for("p") is None


def test_the_raised_alarm_records_the_deviation_it_was_raised_at():
    engine, _ = _engine()
    engine.update("p", "X", "significantly deviating", "m", at_s=0.0, deviation_pct=229.5)
    assert engine.active_for("p").view().value_pct == pytest.approx(229.5)


# --------------------------------------------------------------------------
# Doctor notification.
# --------------------------------------------------------------------------


def test_notify_doctor_logs_a_timestamp_and_an_event_once():
    engine, sink = _engine()
    engine.update("p", "X", "significantly deviating", "m")
    alarm = engine.active_for("p")
    engine.notify_doctor(alarm.id)
    first = alarm.doctor_notified_at
    assert first is not None
    engine.notify_doctor(alarm.id)
    assert alarm.doctor_notified_at == first
    assert sink.events.count(EVENT_DOCTOR_NOTIFIED) == 1


def test_notify_doctor_only_applies_to_an_active_alarm():
    engine, _ = _engine()
    engine.update("p", "X", "significantly deviating", "m")
    alarm = engine.active_for("p")
    engine.update("p", "X", "within healthy range", "m")
    with pytest.raises(LookupError):
        engine.notify_doctor(alarm.id)
    with pytest.raises(LookupError):
        engine.notify_doctor("no-such-alarm")


# --------------------------------------------------------------------------
# The bounded alarm log.
# --------------------------------------------------------------------------


def test_the_log_keeps_the_newest_entries_first_and_is_capped():
    engine, _ = _engine()
    for _ in range(WARD_LOG_MAX_ENTRIES + 25):
        engine.update("p", "X", "deviating", "m")
        engine.update("p", "X", "within healthy range", "m")
    log = engine.log()
    assert len(log) == WARD_LOG_MAX_ENTRIES
    assert log[0].raised_at >= log[-1].raised_at
    assert all(alarm.cleared_at is not None for alarm in log)


def test_the_log_keeps_resolved_alarms_with_their_reason():
    engine, _ = _engine()
    engine.update("p", "X", "significantly deviating", "m")
    engine.update("p", "X", "within healthy range", "m")
    (entry,) = engine.log()
    assert entry.clear_reason == "returned to healthy range"


# --------------------------------------------------------------------------
# One threshold file, used by the status and the alarms.
# --------------------------------------------------------------------------


def test_the_status_thresholds_are_the_ones_in_the_config_file():
    assert comparison.WITHIN_HEALTHY_RANGE_MAX_RATIO == pytest.approx(1.08)
    assert comparison.DEVIATING_MAX_RATIO == pytest.approx(3.25)
    assert ALARM_THRESHOLDS.warning_deviation_pct == pytest.approx(8)
    assert ALARM_THRESHOLDS.critical_deviation_pct == pytest.approx(225)


def test_critical_must_be_above_warning(tmp_path):
    bad = tmp_path / "alarm_thresholds.json"
    bad.write_text(
        json.dumps(
            {
                "warning_deviation_pct": 50,
                "critical_deviation_pct": 20,
                "warning_narrowing_pct": 10,
                "critical_narrowing_pct": 50,
                "clear_after_s": 5,
            }
        )
    )
    with pytest.raises(ValidationError):
        load_alarm_thresholds(bad)


def test_the_model_rejects_a_negative_hold():
    with pytest.raises(ValidationError):
        AlarmThresholds(
            warning_deviation_pct=8,
            critical_deviation_pct=225,
            warning_narrowing_pct=10,
            critical_narrowing_pct=50,
            clear_after_s=-1,
        )


def test_notify_doctor_endpoint_404s_for_an_unknown_alarm():
    from fastapi.testclient import TestClient

    from backend.app.main import app

    with TestClient(app) as client:
        response = client.post("/ward/alarms/no-such-alarm/notify-doctor")
    assert response.status_code == 404
