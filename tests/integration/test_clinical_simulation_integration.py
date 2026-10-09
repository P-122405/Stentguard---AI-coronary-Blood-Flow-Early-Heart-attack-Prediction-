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

import time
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
from backend.app.services.simulation_session import get_session_store, reset_session_store
from backend.app.services.simulation_stream import reset_stream_state
from backend.app.services.vessel_repository import reset_vessel_repository
from simulation.stentguard_sim.physics.stent import DEFAULT_STENT_EFFECTIVENESS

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

    assert set(frame.keys()) == {
        "t", "pressure", "flow", "geometry", "ml_prediction", "ml_available", "vessel_geometry",
        "velocity", "reference", "comparison", "ml_window_index",
    }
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


# --------------------------------------------------------------------------
# Core Phase 2I: patient-specific clinical simulation, end to end. Proves
# the exact relationship this phase's brief specifies:
#
#     Patient -> Procedure -> Vessel -> Lesion/Stent -> MonitoringSession
#                                                             |
#                                                             v
#                                        patient-specific ScenarioConfig
#                                                             |
#                                                             v
#                                        SimulationSession -> live stream
#                                                             |
#                                                             v
#                                                     ML inference + persistence
#
# -- and, critically, that the clinical values *causally* drive the
# result: this is not merely "both records exist" but "the specific
# severity/effectiveness recorded changes what gets simulated."
# --------------------------------------------------------------------------


@pytest.fixture()
def bare_clinical_context(client) -> dict:
    """Same shape as `clinical_context` but with NO lesion/stent added
    yet -- this test suite adds its own, in a controlled order, to
    prove *which* one gets selected."""
    patient = client.post("/patients", json={"label": "Demo Patient B", "age_years": 58, "sex": "M"}).json()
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
            "baseline_radius_mm": 2.5,
            "baseline_length_mm": 40.0,
        },
    ).json()
    return {"patient": patient, "procedure": procedure, "vessel": vessel}


def test_patient_specific_clinical_simulation_end_to_end(client, bare_clinical_context):
    """The mandatory end-to-end test: create patient -> procedure ->
    vessel -> (two lesions, three stents with mixed deployment states)
    -> monitoring session -> start -> prove the *latest* lesion and the
    *latest deployed* stent were the ones actually used by the real
    running SimulationSession -- not merely that all these rows exist
    in SQLite."""
    patient_id = bare_clinical_context["patient"]["patient_id"]
    procedure_id = bare_clinical_context["procedure"]["procedure_id"]
    vessel_id = bare_clinical_context["vessel"]["vessel_id"]

    # Two lesions, recorded in order -- the second (75%) must win.
    client.post(f"/vessels/{vessel_id}/lesions", json={"location_frac": 0.3, "severity_pct": 20.0, "length_mm": 4.0})
    latest_lesion = client.post(
        f"/vessels/{vessel_id}/lesions", json={"location_frac": 0.6, "severity_pct": 75.0, "length_mm": 8.0}
    ).json()

    # Three stents: a planned one (must be ignored), an older deployed
    # one, and the newest deployed one with an explicit effectiveness --
    # the newest deployed stent must win, not the newest stent overall.
    client.post(f"/vessels/{vessel_id}/stents", json={"model_name": "Planned", "deployment_state": "planned", "effectiveness": 0.99})
    client.post(f"/vessels/{vessel_id}/stents", json={"model_name": "OlderDeployed", "effectiveness": 0.6})
    latest_stent = client.post(
        f"/vessels/{vessel_id}/stents", json={"model_name": "NewestDeployed", "effectiveness": 0.9}
    ).json()

    # Create + start the clinical monitoring session (vessel_id path,
    # no scenario_id -- must not silently fall back to a preset).
    session = client.post(
        "/monitoring/sessions",
        json={"patient_id": patient_id, "procedure_id": procedure_id, "vessel_id": vessel_id},
    ).json()
    assert session["vessel_id"] == vessel_id
    assert session["scenario_id"] is None

    started = client.post(f"/monitoring/sessions/{session['session_id']}/start")
    assert started.status_code == 200
    body = started.json()
    simulation_session_id = body["simulation_session_id"]
    assert simulation_session_id is not None
    # Still no scenario_id backfilled onto the persisted record -- the
    # derived clinical config's synthetic id is a SimulationSession
    # concern only, never written back into monitoring_sessions.scenario_id.
    assert body["scenario_id"] is None

    # Inspect the REAL, actually-running SimulationSession directly --
    # not a mock, not a re-derivation -- to prove causality, not just
    # coexistence.
    sim_session = get_session_store().get(simulation_session_id)
    assert sim_session.result.scenario.stenosis_percentage == pytest.approx(
        latest_lesion["severity_pct"] * (1 - latest_stent["effectiveness"])
    )
    assert sim_session.stent_effectiveness == latest_stent["effectiveness"]
    assert sim_session.result.scenario.baseline_radius_mm == 2.5
    assert sim_session.result.scenario.vessel_length_mm == 40.0
    assert sim_session.result.scenario.stenosis_length_mm == latest_lesion["length_mm"]

    # The live WebSocket stream still works for a clinically-derived
    # session -- same StreamFrame shape as the preset path. ml_prediction
    # is null until the first ML window completes (Phase 10's own
    # documented warmup behavior -- tests/backend/test_simulation_stream.py's
    # own convention), so loop a bounded number of frames for it to
    # appear rather than asserting it on frame 1.
    ml_prediction = None
    with client.websocket_connect(body["ws_url"]) as ws:
        first_frame = ws.receive_json()
        assert set(first_frame.keys()) == {
        "t", "pressure", "flow", "geometry", "ml_prediction", "ml_available", "vessel_geometry",
        "velocity", "reference", "comparison", "ml_window_index",
    }
        assert first_frame["vessel_geometry"]["points"]
        assert first_frame["ml_available"] is True

        # This session uses the clinical builder's default heart_rate_bpm
        # (75, see ScenarioParams -- no clinical field captures heart
        # rate), unlike test_simulation_stream.py's own fast_scenario
        # (600 bpm) -- so the first complete ML window (warmup 2 cycles +
        # window 2 cycles, ~3.2s of simulated/wall-clock time at 75 bpm)
        # takes noticeably longer to arrive at 25 Hz (~80 frames); 150
        # gives a safe margin without an unbounded wait.
        frame = first_frame
        for _ in range(150):
            if frame["ml_prediction"] is not None:
                ml_prediction = frame["ml_prediction"]
                break
            frame = ws.receive_json()
        ws.send_json({"action": "stop"})

    # ML inference still works for a clinically-derived session.
    assert ml_prediction is not None, "ml_prediction never appeared within 150 frames"
    assert "flow_state" in ml_prediction
    assert 0.0 <= ml_prediction["confidence"] <= 1.0

    # Monitoring persistence still works: the stop transition succeeds
    # and the session's clinical link (vessel_id) survives it.
    stop_response = client.post(f"/monitoring/sessions/{session['session_id']}/stop")
    assert stop_response.status_code == 200
    stopped_body = stop_response.json()
    assert stopped_body["status"] == "stopped"
    assert stopped_body["vessel_id"] == vessel_id


def test_changing_clinical_lesion_severity_changes_the_resulting_simulation(client, bare_clinical_context):
    """The causality requirement, isolated: same vessel, only the
    recorded lesion severity differs between two monitoring sessions ->
    the two real SimulationSessions must produce different
    stenosis_percentage values, proving the clinical record -- not a
    coincidence or a shared default -- drove the difference."""
    patient_id = bare_clinical_context["patient"]["patient_id"]
    vessel_id = bare_clinical_context["vessel"]["vessel_id"]

    def start_session_with_stenosis_percentage() -> float:
        session = client.post("/monitoring/sessions", json={"patient_id": patient_id, "vessel_id": vessel_id}).json()
        started = client.post(f"/monitoring/sessions/{session['session_id']}/start").json()
        sim_session = get_session_store().get(started["simulation_session_id"])
        return sim_session.result.scenario.stenosis_percentage

    client.post(f"/vessels/{vessel_id}/lesions", json={"severity_pct": 15.0, "length_mm": 4.0})
    low_severity_result = start_session_with_stenosis_percentage()

    client.post(f"/vessels/{vessel_id}/lesions", json={"severity_pct": 85.0, "length_mm": 5.0})
    high_severity_result = start_session_with_stenosis_percentage()

    assert low_severity_result == pytest.approx(15.0)
    assert high_severity_result == pytest.approx(85.0)
    assert low_severity_result != high_severity_result


def test_no_lesion_recorded_produces_a_healthy_zero_stenosis_simulation(client, bare_clinical_context):
    """Decision 2, proven end to end: a vessel with no recorded lesion
    starts a real simulation at 0% stenosis -- never a fabricated
    lesion, never a start-time failure."""
    patient_id = bare_clinical_context["patient"]["patient_id"]
    vessel_id = bare_clinical_context["vessel"]["vessel_id"]

    session = client.post("/monitoring/sessions", json={"patient_id": patient_id, "vessel_id": vessel_id}).json()
    started = client.post(f"/monitoring/sessions/{session['session_id']}/start").json()
    sim_session = get_session_store().get(started["simulation_session_id"])
    assert sim_session.result.scenario.stenosis_percentage == 0.0


def test_deployed_stent_with_null_effectiveness_uses_the_documented_fallback_end_to_end(client, bare_clinical_context):
    patient_id = bare_clinical_context["patient"]["patient_id"]
    vessel_id = bare_clinical_context["vessel"]["vessel_id"]
    client.post(f"/vessels/{vessel_id}/lesions", json={"severity_pct": 70.0, "length_mm": 6.0})
    client.post(f"/vessels/{vessel_id}/stents", json={"model_name": "NoEffectivenessOnRecord"})  # effectiveness omitted -> NULL

    session = client.post("/monitoring/sessions", json={"patient_id": patient_id, "vessel_id": vessel_id}).json()
    started = client.post(f"/monitoring/sessions/{session['session_id']}/start").json()
    sim_session = get_session_store().get(started["simulation_session_id"])

    assert sim_session.stent_effectiveness == DEFAULT_STENT_EFFECTIVENESS
    assert sim_session.result.scenario.stenosis_percentage == pytest.approx(70.0 * (1 - DEFAULT_STENT_EFFECTIVENESS))


def test_vessel_ownership_is_enforced_end_to_end(client, bare_clinical_context):
    """A monitoring session must not be able to use a vessel belonging
    to another patient, through the real API, not just the unit-level
    validate_vessel_ownership tests."""
    vessel_id = bare_clinical_context["vessel"]["vessel_id"]
    other_patient = client.post("/patients", json={"label": "Unrelated Patient"}).json()

    response = client.post(
        "/monitoring/sessions", json={"patient_id": other_patient["patient_id"], "vessel_id": vessel_id}
    )
    assert response.status_code == 404


def test_vessel_and_scenario_id_together_is_rejected_end_to_end(client, bare_clinical_context, fast_scenario):
    """The clinical monitoring path must never silently fall back to a
    preset -- an ambiguous request is rejected outright, not resolved
    by an undocumented precedence rule."""
    patient_id = bare_clinical_context["patient"]["patient_id"]
    vessel_id = bare_clinical_context["vessel"]["vessel_id"]
    response = client.post(
        "/monitoring/sessions",
        json={"patient_id": patient_id, "vessel_id": vessel_id, "scenario_id": FAST_SCENARIO_ID},
    )
    assert response.status_code == 422


def test_preset_scenario_path_is_unaffected_by_the_clinical_path(client, fast_scenario, clinical_context):
    """Backward compatibility: the original scenario_id path (used by
    `clinical_context` + `fast_scenario`, exactly as the pre-existing
    tests above already exercise) still produces a monitoring session
    with vessel_id left None -- the two paths never bleed into each
    other."""
    patient_id = clinical_context["patient"]["patient_id"]
    session = client.post(
        "/monitoring/sessions", json={"patient_id": patient_id, "scenario_id": FAST_SCENARIO_ID}
    ).json()
    assert session["vessel_id"] is None
    started = client.post(f"/monitoring/sessions/{session['session_id']}/start").json()
    assert started["simulation_session_id"] is not None


def test_disconnecting_stops_both_the_simulation_and_the_linked_monitoring_session(client, fast_scenario, clinical_context):
    """Continuous monitoring: a viewer that goes away without sending
    "stop" must not leave a session running forever. The simulation
    session and its linked MonitoringSession are both stopped, with
    ended_at set."""
    patient_id = clinical_context["patient"]["patient_id"]
    monitoring_session_id = client.post(
        "/monitoring/sessions", json={"patient_id": patient_id, "scenario_id": FAST_SCENARIO_ID}
    ).json()["session_id"]
    started = client.post(f"/monitoring/sessions/{monitoring_session_id}/start").json()

    with client.websocket_connect(started["ws_url"]) as ws:
        ws.receive_json()
    # exited without "stop" -- a plain disconnect

    body = {}
    for _ in range(50):
        body = client.get(f"/monitoring/sessions/{monitoring_session_id}").json()
        if body["status"] == "stopped":
            break
        time.sleep(0.02)
    assert body["status"] == "stopped"
    assert body["ended_at"] is not None
    assert client.get(f"/metrics/{started['simulation_session_id']}").json()["status"] == "stopped"


def test_measurement_writes_stay_throttled_over_a_long_continuous_stream(client, fast_scenario, clinical_context):
    """Streaming for several times the cached trajectory's length keeps
    persisted measurements at no more than one per simulated second."""
    patient_id = clinical_context["patient"]["patient_id"]
    monitoring_session_id = client.post(
        "/monitoring/sessions", json={"patient_id": patient_id, "scenario_id": FAST_SCENARIO_ID}
    ).json()["session_id"]
    started = client.post(f"/monitoring/sessions/{monitoring_session_id}/start").json()

    with client.websocket_connect(started["ws_url"]) as ws:
        last_t = 0.0
        while last_t < 3.2:
            last_t = ws.receive_json()["t"]
        ws.send_json({"action": "stop"})

    measurements = client.get(f"/monitoring/sessions/{monitoring_session_id}/measurements").json()["measurements"]
    assert 3 <= len(measurements) <= 5
    times = [m["sim_time_s"] for m in measurements]
    assert all(b - a >= 1.0 - 1e-9 for a, b in zip(times, times[1:]))
    predictions = client.get(f"/monitoring/sessions/{monitoring_session_id}/predictions").json()["predictions"]
    assert len(predictions) <= 3  # written only when the scored class/confidence changes
