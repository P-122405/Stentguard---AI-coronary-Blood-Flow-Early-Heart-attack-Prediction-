"""Tests for backend/app/services/monitoring_repository.py (Core Phase 1)."""
from __future__ import annotations

from pathlib import Path

import pytest

from backend.app.core.db import init_db
from backend.app.services.monitoring_repository import (
    InvalidSessionTransitionError,
    MonitoringRepository,
    MonitoringSessionNotFoundError,
)
from backend.app.services.patient_repository import PatientRepository


@pytest.fixture()
def conn():
    return init_db(Path(":memory:"))


@pytest.fixture()
def patient_id(conn) -> str:
    return PatientRepository(conn).create("Demo", None, None, None)["patient_id"]


@pytest.fixture()
def repo(conn) -> MonitoringRepository:
    return MonitoringRepository(conn)


# -- session lifecycle --------------------------------------------------------


def test_create_session_starts_in_created_status(repo, patient_id):
    row = repo.create_session(patient_id, None, "severe", None)
    assert row["status"] == "created"
    assert row["started_at"] is None
    assert row["ended_at"] is None
    assert row["patient_id"] == patient_id
    assert row["scenario_id"] == "severe"


def test_get_session_raises_for_unknown_id(repo):
    with pytest.raises(MonitoringSessionNotFoundError):
        repo.get_session("does-not-exist")


def test_list_for_patient_returns_only_that_patients_sessions(conn, repo, patient_id):
    other_patient_id = PatientRepository(conn).create("Other", None, None, None)["patient_id"]
    mine = repo.create_session(patient_id, None, None, None)
    repo.create_session(other_patient_id, None, None, None)

    rows = repo.list_for_patient(patient_id)
    assert [row["session_id"] for row in rows] == [mine["session_id"]]


def test_start_session_transitions_to_running(repo, patient_id):
    session = repo.create_session(patient_id, None, None, None)
    started = repo.start_session(session["session_id"])
    assert started["status"] == "running"
    assert started["started_at"] is not None


def test_start_session_with_simulation_session_id_records_it(repo, patient_id):
    session = repo.create_session(patient_id, None, "severe", None)
    started = repo.start_session(session["session_id"], simulation_session_id="sim-123")
    assert started["status"] == "running"
    assert started["simulation_session_id"] == "sim-123"


def test_start_session_without_simulation_session_id_leaves_it_null(repo, patient_id):
    session = repo.create_session(patient_id, None, None, None)
    started = repo.start_session(session["session_id"])
    assert started["simulation_session_id"] is None


# -- reverse lookup (Core Phase 2H, Requirement 7) -----------------------------


def test_get_by_simulation_session_id_finds_the_linking_session(repo, patient_id):
    session = repo.create_session(patient_id, None, "severe", None)
    repo.start_session(session["session_id"], simulation_session_id="sim-xyz")

    found = repo.get_by_simulation_session_id("sim-xyz")
    assert found is not None
    assert found["session_id"] == session["session_id"]
    assert found["patient_id"] == patient_id


def test_get_by_simulation_session_id_returns_none_when_unlinked(repo):
    assert repo.get_by_simulation_session_id("no-such-simulation-session") is None


def test_start_session_twice_raises(repo, patient_id):
    session = repo.create_session(patient_id, None, None, None)
    repo.start_session(session["session_id"])
    with pytest.raises(InvalidSessionTransitionError):
        repo.start_session(session["session_id"])


def test_stop_session_transitions_to_stopped(repo, patient_id):
    session = repo.create_session(patient_id, None, None, None)
    repo.start_session(session["session_id"])
    stopped = repo.stop_session(session["session_id"])
    assert stopped["status"] == "stopped"
    assert stopped["ended_at"] is not None


def test_stop_session_before_start_raises(repo, patient_id):
    session = repo.create_session(patient_id, None, None, None)
    with pytest.raises(InvalidSessionTransitionError):
        repo.stop_session(session["session_id"])


# -- measurements / predictions / events --------------------------------------


@pytest.fixture()
def session_id(repo, patient_id) -> str:
    return repo.create_session(patient_id, None, None, None)["session_id"]


def test_record_and_list_measurements(repo, session_id):
    repo.record_measurement(session_id, 1.0, 90.0, 3.5, 0.4, {"baseline_radius_mm": 2.0})
    rows = repo.list_measurements(session_id)
    assert len(rows) == 1
    assert rows[0]["pressure_mmhg"] == 90.0
    assert rows[0]["sim_time_s"] == 1.0


def test_list_measurements_respects_limit_and_stays_chronological(repo, session_id):
    for i in range(5):
        repo.record_measurement(session_id, float(i), float(i), float(i), float(i), None)

    recent = repo.list_measurements(session_id, limit=2)
    assert len(recent) == 2
    # Chronological order preserved even though the limit selects the
    # most-recently-inserted rows internally.
    assert recent[0]["sim_time_s"] < recent[1]["sim_time_s"]


def test_list_measurements_breaks_recorded_at_ties_by_insertion_order(repo, conn, session_id):
    # Forces the exact tie `datetime.now()` can produce under a fast
    # insert loop (observed on this platform's clock resolution) by
    # inserting identical `recorded_at` values directly, so the
    # regression is deterministic rather than timing-dependent.
    for i in range(4):
        conn.execute(
            "INSERT INTO measurements (measurement_id, session_id, recorded_at, sim_time_s) VALUES (?, ?, ?, ?)",
            (f"m{i}", session_id, "2026-01-01T00:00:00.000000+00:00", float(i)),
        )
    conn.commit()

    rows = repo.list_measurements(session_id)
    assert [row["sim_time_s"] for row in rows] == [0.0, 1.0, 2.0, 3.0]

    recent = repo.list_measurements(session_id, limit=2)
    assert [row["sim_time_s"] for row in recent] == [2.0, 3.0]


def test_record_and_list_predictions(repo, session_id):
    repo.record_prediction(session_id, "severe", 0.91, "random_forest_v1", "disclaimer text")
    rows = repo.list_predictions(session_id)
    assert len(rows) == 1
    assert rows[0]["flow_state"] == "severe"
    assert rows[0]["confidence"] == 0.91
    assert rows[0]["disclaimer"] == "disclaimer text"


def test_record_and_list_events(repo, session_id):
    repo.record_event(session_id, "threshold_crossed", "warning", "Simulated pressure drop exceeded threshold.")
    rows = repo.list_events(session_id)
    assert len(rows) == 1
    assert rows[0]["event_type"] == "threshold_crossed"
    assert rows[0]["severity"] == "warning"
    assert rows[0]["resolved"] == 0
