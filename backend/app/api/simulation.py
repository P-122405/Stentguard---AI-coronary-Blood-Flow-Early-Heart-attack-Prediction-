"""Simulation session router (Phase 5 Steps 6B-7; Section 26:
``POST /simulation/start`` "Begin a session, returns session_id +
ws_url", ``POST /simulation/{id}/stop`` "End a session",
``WS /simulation/{id}/stream``).

Wires ``backend.app.services.simulation_session``/
``backend.app.services.simulation_stream``/
``backend.app.schemas.simulation`` into FastAPI routes -- reuses the
Step 6A scenario registry (``Depends(get_scenario_registry)``) to
resolve ``scenario_id``, exactly the same dependency-injection pattern
every prior router uses. Contains no simulation, session-lifecycle,
streaming/pacing, or scenario-lookup logic of its own -- see
``simulation_stream.py``'s module docstring for the WS pacing design.

Explicitly NOT implemented here: ``GET /metrics/{session_id}``,
frontend, auth, database, deployment, monitoring, Phase 6.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, WebSocket

from backend.app.schemas.scenario import ScenarioConfig
from backend.app.schemas.simulation import (
    SimulationStartRequest,
    SimulationStartResponse,
    SimulationStopResponse,
)
from backend.app.services.scenario_registry import get_scenario_registry
from backend.app.services.simulation_session import (
    SessionNotFoundError,
    SimulationSessionStore,
    get_session_store,
)
from backend.app.services.simulation_stream import stream_session

router = APIRouter(prefix="/simulation", tags=["simulation"])


def _ws_url(session_id: str) -> str:
    """Section 24's own WS route shape (``WS /simulation/{id}/stream``),
    as a relative path -- host/port/scheme are a deployment concern
    this backend doesn't own, so nothing here is fabricated beyond the
    route path the architecture itself already specifies."""
    return f"/simulation/{session_id}/stream"


@router.post(
    "/start",
    response_model=SimulationStartResponse,
    summary="Begin a simulation session",
    description=(
        "Runs the real Phase 2 simulator for the named scenario (Section 12) "
        "and registers a new in-memory session for it. The full trajectory is "
        "computed synchronously (a few milliseconds) and cached -- `ws_url` "
        "is where it can then be streamed from (WS /simulation/{id}/stream). "
        "Never trains a model, never regenerates a dataset, never mutates "
        "scenario configuration."
    ),
    responses={404: {"description": "No scenario with this id is registered."}},
)
def start_simulation(
    request: SimulationStartRequest,
    store: SimulationSessionStore = Depends(get_session_store),
    registry: dict[str, ScenarioConfig] = Depends(get_scenario_registry),
) -> SimulationStartResponse:
    scenario = registry.get(request.scenario_id)
    if scenario is None:
        raise HTTPException(status_code=404, detail=f"unknown scenario id: {request.scenario_id!r}")

    session = store.start(scenario)
    return SimulationStartResponse(
        session_id=session.session_id,
        scenario_id=session.scenario_id,
        status=session.status,
        ws_url=_ws_url(session.session_id),
    )


@router.post(
    "/{session_id}/stop",
    response_model=SimulationStopResponse,
    summary="End a simulation session",
    description=(
        "Stops a running session. Idempotent: stopping an already-stopped "
        "session returns its current status rather than erroring. A "
        "session_id that was never created returns 404."
    ),
    responses={404: {"description": "No session with this id exists."}},
)
def stop_simulation(
    session_id: str,
    store: SimulationSessionStore = Depends(get_session_store),
) -> SimulationStopResponse:
    try:
        session = store.stop(session_id)
    except SessionNotFoundError:
        raise HTTPException(status_code=404, detail=f"unknown session id: {session_id!r}")

    return SimulationStopResponse(session_id=session.session_id, status=session.status)


@router.websocket("/{session_id}/stream")
async def stream_simulation(
    websocket: WebSocket,
    session_id: str,
    store: SimulationSessionStore = Depends(get_session_store),
) -> None:
    """Section 24: replays the session's already-cached trajectory
    (Step 6B) at a paced, backend-owned rate. Closes with 4404 for an
    unknown session_id, 4409 if the session is already stopped. See
    `backend.app.services.simulation_stream.stream_session` for the
    full pacing/control/cleanup implementation -- nothing here beyond
    orchestration.
    """
    await stream_session(websocket, session_id, store)
