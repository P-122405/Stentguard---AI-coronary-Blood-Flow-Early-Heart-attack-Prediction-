"""Session metrics router (Phase 5 Step 8; Section 26:
``GET /metrics/{session_id}`` "Derived metrics summary for a
session").

Top-level ``/metrics`` router, matching Section 26's own path exactly
(not nested under ``/simulation`` -- Section 8's architecture diagram
lists ``/scenarios /simulation /metrics /ml /datasets /health`` as
five separate routers). Reuses Step 6B's existing
``SimulationSessionStore`` (``Depends(get_session_store)``) -- no
second session store, no simulation rerun, no dataset access, no
model loading. See ``backend.app.schemas.metrics`` for the full
metrics-source/scope evidence.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from backend.app.schemas.metrics import SessionMetrics
from backend.app.services.healthy_reference import REFERENCE_TAG
from backend.app.services.simulation_session import (
    SessionNotFoundError,
    SimulationSessionStore,
    get_session_store,
)

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get(
    "/{session_id}",
    response_model=SessionMetrics,
    summary="Derived metrics summary for a session",
    description=(
        "Read-only summary of the already-computed trajectory cached for this "
        "session (Step 6B) -- pressure, flow rate, velocity, and pressure-drop "
        "statistics (Section 42's MVP scope). Never reruns the simulation, "
        "never trains or loads an ML model, never accesses a dataset. "
        "Identical for a running or a stopped session -- the underlying "
        "trajectory never changes after the session was started. `reference` "
        "carries the same summary for the session's healthy reference (same "
        "vessel, 0% stenosis, no stent)."
    ),
    responses={404: {"description": "No session with this id exists."}},
)
def get_session_metrics(
    session_id: str,
    store: SimulationSessionStore = Depends(get_session_store),
) -> SessionMetrics:
    try:
        session = store.get(session_id)
    except SessionNotFoundError:
        raise HTTPException(status_code=404, detail=f"unknown session id: {session_id!r}")

    return SessionMetrics.from_result(
        session_id=session.session_id,
        scenario_id=session.scenario_id,
        status=session.status,
        result=session.result,
        reference_result=session.reference_result,
        reference_scenario_id=f"{session.scenario_id}--{REFERENCE_TAG}",
    )
