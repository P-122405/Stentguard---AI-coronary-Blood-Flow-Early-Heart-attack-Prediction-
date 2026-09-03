"""Core Phase 1: Vessel router (Core Phase 1 API design: "retrieve
vessel", "retrieve vessel state"). No create/update route -- see
`backend.app.schemas.vessel`'s module docstring.
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from backend.app.schemas.vessel import LesionResponse, StentResponse, VesselResponse, VesselStateResponse
from backend.app.services.vessel_repository import VesselNotFoundError, VesselRepository, get_vessel_repository

router = APIRouter(prefix="/vessels", tags=["vessels"])


def _vessel_response(row: sqlite3.Row) -> VesselResponse:
    return VesselResponse(
        vessel_id=row["vessel_id"],
        patient_id=row["patient_id"],
        procedure_id=row["procedure_id"],
        name=row["name"],
        vessel_type=row["vessel_type"],
        baseline_radius_mm=row["baseline_radius_mm"],
        baseline_length_mm=row["baseline_length_mm"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _lesion_response(row: sqlite3.Row) -> LesionResponse:
    return LesionResponse(
        lesion_id=row["lesion_id"],
        vessel_id=row["vessel_id"],
        location_frac=row["location_frac"],
        severity_pct=row["severity_pct"],
        length_mm=row["length_mm"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _stent_response(row: sqlite3.Row) -> StentResponse:
    return StentResponse(
        stent_id=row["stent_id"],
        vessel_id=row["vessel_id"],
        model_name=row["model_name"],
        location_frac=row["location_frac"],
        deployment_state=row["deployment_state"],
        effectiveness=row["effectiveness"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


@router.get(
    "/{vessel_id}",
    response_model=VesselResponse,
    summary="Retrieve one vessel",
    responses={404: {"description": "No vessel with this id exists."}},
)
def get_vessel(
    vessel_id: str,
    repository: VesselRepository = Depends(get_vessel_repository),
) -> VesselResponse:
    try:
        row = repository.get_vessel(vessel_id)
    except VesselNotFoundError:
        raise HTTPException(status_code=404, detail=f"unknown vessel id: {vessel_id!r}")
    return _vessel_response(row)


@router.get(
    "/{vessel_id}/state",
    response_model=VesselStateResponse,
    summary="Retrieve a vessel's current geometry plus its lesion(s) and stent(s)",
    responses={404: {"description": "No vessel with this id exists."}},
)
def get_vessel_state(
    vessel_id: str,
    repository: VesselRepository = Depends(get_vessel_repository),
) -> VesselStateResponse:
    try:
        vessel_row = repository.get_vessel(vessel_id)
    except VesselNotFoundError:
        raise HTTPException(status_code=404, detail=f"unknown vessel id: {vessel_id!r}")

    return VesselStateResponse(
        vessel=_vessel_response(vessel_row),
        lesions=[_lesion_response(row) for row in repository.list_lesions(vessel_id)],
        stents=[_stent_response(row) for row in repository.list_stents(vessel_id)],
    )
