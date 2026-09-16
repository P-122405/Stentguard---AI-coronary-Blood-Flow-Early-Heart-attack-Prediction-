"""Tests for the monitoring-session router (Core Phase 1): session
create/retrieve/list/start/stop, plus the read-only measurement/
prediction/event sub-resources.

Measurements/predictions/events have no write endpoint in Phase 1 (see
`backend.app.schemas.monitoring`'s module docstring), so these tests
seed them directly through
`backend.app.services.monitoring_repository.MonitoringRepository` --
same sanctioned pattern `test_vessels_endpoint.py` uses for vessels.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.app.core.db as db_module
from backend.app.core.db import get_connection, reset_connection
from backend.app.main import app
from backend.app.services.monitoring_repository import MonitoringRepository, reset_monitoring_repository
from backend.app.services.patient_repository import reset_patient_repository
from backend.app.services.procedure_repository import reset_procedure_repository
from backend.app.services.scenario_registry import get_scenario_registry, reset_scenario_registry_cache
from backend.app.services.simulation_session import reset_session_store
from backend.app.services.vessel_repository import VesselRepository, reset_vessel_repository


@pytest.fixture(autouse=True)
def _clear_caches(monkeypatch):
    monkeypatch.setattr(db_module, "DB_PATH", Path(":memory:"))
    reset_scenario_registry_cache()
    reset_connection()
    reset_patient_repository()
    reset_procedure_repository()
    reset_vessel_repository()
    reset_monitoring_repository()
    reset_session_store()
    yield
    reset_scenario_registry_cache()
    reset_connection()
    reset_patient_repository()
    reset_procedure_repository()
    reset_vessel_repository()
    reset_monitoring_repository()
    reset_session_store()


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def patient_id(client) -> str:
    return client.post("/patients", json={"label": "Demo"}).json()["patient_id"]


@pytest.fixture()
def procedure_id(client, patient_id) -> str:
    body = {
        "patient_id": patient_id,
        "procedure_type": "diagnostic_angiography",
        "performed_at": "2026-09-01T10:00:00Z",
        "target_vessel": "LAD",
    }
    return client.post("/procedures", json=body).json()["procedure_id"]


@pytest.fixture()
def vessel_id(client, patient_id, procedure_id) -> str:
    body = {
        "patient_id": patient_id,
        "procedure_id": procedure_id,
        "name": "LAD segment 1",
        "baseline_radius_mm": 2.0,
        "baseline_length_mm": 40.0,
    }
    return client.post("/vessels", json=body).json()["vessel_id"]


# --------------------------------------------------------------------------
# create
# --------------------------------------------------------------------------


def test_create_returns_created_status(client, patient_id):
    response = client.post("/monitoring/sessions", json={"patient_id": patient_id})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "created"
    assert body["started_at"] is None
    assert body["ended_at"] is None


def test_create_with_valid_procedure_and_scenario(client, patient_id, procedure_id):
    response = client.post(
        "/monitoring/sessions",
        json={"patient_id": patient_id, "procedure_id": procedure_id, "scenario_id": "severe"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["procedure_id"] == procedure_id
    assert body["scenario_id"] == "severe"


def test_create_rejects_unknown_patient(client):
    response = client.post("/monitoring/sessions", json={"patient_id": "does-not-exist"})
    assert response.status_code == 404


def test_create_rejects_procedure_belonging_to_a_different_patient(client, patient_id, procedure_id):
    other_patient_id = client.post("/patients", json={"label": "Other"}).json()["patient_id"]
    response = client.post(
        "/monitoring/sessions", json={"patient_id": other_patient_id, "procedure_id": procedure_id}
    )
    assert response.status_code == 404


def test_create_rejects_unknown_scenario_id(client, patient_id):
    response = client.post("/monitoring/sessions", json={"patient_id": patient_id, "scenario_id": "not-a-scenario"})
    assert response.status_code == 404


def test_create_rejects_unknown_fields(client, patient_id):
    response = client.post("/monitoring/sessions", json={"patient_id": patient_id, "unexpected": 1})
    assert response.status_code == 422


# --------------------------------------------------------------------------
# retrieve / list
# --------------------------------------------------------------------------


def test_get_returns_the_created_session(client, patient_id):
    created = client.post("/monitoring/sessions", json={"patient_id": patient_id}).json()
    response = client.get(f"/monitoring/sessions/{created['session_id']}")
    assert response.status_code == 200
    assert response.json() == created


def test_get_unknown_id_returns_404(client):
    assert client.get("/monitoring/sessions/does-not-exist").status_code == 404


def test_list_for_patient_returns_only_that_patients_sessions(client, patient_id):
    other_patient_id = client.post("/patients", json={"label": "Other"}).json()["patient_id"]
    mine = client.post("/monitoring/sessions", json={"patient_id": patient_id}).json()
    client.post("/monitoring/sessions", json={"patient_id": other_patient_id})

    response = client.get(f"/patients/{patient_id}/monitoring-sessions")
    assert response.status_code == 200
    ids = [s["session_id"] for s in response.json()["sessions"]]
    assert ids == [mine["session_id"]]


def test_list_for_unknown_patient_returns_404(client):
    assert client.get("/patients/does-not-exist/monitoring-sessions").status_code == 404


# --------------------------------------------------------------------------
# lifecycle
# --------------------------------------------------------------------------


def test_start_transitions_to_running(client, patient_id):
    session = client.post("/monitoring/sessions", json={"patient_id": patient_id}).json()
    response = client.post(f"/monitoring/sessions/{session['session_id']}/start")
    assert response.status_code == 200
    assert response.json()["status"] == "running"


def test_start_unknown_id_returns_404(client):
    assert client.post("/monitoring/sessions/does-not-exist/start").status_code == 404


def test_start_twice_returns_409(client, patient_id):
    session = client.post("/monitoring/sessions", json={"patient_id": patient_id}).json()
    client.post(f"/monitoring/sessions/{session['session_id']}/start")
    response = client.post(f"/monitoring/sessions/{session['session_id']}/start")
    assert response.status_code == 409


def test_stop_transitions_to_stopped(client, patient_id):
    session = client.post("/monitoring/sessions", json={"patient_id": patient_id}).json()
    client.post(f"/monitoring/sessions/{session['session_id']}/start")
    response = client.post(f"/monitoring/sessions/{session['session_id']}/stop")
    assert response.status_code == 200
    assert response.json()["status"] == "stopped"


def test_stop_before_start_returns_409(client, patient_id):
    session = client.post("/monitoring/sessions", json={"patient_id": patient_id}).json()
    response = client.post(f"/monitoring/sessions/{session['session_id']}/stop")
    assert response.status_code == 409


# --------------------------------------------------------------------------
# clinical/simulation integration (sprint fix): starting a scenario-bearing
# monitoring session also starts a real SimulationSessionStore session.
# --------------------------------------------------------------------------


def test_start_with_scenario_id_links_a_real_simulation_session(client, patient_id):
    session = client.post("/monitoring/sessions", json={"patient_id": patient_id, "scenario_id": "severe"}).json()
    assert session["simulation_session_id"] is None
    assert session["ws_url"] is None

    response = client.post(f"/monitoring/sessions/{session['session_id']}/start")
    assert response.status_code == 200
    body = response.json()
    assert body["simulation_session_id"] is not None
    assert body["ws_url"] == f"/simulation/{body['simulation_session_id']}/stream"

    # The linked id is a real, live session -- streamable right now.
    with client.websocket_connect(body["ws_url"]) as ws:
        frame = ws.receive_json()
        assert "vessel_geometry" in frame
        ws.send_json({"action": "stop"})


def test_start_without_scenario_id_does_not_touch_simulation_session_id(client, patient_id):
    session = client.post("/monitoring/sessions", json={"patient_id": patient_id}).json()
    response = client.post(f"/monitoring/sessions/{session['session_id']}/start")
    assert response.status_code == 200
    body = response.json()
    assert body["simulation_session_id"] is None
    assert body["ws_url"] is None


def test_start_with_an_already_linked_simulation_session_id_is_not_overwritten(client, patient_id):
    session = client.post(
        "/monitoring/sessions",
        json={"patient_id": patient_id, "scenario_id": "severe", "simulation_session_id": "manually-linked"},
    ).json()
    response = client.post(f"/monitoring/sessions/{session['session_id']}/start")
    assert response.status_code == 200
    body = response.json()
    assert body["simulation_session_id"] == "manually-linked"
    # Not a real live session, so no ws_url fabrication beyond the path
    # convention -- the caller who manually linked it owns that contract.
    assert body["ws_url"] == "/simulation/manually-linked/stream"


# --------------------------------------------------------------------------
# Core Phase 2I: patient-specific clinical monitoring (vessel_id path).
# --------------------------------------------------------------------------


def test_create_with_valid_vessel_id(client, patient_id, procedure_id, vessel_id):
    response = client.post(
        "/monitoring/sessions",
        json={"patient_id": patient_id, "procedure_id": procedure_id, "vessel_id": vessel_id},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["vessel_id"] == vessel_id
    assert body["scenario_id"] is None


def test_create_rejects_unknown_vessel_id(client, patient_id):
    response = client.post(
        "/monitoring/sessions", json={"patient_id": patient_id, "vessel_id": "does-not-exist"}
    )
    assert response.status_code == 404


def test_create_rejects_vessel_belonging_to_another_patient(client, patient_id, vessel_id):
    other_patient_id = client.post("/patients", json={"label": "Other"}).json()["patient_id"]
    response = client.post(
        "/monitoring/sessions", json={"patient_id": other_patient_id, "vessel_id": vessel_id}
    )
    assert response.status_code == 404


def test_create_rejects_vessel_belonging_to_another_procedure(client, patient_id, vessel_id):
    other_procedure = client.post(
        "/procedures",
        json={
            "patient_id": patient_id,
            "procedure_type": "diagnostic_angiography",
            "performed_at": "2026-09-02T10:00:00Z",
            "target_vessel": "RCA",
        },
    ).json()
    response = client.post(
        "/monitoring/sessions",
        json={"patient_id": patient_id, "procedure_id": other_procedure["procedure_id"], "vessel_id": vessel_id},
    )
    assert response.status_code == 404


def test_create_rejects_ambiguous_vessel_id_and_scenario_id(client, patient_id, vessel_id):
    response = client.post(
        "/monitoring/sessions",
        json={"patient_id": patient_id, "vessel_id": vessel_id, "scenario_id": "severe"},
    )
    assert response.status_code == 422


def test_start_with_vessel_id_derives_a_clinical_simulation_and_streams(client, patient_id, vessel_id):
    client.post(f"/vessels/{vessel_id}/lesions", json={"severity_pct": 65.0, "length_mm": 5.0})
    client.post(f"/vessels/{vessel_id}/stents", json={"effectiveness": 0.9})

    session = client.post("/monitoring/sessions", json={"patient_id": patient_id, "vessel_id": vessel_id}).json()
    assert session["simulation_session_id"] is None

    response = client.post(f"/monitoring/sessions/{session['session_id']}/start")
    assert response.status_code == 200
    body = response.json()
    assert body["simulation_session_id"] is not None
    assert body["ws_url"] == f"/simulation/{body['simulation_session_id']}/stream"
    # This session was never given a scenario_id -- it must stay None,
    # never silently backfilled with the derived clinical config's own id.
    assert body["scenario_id"] is None

    with client.websocket_connect(body["ws_url"]) as ws:
        frame = ws.receive_json()
        assert "vessel_geometry" in frame
        ws.send_json({"action": "stop"})


def test_start_with_vessel_id_and_no_lesion_uses_healthy_zero_stenosis(client, patient_id, vessel_id):
    """Decision 2: a vessel with no recorded lesion is a valid,
    honest healthy state -- starting monitoring must not fail, and
    must not fabricate a hidden lesion."""
    session = client.post("/monitoring/sessions", json={"patient_id": patient_id, "vessel_id": vessel_id}).json()
    response = client.post(f"/monitoring/sessions/{session['session_id']}/start")
    assert response.status_code == 200
    assert response.json()["simulation_session_id"] is not None


def test_start_with_vessel_id_rejects_lesion_length_exceeding_vessel_length(client, patient_id, vessel_id):
    """Bypasses the create_lesion-time check by writing the row
    directly through the repository, to prove the builder's own
    defense-in-depth check (not just the record-creation-time one)
    actually rejects an invalid combination at start time too."""
    VesselRepository(get_connection()).add_lesion(vessel_id, None, 50.0, 999.0)  # vessel is 40.0mm long
    session = client.post("/monitoring/sessions", json={"patient_id": patient_id, "vessel_id": vessel_id}).json()
    response = client.post(f"/monitoring/sessions/{session['session_id']}/start")
    assert response.status_code == 422


# --------------------------------------------------------------------------
# GET /monitoring/sessions/by-simulation/{id} -- reverse lookup
# (Core Phase 2H, Requirement 7: "which patient/procedure/vessel does
# this live simulation belong to").
# --------------------------------------------------------------------------


def test_by_simulation_lookup_finds_the_real_linked_context_and_reports_it_live(client, patient_id):
    session = client.post(
        "/monitoring/sessions", json={"patient_id": patient_id, "scenario_id": "severe"}
    ).json()
    started = client.post(f"/monitoring/sessions/{session['session_id']}/start").json()
    sim_id = started["simulation_session_id"]
    assert sim_id is not None

    response = client.get(f"/monitoring/sessions/by-simulation/{sim_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["monitoring_session_id"] == session["session_id"]
    assert body["patient_id"] == patient_id
    assert body["scenario_id"] == "severe"
    assert body["monitoring_status"] == "running"
    assert body["simulation_session_id"] == sim_id
    assert body["simulation_session_live"] is True


def test_by_simulation_lookup_returns_404_for_an_unlinked_simulation_session(client):
    response = client.get("/monitoring/sessions/by-simulation/never-linked-anywhere")
    assert response.status_code == 404


def test_by_simulation_lookup_reports_stale_once_the_simulation_session_itself_is_stopped(client, patient_id):
    """The named 'stale monitoring session' error case: the clinical
    record (MonitoringSession) is real and found, but the live
    simulation runtime it points at is gone -- simulation_session_live
    must say so explicitly, never silently claim it is still live."""
    session = client.post(
        "/monitoring/sessions", json={"patient_id": patient_id, "scenario_id": "severe"}
    ).json()
    started = client.post(f"/monitoring/sessions/{session['session_id']}/start").json()
    sim_id = started["simulation_session_id"]

    # Stop the simulation session directly (not via the monitoring
    # endpoint) -- the MonitoringSession row still says "running" and
    # still references sim_id; only the simulation runtime actually ended.
    stop_response = client.post(f"/simulation/{sim_id}/stop")
    assert stop_response.status_code == 200

    response = client.get(f"/monitoring/sessions/by-simulation/{sim_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["monitoring_status"] == "running"  # the clinical record itself is untouched
    assert body["simulation_session_live"] is False  # but the runtime it points at is gone


def test_start_returns_409_not_a_raw_500_if_the_linked_scenario_vanishes_before_start(client, patient_id):
    """Core Phase 2H error-handling requirement: 'simulation start
    failure' must never surface as an unhandled exception. Not
    reachable in real operation (create_monitoring_session already
    validates scenario_id against the same registry, which never
    changes at runtime) -- exercised here via the standard FastAPI
    dependency-override mechanism to simulate the scenario having
    disappeared between create and start."""
    session = client.post(
        "/monitoring/sessions", json={"patient_id": patient_id, "scenario_id": "severe"}
    ).json()

    app.dependency_overrides[get_scenario_registry] = lambda: {}
    try:
        response = client.post(f"/monitoring/sessions/{session['session_id']}/start")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 409
    assert "no longer registered" in response.json()["detail"]
    # No orphaned simulation session and no partial state change.
    refetched = client.get(f"/monitoring/sessions/{session['session_id']}").json()
    assert refetched["status"] == "created"
    assert refetched["simulation_session_id"] is None


# --------------------------------------------------------------------------
# measurements / predictions / events (seeded directly; read-only endpoints)
# --------------------------------------------------------------------------


@pytest.fixture()
def session_id(client, patient_id) -> str:
    return client.post("/monitoring/sessions", json={"patient_id": patient_id}).json()["session_id"]


def test_get_measurements_returns_seeded_rows(client, session_id):
    MonitoringRepository(get_connection()).record_measurement(session_id, 1.0, 90.0, 3.5, 0.4, {"a": 1})
    response = client.get(f"/monitoring/sessions/{session_id}/measurements")
    assert response.status_code == 200
    measurements = response.json()["measurements"]
    assert len(measurements) == 1
    assert measurements[0]["pressure_mmhg"] == 90.0
    assert measurements[0]["geometry"] == {"a": 1}


def test_get_measurements_unknown_session_returns_404(client):
    assert client.get("/monitoring/sessions/does-not-exist/measurements").status_code == 404


def test_get_recent_measurements_respects_limit(client, session_id):
    repo = MonitoringRepository(get_connection())
    for i in range(5):
        repo.record_measurement(session_id, float(i), float(i), float(i), float(i), None)

    response = client.get(f"/monitoring/sessions/{session_id}/measurements/recent", params={"limit": 2})
    assert response.status_code == 200
    assert len(response.json()["measurements"]) == 2


def test_get_recent_measurements_rejects_non_positive_limit(client, session_id):
    response = client.get(f"/monitoring/sessions/{session_id}/measurements/recent", params={"limit": 0})
    assert response.status_code == 422


def test_get_predictions_returns_seeded_rows_with_disclaimer(client, session_id):
    MonitoringRepository(get_connection()).record_prediction(session_id, "severe", 0.91, "random_forest_v1", "disclaimer text")
    response = client.get(f"/monitoring/sessions/{session_id}/predictions")
    assert response.status_code == 200
    predictions = response.json()["predictions"]
    assert len(predictions) == 1
    assert predictions[0]["flow_state"] == "severe"
    assert predictions[0]["disclaimer"] == "disclaimer text"


def test_get_predictions_unknown_session_returns_404(client):
    assert client.get("/monitoring/sessions/does-not-exist/predictions").status_code == 404


def test_get_events_returns_seeded_rows(client, session_id):
    MonitoringRepository(get_connection()).record_event(session_id, "threshold_crossed", "warning", "message")
    response = client.get(f"/monitoring/sessions/{session_id}/events")
    assert response.status_code == 200
    events = response.json()["events"]
    assert len(events) == 1
    assert events[0]["event_type"] == "threshold_crossed"
    assert events[0]["resolved"] is False


def test_get_events_unknown_session_returns_404(client):
    assert client.get("/monitoring/sessions/does-not-exist/events").status_code == 404
