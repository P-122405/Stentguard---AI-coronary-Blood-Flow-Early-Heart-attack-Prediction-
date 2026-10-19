"""Ward endpoints: start and stop monitoring for every patient, the summary stream,
and alarm acknowledgement. Everything runs in the simulated ward; see
`backend/app/services/ward.py` for the alarm rules."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect

from backend.app.api.monitoring import start_monitoring_session
from backend.app.schemas.ward import (
    WardAcknowledgeResponse,
    WardNotifyDoctorResponse,
    WardSnapshot,
    WardStatus,
)
from backend.app.services.monitoring_repository import MonitoringRepository, get_monitoring_repository
from backend.app.services.patient_overview import build_patient_overview
from backend.app.services.patient_repository import PatientRepository, get_patient_repository
from backend.app.services.scenario_registry import get_scenario_registry
from backend.app.services.simulation_session import SimulationSessionStore, get_session_store
from backend.app.services.vessel_repository import VesselRepository, get_vessel_repository
from backend.app.services.ward import WARD_TICK_S, get_ward_monitor

router = APIRouter(tags=["ward"])


def _start_patient_session(
    monitoring_session_id: str,
    monitoring: MonitoringRepository,
    scenarios,
    vessels: VesselRepository,
    sim_store: SimulationSessionStore,
) -> str:
    """Start one patient's monitoring session through the single-patient start path."""
    response = start_monitoring_session(
        session_id=monitoring_session_id,
        monitoring=monitoring,
        scenarios=scenarios,
        vessels=vessels,
        sim_store=sim_store,
    )
    if response.simulation_session_id is None:
        raise HTTPException(status_code=409, detail=f"monitoring session {monitoring_session_id} did not start")
    return response.simulation_session_id


@router.post("/ward/start", response_model=WardStatus, summary="Start monitoring every patient with a deployed stent")
async def start_ward(
    monitoring: MonitoringRepository = Depends(get_monitoring_repository),
    patients: PatientRepository = Depends(get_patient_repository),
    vessels: VesselRepository = Depends(get_vessel_repository),
    scenarios=Depends(get_scenario_registry),
    sim_store: SimulationSessionStore = Depends(get_session_store),
) -> WardStatus:
    ward = get_ward_monitor()
    entries = build_patient_overview(patients, vessels)
    await ward.start(
        entries,
        monitoring,
        lambda session_id: _start_patient_session(session_id, monitoring, scenarios, vessels, sim_store),
        sim_store,
    )
    return ward.status()


@router.post("/ward/stop", response_model=WardStatus, summary="Stop monitoring every ward patient")
async def stop_ward() -> WardStatus:
    ward = get_ward_monitor()
    ward.stop(reason="ward stopped")
    return ward.status()


@router.get("/ward/status", response_model=WardStatus, summary="Ward state")
async def ward_status() -> WardStatus:
    return get_ward_monitor().status()


@router.get("/ward/snapshot", response_model=WardSnapshot, summary="Current ward summary (same shape as the stream)")
async def ward_snapshot() -> WardSnapshot:
    return get_ward_monitor().snapshot()


@router.post(
    "/ward/alarms/{alarm_id}/acknowledge",
    response_model=WardAcknowledgeResponse,
    summary="Acknowledge an active ward alarm (stops its sound; the alarm stays visible while the condition lasts)",
    responses={404: {"description": "No active alarm with this id."}},
)
async def acknowledge_alarm(alarm_id: str) -> WardAcknowledgeResponse:
    try:
        alarm = get_ward_monitor().acknowledge(alarm_id)
    except LookupError:
        raise HTTPException(status_code=404, detail=f"no active alarm with id {alarm_id!r}")
    return WardAcknowledgeResponse(alarm=alarm)


@router.post(
    "/ward/alarms/{alarm_id}/notify-doctor",
    response_model=WardNotifyDoctorResponse,
    summary="Log that a doctor was notified about an active ward alarm (no message is sent)",
    responses={404: {"description": "No active alarm with this id."}},
)
async def notify_doctor(alarm_id: str) -> WardNotifyDoctorResponse:
    try:
        alarm = get_ward_monitor().notify_doctor(alarm_id)
    except LookupError:
        raise HTTPException(status_code=404, detail=f"no active alarm with id {alarm_id!r}")
    return WardNotifyDoctorResponse(alarm=alarm)


@router.websocket("/ward/stream")
async def ward_stream(websocket: WebSocket) -> None:
    """The ward summary, sent each time it changes (about 4 Hz while the ward runs).
    Client messages are ignored; a disconnect ends the viewer."""
    await websocket.accept()
    ward = get_ward_monitor()
    ward.viewer_connected()
    sent_version = -1
    try:
        while True:
            if ward.version != sent_version:
                sent_version = ward.version
                await websocket.send_json(ward.snapshot().model_dump())
            try:
                await asyncio.wait_for(websocket.receive_text(), timeout=WARD_TICK_S)
            except asyncio.TimeoutError:
                continue
    except WebSocketDisconnect:
        pass
    finally:
        ward.viewer_disconnected()
