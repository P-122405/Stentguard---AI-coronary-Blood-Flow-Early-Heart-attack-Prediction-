"""Core Phase 1: MonitoringSession/Measurement/Prediction/Event router
(Core Phase 1 API design: "create session", "retrieve session", "list
sessions for patient", "start/stop session lifecycle", "retrieve
session measurements", "retrieve recent measurements", "retrieve
session prediction history", "retrieve session events").

No router-level prefix, for the same reason `backend.app.api.procedures`
has none: routes span `/monitoring/sessions/...` and the patient-nested
`/patients/{patient_id}/monitoring-sessions`.

`create_monitoring_session` validates `patient_id` (always), and
`procedure_id`/`scenario_id` when given -- a procedure must belong to
the same patient, and a scenario must be one of the existing MVP
registry's ids (`Depends(get_scenario_registry)`, reused unmodified;
never a second scenario source). `simulation_session_id` is stored
as-is, unvalidated (see `backend.app.schemas.monitoring`'s docstring
for why).
"""
from __future__ import annotations

import json
import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from backend.app.schemas.monitoring import (
    PatientOverviewResponse,
    EventListResponse,
    EventResponse,
    MeasurementListResponse,
    MeasurementResponse,
    MonitoringSessionCreateRequest,
    MonitoringSessionListResponse,
    MonitoringSessionResponse,
    PredictionListResponse,
    PredictionResponse,
    SimulationClinicalContextResponse,
)
from backend.app.schemas.scenario import ScenarioConfig
from backend.app.schemas.simulation import SessionStatus as SimulationSessionStatus
from backend.app.services.clinical_scenario import (
    ClinicalConfigurationError,
    ClinicalOwnershipError,
    build_clinical_scenario_config,
    validate_vessel_ownership,
)
from backend.app.services.monitoring_repository import (
    InvalidSessionTransitionError,
    MonitoringRepository,
    MonitoringSessionNotFoundError,
    get_monitoring_repository,
)
from backend.app.services.patient_repository import PatientRepository, get_patient_repository
from backend.app.services.patient_overview import build_patient_overview
from backend.app.services.procedure_repository import ProcedureNotFoundError, ProcedureRepository, get_procedure_repository
from backend.app.services.scenario_registry import get_scenario_registry
from backend.app.services.simulation_session import SessionNotFoundError, SimulationSessionStore, get_session_store
from backend.app.services.vessel_repository import VesselNotFoundError, VesselRepository, get_vessel_repository

router = APIRouter(tags=["monitoring"])


@router.get(
    "/monitoring/patient-overview",
    response_model=PatientOverviewResponse,
    summary="Patient list for the monitoring dashboard",
    description=(
        "One row per patient: their most recent vessel, its latest lesion and latest deployed stent "
        "(the values Start Monitoring simulates), and whether the patient can be monitored "
        "(requires a vessel and a deployed stent). Read-only."
    ),
)
def get_patient_overview(
    patients: PatientRepository = Depends(get_patient_repository),
    vessels: VesselRepository = Depends(get_vessel_repository),
) -> PatientOverviewResponse:
    return PatientOverviewResponse(patients=build_patient_overview(patients, vessels))


def _ws_url(simulation_session_id: str) -> str:
    """Mirrors `backend.app.api.simulation._ws_url` exactly (same
    relative-path convention) -- duplicated rather than imported across
    routers, matching this codebase's existing tolerance for a small,
    independently-tested restatement over a cross-router dependency
    (e.g. `stenosis_profile.py` re-deriving a formula instead of
    importing across a module-ownership boundary)."""
    return f"/simulation/{simulation_session_id}/stream"


def _session_response(row: sqlite3.Row) -> MonitoringSessionResponse:
    simulation_session_id = row["simulation_session_id"]
    return MonitoringSessionResponse(
        session_id=row["session_id"],
        patient_id=row["patient_id"],
        procedure_id=row["procedure_id"],
        vessel_id=row["vessel_id"],
        simulation_session_id=simulation_session_id,
        scenario_id=row["scenario_id"],
        status=row["status"],
        started_at=row["started_at"],
        ended_at=row["ended_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        ws_url=_ws_url(simulation_session_id) if simulation_session_id else None,
    )


def _measurement_response(row: sqlite3.Row) -> MeasurementResponse:
    geometry = json.loads(row["geometry_json"]) if row["geometry_json"] else None
    return MeasurementResponse(
        measurement_id=row["measurement_id"],
        session_id=row["session_id"],
        recorded_at=row["recorded_at"],
        sim_time_s=row["sim_time_s"],
        pressure_mmhg=row["pressure_mmhg"],
        flow_ml_s=row["flow_ml_s"],
        velocity_m_s=row["velocity_m_s"],
        geometry=geometry,
    )


def _prediction_response(row: sqlite3.Row) -> PredictionResponse:
    return PredictionResponse(
        prediction_id=row["prediction_id"],
        session_id=row["session_id"],
        recorded_at=row["recorded_at"],
        flow_state=row["flow_state"],
        confidence=row["confidence"],
        model_version=row["model_version"],
        disclaimer=row["disclaimer"],
    )


def _event_response(row: sqlite3.Row) -> EventResponse:
    return EventResponse(
        event_id=row["event_id"],
        session_id=row["session_id"],
        recorded_at=row["recorded_at"],
        event_type=row["event_type"],
        severity=row["severity"],
        message=row["message"],
        resolved=bool(row["resolved"]),
    )


# --------------------------------------------------------------------------
# Session lifecycle.
# --------------------------------------------------------------------------


@router.post(
    "/monitoring/sessions",
    response_model=MonitoringSessionResponse,
    summary="Create a monitoring session (status: created)",
    responses={
        404: {"description": "patient_id, procedure_id, vessel_id, or scenario_id does not exist / does not belong together."},
        422: {"description": "vessel_id and scenario_id were both given (mutually exclusive)."},
    },
)
def create_monitoring_session(
    request: MonitoringSessionCreateRequest,
    monitoring: MonitoringRepository = Depends(get_monitoring_repository),
    patients: PatientRepository = Depends(get_patient_repository),
    procedures: ProcedureRepository = Depends(get_procedure_repository),
    vessels: VesselRepository = Depends(get_vessel_repository),
    scenarios: dict[str, ScenarioConfig] = Depends(get_scenario_registry),
) -> MonitoringSessionResponse:
    if not patients.exists(request.patient_id):
        raise HTTPException(status_code=404, detail=f"unknown patient id: {request.patient_id!r}")

    if request.procedure_id is not None:
        try:
            procedure = procedures.get(request.procedure_id)
        except ProcedureNotFoundError:
            raise HTTPException(status_code=404, detail=f"unknown procedure id: {request.procedure_id!r}")
        if procedure["patient_id"] != request.patient_id:
            raise HTTPException(
                status_code=404,
                detail=f"procedure {request.procedure_id!r} does not belong to patient {request.patient_id!r}",
            )

    if request.vessel_id is not None:
        try:
            vessel = vessels.get_vessel(request.vessel_id)
        except VesselNotFoundError:
            raise HTTPException(status_code=404, detail=f"unknown vessel id: {request.vessel_id!r}")
        try:
            validate_vessel_ownership(vessel, patient_id=request.patient_id, procedure_id=request.procedure_id)
        except ClinicalOwnershipError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    if request.scenario_id is not None and request.scenario_id not in scenarios:
        raise HTTPException(status_code=404, detail=f"unknown scenario id: {request.scenario_id!r}")

    row = monitoring.create_session(
        patient_id=request.patient_id,
        procedure_id=request.procedure_id,
        vessel_id=request.vessel_id,
        scenario_id=request.scenario_id,
        simulation_session_id=request.simulation_session_id,
    )
    return _session_response(row)


@router.get(
    "/monitoring/sessions/{session_id}",
    response_model=MonitoringSessionResponse,
    summary="Retrieve one monitoring session",
    responses={404: {"description": "No monitoring session with this id exists."}},
)
def get_monitoring_session(
    session_id: str,
    monitoring: MonitoringRepository = Depends(get_monitoring_repository),
) -> MonitoringSessionResponse:
    try:
        row = monitoring.get_session(session_id)
    except MonitoringSessionNotFoundError:
        raise HTTPException(status_code=404, detail=f"unknown monitoring session id: {session_id!r}")
    return _session_response(row)


@router.get(
    "/patients/{patient_id}/monitoring-sessions",
    response_model=MonitoringSessionListResponse,
    summary="List all monitoring sessions for one patient",
    responses={404: {"description": "No patient with this id exists."}},
)
def list_monitoring_sessions_for_patient(
    patient_id: str,
    monitoring: MonitoringRepository = Depends(get_monitoring_repository),
    patients: PatientRepository = Depends(get_patient_repository),
) -> MonitoringSessionListResponse:
    if not patients.exists(patient_id):
        raise HTTPException(status_code=404, detail=f"unknown patient id: {patient_id!r}")
    return MonitoringSessionListResponse(
        sessions=[_session_response(row) for row in monitoring.list_for_patient(patient_id)]
    )


@router.get(
    "/monitoring/sessions/by-simulation/{simulation_session_id}",
    response_model=SimulationClinicalContextResponse,
    summary="Resolve the clinical context (patient/procedure) for a live simulation session, if any",
    description=(
        "Core Phase 2H, Requirement 7: the reverse lookup of the clinical -> "
        "simulation link POST .../start establishes. 404 if no MonitoringSession "
        "was ever linked to this simulation_session_id (the normal case for a "
        "session started via the plain, non-clinical POST /simulation/start). "
        "When found, simulation_session_live reports whether the simulation "
        "session is still actually present in the (in-memory, non-persistent) "
        "SimulationSessionStore right now -- false for a 'stale' monitoring "
        "session (e.g. after a backend restart, or once the session has ended) "
        "without that being an error."
    ),
    responses={404: {"description": "No monitoring session references this simulation_session_id."}},
)
def get_clinical_context_for_simulation_session(
    simulation_session_id: str,
    monitoring: MonitoringRepository = Depends(get_monitoring_repository),
    sim_store: SimulationSessionStore = Depends(get_session_store),
) -> SimulationClinicalContextResponse:
    row = monitoring.get_by_simulation_session_id(simulation_session_id)
    if row is None:
        raise HTTPException(
            status_code=404,
            detail=f"no monitoring session references simulation session id: {simulation_session_id!r}",
        )

    try:
        sim_session = sim_store.get(simulation_session_id)
        # "Live" means still actually streamable, not merely "the id is
        # known" -- a STOPPED session (trajectory finished, explicitly
        # stopped, or stopped via a different surface entirely, as in
        # the reverse-lookup test for this exact case) would otherwise
        # be reported live even though reconnecting its WS immediately
        # closes with 4409. A SessionNotFoundError (unknown id, or the
        # in-memory store lost it across a backend restart) is the
        # other, more obviously "stale" case -- both resolve to False.
        simulation_session_live = sim_session.status == SimulationSessionStatus.RUNNING
    except SessionNotFoundError:
        simulation_session_live = False

    return SimulationClinicalContextResponse(
        monitoring_session_id=row["session_id"],
        patient_id=row["patient_id"],
        procedure_id=row["procedure_id"],
        scenario_id=row["scenario_id"],
        monitoring_status=row["status"],
        simulation_session_id=simulation_session_id,
        simulation_session_live=simulation_session_live,
    )


@router.post(
    "/monitoring/sessions/{session_id}/start",
    response_model=MonitoringSessionResponse,
    summary="Transition a monitoring session from created to running",
    description=(
        "If this session has a vessel_id and no simulation_session_id yet, "
        "this derives a patient-specific ScenarioConfig from that vessel's "
        "recorded lesion/stent data (Core Phase 2I) and starts a real "
        "SimulationSessionStore session for it. Else, if this session has a "
        "scenario_id and no simulation_session_id yet, this starts a real "
        "SimulationSessionStore session for that preset scenario (the same "
        "engine POST /simulation/start uses) -- the original sprint-fix "
        "behavior, unchanged. A session created without either, or one that "
        "already has a simulation_session_id (set explicitly at create "
        "time), only transitions status, exactly as before. vessel_id and "
        "scenario_id are mutually exclusive at create time, so at most one "
        "of these two branches can ever apply to a given session."
    ),
    responses={
        404: {"description": "No monitoring session with this id exists, or its linked vessel is no longer valid."},
        409: {"description": "The session is not in the 'created' state."},
        422: {"description": "The vessel's clinical data cannot produce a valid simulation configuration."},
    },
)
def start_monitoring_session(
    session_id: str,
    monitoring: MonitoringRepository = Depends(get_monitoring_repository),
    scenarios: dict[str, ScenarioConfig] = Depends(get_scenario_registry),
    vessels: VesselRepository = Depends(get_vessel_repository),
    sim_store: SimulationSessionStore = Depends(get_session_store),
) -> MonitoringSessionResponse:
    try:
        session = monitoring.get_session(session_id)
    except MonitoringSessionNotFoundError:
        raise HTTPException(status_code=404, detail=f"unknown monitoring session id: {session_id!r}")

    if session["status"] != "created":
        raise HTTPException(
            status_code=409, detail=f"session {session_id} is {session['status']!r}, not 'created'"
        )

    new_simulation_session_id: str | None = None
    if session["vessel_id"] and not session["simulation_session_id"]:
        # Core Phase 2I: the clinical monitoring path. Re-derived fresh at
        # start time (never cached from create time) so it reflects
        # whatever lesion/stent rows exist right now -- a lesion/stent
        # added after the session was created but before it starts is
        # still picked up. Ownership is re-validated defensively here too
        # (build_clinical_scenario_config calls validate_vessel_ownership
        # again), mirroring the scenario_id branch's own "defensive, not
        # reachable in normal operation" re-check below.
        try:
            clinical_result = build_clinical_scenario_config(
                vessel_id=session["vessel_id"],
                patient_id=session["patient_id"],
                procedure_id=session["procedure_id"],
                vessels=vessels,
            )
        except ClinicalOwnershipError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ClinicalConfigurationError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        sim_session = sim_store.start(
            clinical_result.scenario_config,
            monitoring_session_id=session_id,
            progression=clinical_result.progression,
        )
        new_simulation_session_id = sim_session.session_id
    elif session["scenario_id"] and not session["simulation_session_id"]:
        # Defensive, not reachable in normal operation: create_monitoring_session
        # already validated scenario_id against this same registry, which is
        # loaded once at startup and never mutated at runtime. Guarded anyway
        # (Core Phase 2H error-handling requirement: "simulation start failure"
        # must never surface as an unhandled 500/raw KeyError) rather than
        # trusting an invariant this handler doesn't itself enforce.
        scenario_config = scenarios.get(session["scenario_id"])
        if scenario_config is None:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"cannot start simulation: scenario {session['scenario_id']!r} is no longer registered"
                ),
            )
        sim_session = sim_store.start(scenario_config, monitoring_session_id=session_id)
        new_simulation_session_id = sim_session.session_id

    try:
        row = monitoring.start_session(session_id, simulation_session_id=new_simulation_session_id)
    except InvalidSessionTransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return _session_response(row)


@router.post(
    "/monitoring/sessions/{session_id}/stop",
    response_model=MonitoringSessionResponse,
    summary="Transition a monitoring session from running to stopped",
    responses={
        404: {"description": "No monitoring session with this id exists."},
        409: {"description": "The session is not in the 'running' state."},
    },
)
def stop_monitoring_session(
    session_id: str,
    monitoring: MonitoringRepository = Depends(get_monitoring_repository),
) -> MonitoringSessionResponse:
    try:
        row = monitoring.stop_session(session_id)
    except MonitoringSessionNotFoundError:
        raise HTTPException(status_code=404, detail=f"unknown monitoring session id: {session_id!r}")
    except InvalidSessionTransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return _session_response(row)


# --------------------------------------------------------------------------
# Read-only session sub-resources (Measurement / Prediction / Event).
# --------------------------------------------------------------------------


def _require_session(monitoring: MonitoringRepository, session_id: str) -> None:
    try:
        monitoring.get_session(session_id)
    except MonitoringSessionNotFoundError:
        raise HTTPException(status_code=404, detail=f"unknown monitoring session id: {session_id!r}")


@router.get(
    "/monitoring/sessions/{session_id}/measurements",
    response_model=MeasurementListResponse,
    summary="Retrieve all recorded measurements for one session",
    responses={404: {"description": "No monitoring session with this id exists."}},
)
def get_session_measurements(
    session_id: str,
    monitoring: MonitoringRepository = Depends(get_monitoring_repository),
) -> MeasurementListResponse:
    _require_session(monitoring, session_id)
    return MeasurementListResponse(measurements=[_measurement_response(row) for row in monitoring.list_measurements(session_id)])


@router.get(
    "/monitoring/sessions/{session_id}/measurements/recent",
    response_model=MeasurementListResponse,
    summary="Retrieve the most recent N measurements for one session (chronological order)",
    responses={404: {"description": "No monitoring session with this id exists."}},
)
def get_recent_session_measurements(
    session_id: str,
    limit: int = 50,
    monitoring: MonitoringRepository = Depends(get_monitoring_repository),
) -> MeasurementListResponse:
    _require_session(monitoring, session_id)
    if limit < 1:
        raise HTTPException(status_code=422, detail="limit must be >= 1")
    return MeasurementListResponse(
        measurements=[_measurement_response(row) for row in monitoring.list_measurements(session_id, limit=limit)]
    )


@router.get(
    "/monitoring/sessions/{session_id}/predictions",
    response_model=PredictionListResponse,
    summary="Retrieve the ML prediction history for one session",
    responses={404: {"description": "No monitoring session with this id exists."}},
)
def get_session_predictions(
    session_id: str,
    monitoring: MonitoringRepository = Depends(get_monitoring_repository),
) -> PredictionListResponse:
    _require_session(monitoring, session_id)
    return PredictionListResponse(predictions=[_prediction_response(row) for row in monitoring.list_predictions(session_id)])


@router.get(
    "/monitoring/sessions/{session_id}/events",
    response_model=EventListResponse,
    summary="Retrieve the event history for one session",
    responses={404: {"description": "No monitoring session with this id exists."}},
)
def get_session_events(
    session_id: str,
    monitoring: MonitoringRepository = Depends(get_monitoring_repository),
) -> EventListResponse:
    _require_session(monitoring, session_id)
    return EventListResponse(events=[_event_response(row) for row in monitoring.list_events(session_id)])
