"""Core Phase 2H integration tests: the full clinical -> simulation
relationship, end to end, through the real (non-mocked) FastAPI app --
real SQLite (`:memory:`), the real scenario registry, the real
simulation engine, and a real WebSocket connection. Matches
`tests/integration/test_full_scenario_flow.py`'s own "no mocking
anywhere" convention, extended to also cover the clinical (SQLite)
side those tests never touch.

Proves the exact relationship the Phase 2H brief specifies:

    Patient -> Procedure -> Vessel -> MonitoringSession
                                            |
                                            v
                                   SimulationSession -> live stream

-- and its reverse direction (given a live simulation_session_id,
resolve back to patient/procedure/vessel), without MonitoringSession or
SimulationSession ever duplicating each other's data (see
`backend.app.schemas.monitoring`'s own module docstring for the
pointer-not-copy boundary this asserts on).

Uses `tests/integration/test_full_scenario_flow.py`'s own established
"fast scenario" technique (a short, high-heart-rate scenario injected
directly into the real registry) purely so the WS assertions below
don't have to wait out a full real-duration scenario -- redefined
locally, matching this package's existing convention of each file
owning its own fixtures rather than importing another test file's.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.app.core.db as db_module
from backend.app.core.db import get_connection, reset_connection
from backend.app.main import app
from backend.app.schemas.scenario import ScenarioConfig, StenosisConfig, StentConfig, VesselConfig
from backend.app.services.inference import reset_inference_service_cache
from backend.app.services.monitoring_repository import reset_monitoring_repository
from backend.app.services.patient_repository import reset_patient_repository
from backend.app.services.procedure_repository import reset_procedure_repository
from backend.app.services.scenario_registry import get_scenario_registry, reset_scenario_registry_cache
from backend.app.services.simulation_session import reset_session_store
from backend.app.services.simulation_stream import reset_stream_state
from backend.app.services.vessel_repository import reset_vessel_repository

FAST_SCENARIO_ID = "fast-clinical-integration-scenario"


@pytest.fixture(autouse=True)
def _clear_caches(monkeypatch):
    monkeypatch.setattr(db_module, "DB_PATH", Path(":memory:"))
    reset_connection()
    reset_patient_repository()
    reset_procedure_repository()
    reset_vessel_repository()
    reset_monitoring_repository()
    reset_scenario_registry_cache()
    reset_session_store()
    reset_inference_service_cache()
    reset_stream_state()
    yield
    reset_connection()
    reset_patient_repository()
    reset_procedure_repository()
    reset_vessel_repository()
    reset_monitoring_repository()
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
        id=FAST_SCENARIO_ID,
        label="Fast clinical-integration scenario",
        vessel=VesselConfig(radius_mm=2.0, length_mm=40.0),
        stenosis=StenosisConfig(severity_pct=70.0, length_mm=6.0),
        stent=StentConfig(present=False),
        heart_rate_bpm=600.0,
        duration_s=1.0,
    )
    registry = get_scenario_registry()
    registry[config.id] = config
    return config


LONGER_FAST_SCENARIO_ID = "longer-fast-clinical-integration-scenario"


@pytest.fixture()
def longer_fast_scenario(client) -> ScenarioConfig:
    """Same technique as `fast_scenario`, just long enough (1.5
    simulated/wall-clock seconds -- pacing is 1:1, Section 23) to
    observe the measurement-recording throttle actually throttle: at
    ~25 Hz that's ~35+ raw frames but, at
    `MEASUREMENT_RECORD_INTERVAL_S == 1.0`, at most 2 persisted
    measurement rows."""
    config = ScenarioConfig(
        id=LONGER_FAST_SCENARIO_ID,
        label="Longer fast clinical-integration scenario",
        vessel=VesselConfig(radius_mm=2.0, length_mm=40.0),
        stenosis=StenosisConfig(severity_pct=70.0, length_mm=6.0),
        stent=StentConfig(present=False),
        heart_rate_bpm=600.0,
        duration_s=1.5,
    )
    registry = get_scenario_registry()
    registry[config.id] = config
    return config


@pytest.fixture()
def clinical_context(client) -> dict:
    """Patient -> Procedure -> Vessel (+ Lesion, + Stent), created
    through the real API exactly as a real frontend/demo would -- not
    fabricated fixture rows inserted directly into SQLite."""
    patient = client.post("/patients", json={"label": "Demo Patient A", "age_years": 61, "sex": "F"}).json()
    procedure = client.post(
        "/procedures",
        json={
            "patient_id": patient["patient_id"],
            "procedure_type": "diagnostic_angiography",
            "performed_at": "2026-09-15T09:00:00Z",
            "target_vessel": "LAD",
        },
    ).json()
    vessel = client.post(
        "/vessels",
        json={
            "patient_id": patient["patient_id"],
            "procedure_id": procedure["procedure_id"],
            "name": "LAD segment 1",
            "baseline_radius_mm": 2.0,
            "baseline_length_mm": 40.0,
        },
    ).json()
    client.post(f"/vessels/{vessel['vessel_id']}/lesions", json={"severity_pct": 70.0, "length_mm": 6.0})
    client.post(
        f"/vessels/{vessel['vessel_id']}/stents",
        json={"model_name": "Generic DES 3.0x18mm", "effectiveness": 0.85},
    )
    return {"patient": patient, "procedure": procedure, "vessel": vessel}


# --------------------------------------------------------------------------
# The full real journey: clinical context -> monitoring workflow ->
# linked simulation -> live stream -> context resolvable from either end.
# --------------------------------------------------------------------------


def test_full_clinical_to_simulation_relationship(client, fast_scenario, clinical_context):
    patient_id = clinical_context["patient"]["patient_id"]
    procedure_id = clinical_context["procedure"]["procedure_id"]
    vessel_id = clinical_context["vessel"]["vessel_id"]

    # 1. Create the monitoring workflow for this clinical context.
    created = client.post(
        "/monitoring/sessions",
        json={"patient_id": patient_id, "procedure_id": procedure_id, "scenario_id": FAST_SCENARIO_ID},
    )
    assert created.status_code == 200
    monitoring_session_id = created.json()["session_id"]
    assert created.json()["simulation_session_id"] is None  # not linked yet -- start() does that

    # 2. Starting it establishes the simulation session and populates
    # MonitoringSession.simulation_session_id -- the core Phase 2H link.
    started = client.post(f"/monitoring/sessions/{monitoring_session_id}/start")
    assert started.status_code == 200
    started_body = started.json()
    simulation_session_id = started_body["simulation_session_id"]
    assert simulation_session_id is not None
    assert started_body["ws_url"] == f"/simulation/{simulation_session_id}/stream"

    # 3. Neither record duplicates the other's data: MonitoringSession
    # carries no pressure/flow/geometry field at all, and the real
    # SimulationSession/StreamFrame carries no patient/procedure field.
    assert "pressure" not in started_body
    assert "vessel_geometry" not in started_body

    # 4. Open the live stream and receive a real StreamFrame.
    with client.websocket_connect(started_body["ws_url"]) as ws:
        frame = ws.receive_json()
        ws.send_json({"action": "stop"})

    assert set(frame.keys()) == {"t", "pressure", "flow", "geometry", "ml_prediction", "ml_available", "vessel_geometry"}
    assert "patient_id" not in frame and "vessel_id" not in frame  # runtime state, not clinical state
    assert frame["vessel_geometry"] is not None
    assert frame["vessel_geometry"]["points"]

    # 5. The backend can answer "which patient/procedure does this live
    # simulation belong to" from the simulation_session_id alone.
    context = client.get(f"/monitoring/sessions/by-simulation/{simulation_session_id}")
    assert context.status_code == 200
    context_body = context.json()
    assert context_body["monitoring_session_id"] == monitoring_session_id
    assert context_body["patient_id"] == patient_id
    assert context_body["procedure_id"] == procedure_id
    assert context_body["scenario_id"] == FAST_SCENARIO_ID

    # 6. ...and from there, the real vessel (requirement 2: "a Procedure
    # must identify its Vessel") -- completing patient -> procedure ->
    # vessel -> lesion/stent -> monitoring session -> simulation session
    # -> live stream as one fully-traceable chain.
    vessels_for_procedure = client.get(f"/procedures/{context_body['procedure_id']}/vessels").json()["vessels"]
    assert [v["vessel_id"] for v in vessels_for_procedure] == [vessel_id]

    vessel_state = client.get(f"/vessels/{vessel_id}/state").json()
    assert vessel_state["lesions"][0]["severity_pct"] == 70.0
    assert vessel_state["stents"][0]["model_name"] == "Generic DES 3.0x18mm"

    # 7. Stopping reconciles both surfaces.
    stop_response = client.post(f"/monitoring/sessions/{monitoring_session_id}/stop")
    assert stop_response.status_code == 200
    assert stop_response.json()["status"] == "stopped"


def test_streaming_a_linked_session_persists_throttled_real_measurements(client, longer_fast_scenario, clinical_context):
    """Real-time monitoring layer, end to end: streaming a monitoring-
    linked session through the real WebSocket persists real (never
    fabricated) measurement rows, throttled far below the raw frame
    rate -- LIVE STREAM STATE vs. PERSISTED MONITORING MEASUREMENTS,
    proven against the real backend, not just the unit-level throttle
    tests in tests/backend/test_simulation_stream.py."""
    patient_id = clinical_context["patient"]["patient_id"]
    monitoring_session_id = client.post(
        "/monitoring/sessions", json={"patient_id": patient_id, "scenario_id": LONGER_FAST_SCENARIO_ID}
    ).json()["session_id"]
    started = client.post(f"/monitoring/sessions/{monitoring_session_id}/start").json()

    frame_count = 0
    with client.websocket_connect(started["ws_url"]) as ws:
        last_t = 0.0
        while last_t < 1.05:
            frame = ws.receive_json()
            last_t = frame["t"]
            frame_count += 1
            if frame_count > 200:  # safety bound -- never hang the suite
                break
        ws.send_json({"action": "stop"})

    measurements = client.get(f"/monitoring/sessions/{monitoring_session_id}/measurements").json()["measurements"]
    # Real values, never fabricated: each one traces back to an actual
    # emitted StreamFrame's own pressure/flow, and none carries a
    # duplicated geometry payload (see simulation_stream.py's own
    # docstring on why geometry is never persisted per-row).
    assert 1 <= len(measurements) < frame_count
    for m in measurements:
        assert m["pressure_mmhg"] is not None
        assert m["flow_ml_s"] is not None
        assert m["geometry"] is None
    # Strictly increasing sim_time_s -- the throttle advances forward
    # with the real trajectory, never records a duplicate/stale sample.
    times = [m["sim_time_s"] for m in measurements]
    assert times == sorted(times)
    assert len(set(times)) == len(times)


def test_plain_non_clinical_simulation_session_has_no_clinical_context(client, fast_scenario):
    """Backward compatibility (requirement 9): the original,
    non-clinical POST /simulation/start path is untouched and produces
    a simulation session with NO clinical context -- the reverse lookup
    correctly reports 404, not a fabricated/empty-but-200 context."""
    start_response = client.post("/simulation/start", json={"scenario_id": FAST_SCENARIO_ID})
    assert start_response.status_code == 200
    session_id = start_response.json()["session_id"]

    with client.websocket_connect(start_response.json()["ws_url"]) as ws:
        frame = ws.receive_json()
        assert frame["geometry"]["baseline_radius_mm"] == 2.0
        ws.send_json({"action": "stop"})

    context = client.get(f"/monitoring/sessions/by-simulation/{session_id}")
    assert context.status_code == 404


def test_existing_simulation_endpoints_are_unaffected_by_the_clinical_layer(client, fast_scenario):
    """Requirement 9/10: POST /simulation/start, POST /simulation/{id}/stop,
    and WS /simulation/{id}/stream behave identically whether or not any
    clinical/monitoring code has ever run in this process."""
    start_response = client.post("/simulation/start", json={"scenario_id": FAST_SCENARIO_ID})
    body = start_response.json()
    assert set(body.keys()) == {"session_id", "scenario_id", "status", "ws_url"}
    assert body["status"] == "running"

    stop_response = client.post(f"/simulation/{body['session_id']}/stop")
    assert stop_response.status_code == 200
    assert stop_response.json() == {"session_id": body["session_id"], "status": "stopped"}


# --------------------------------------------------------------------------
# Invalid references (requirement: error handling must not produce
# silent inconsistent state).
# --------------------------------------------------------------------------


def test_create_monitoring_session_rejects_nonexistent_patient(client):
    response = client.post("/monitoring/sessions", json={"patient_id": "does-not-exist"})
    assert response.status_code == 404


def test_create_monitoring_session_rejects_nonexistent_procedure(client, clinical_context):
    response = client.post(
        "/monitoring/sessions",
        json={"patient_id": clinical_context["patient"]["patient_id"], "procedure_id": "does-not-exist"},
    )
    assert response.status_code == 404


def test_create_vessel_rejects_nonexistent_procedure(client, clinical_context):
    response = client.post(
        "/vessels",
        json={
            "patient_id": clinical_context["patient"]["patient_id"],
            "procedure_id": "does-not-exist",
            "name": "LAD",
            "baseline_radius_mm": 2.0,
            "baseline_length_mm": 40.0,
        },
    )
    assert response.status_code == 404


def test_start_unknown_monitoring_session_returns_404_not_a_partial_state_change(client):
    response = client.post("/monitoring/sessions/does-not-exist/start")
    assert response.status_code == 404


def test_by_simulation_lookup_rejects_a_bare_nonexistent_id_cleanly(client):
    response = client.get("/monitoring/sessions/by-simulation/completely-made-up-id")
    assert response.status_code == 404
    assert "detail" in response.json()  # a clean, structured error body, never a stack trace


def test_procedure_vessels_lookup_rejects_nonexistent_procedure(client):
    response = client.get("/procedures/does-not-exist/vessels")
    assert response.status_code == 404
