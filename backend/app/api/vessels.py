"""Core Phase 1: Vessel router (Core Phase 1 API design: "retrieve
vessel", "retrieve vessel state"; sprint update adds "create vessel",
"add lesion", "add stent" -- see `backend.app.schemas.vessel`'s module
docstring for why these were previously missing).

Patient/procedure ownership validation on `create_vessel` mirrors
`backend.app.api.procedures.create_procedure` exactly (same
"patient must exist" / "procedure, if given, must belong to that
patient" checks, same 404 convention) -- no new validation pattern is
introduced.

Core Phase 2H: no longer a `prefix="/vessels"` router -- Requirement 2
("a Procedure must identify its Vessel") adds `GET /procedures/{id}
/vessels`, a route this router owns (it returns `VesselResponse`
objects) but which doesn't sit under `/vessels` at all. Every existing
route's path is now written out explicitly instead (`"/vessels"`,
`"/vessels/{vessel_id}"`, ...) -- the exact same hybrid-router shape
`backend.app.api.procedures`/`backend.app.api.monitoring` already use,
for an identical reason (each owns routes nested under a different
resource's path). No existing route's path actually changes for a
caller -- this is a router-internal restructuring, not a contract
change.
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from backend.app.schemas.vessel import (
    LesionCreateRequest,
    LesionResponse,
    StentCreateRequest,
    StentResponse,
    VesselCreateRequest,
    VesselListResponse,
    VesselResponse,
    VesselStateResponse,
)
from backend.app.services.clinical_scenario import ClinicalConfigurationError, validate_lesion_length
from backend.app.services.patient_repository import PatientRepository, get_patient_repository
from backend.app.services.procedure_repository import ProcedureNotFoundError, ProcedureRepository, get_procedure_repository
from backend.app.services.vessel_repository import VesselNotFoundError, VesselRepository, get_vessel_repository

router = APIRouter(tags=["vessels"])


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
        progression_final_effectiveness=row["progression_final_effectiveness"],
        progression_duration_s=row["progression_duration_s"],
        progression_shape=row["progression_shape"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


@router.post(
    "/vessels",
    response_model=VesselResponse,
    summary="Create a vessel for an existing patient",
    responses={404: {"description": "patient_id, or procedure_id if given, does not exist / does not belong to patient_id."}},
)
def create_vessel(
    request: VesselCreateRequest,
    repository: VesselRepository = Depends(get_vessel_repository),
    patients: PatientRepository = Depends(get_patient_repository),
    procedures: ProcedureRepository = Depends(get_procedure_repository),
) -> VesselResponse:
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

    row = repository.create_vessel(
        patient_id=request.patient_id,
        procedure_id=request.procedure_id,
        name=request.name,
        vessel_type=request.vessel_type,
        baseline_radius_mm=request.baseline_radius_mm,
        baseline_length_mm=request.baseline_length_mm,
    )
    return _vessel_response(row)


@router.get(
    "/vessels/{vessel_id}",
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
    "/vessels/{vessel_id}/state",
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


@router.post(
    "/vessels/{vessel_id}/lesions",
    response_model=LesionResponse,
    summary="Add a lesion to an existing vessel",
    responses={
        404: {"description": "No vessel with this id exists."},
        422: {"description": "length_mm exceeds the vessel's baseline_length_mm."},
    },
)
def create_lesion(
    vessel_id: str,
    request: LesionCreateRequest,
    repository: VesselRepository = Depends(get_vessel_repository),
) -> LesionResponse:
    try:
        vessel = repository.get_vessel(vessel_id)
    except VesselNotFoundError:
        raise HTTPException(status_code=404, detail=f"unknown vessel id: {vessel_id!r}")

    try:
        validate_lesion_length(request.length_mm, vessel["baseline_length_mm"])
    except ClinicalConfigurationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    row = repository.add_lesion(vessel_id, request.location_frac, request.severity_pct, request.length_mm)
    return _lesion_response(row)


@router.post(
    "/vessels/{vessel_id}/stents",
    response_model=StentResponse,
    summary="Add a stent to an existing vessel",
    responses={404: {"description": "No vessel with this id exists."}},
)
def create_stent(
    vessel_id: str,
    request: StentCreateRequest,
    repository: VesselRepository = Depends(get_vessel_repository),
) -> StentResponse:
    try:
        repository.get_vessel(vessel_id)
    except VesselNotFoundError:
        raise HTTPException(status_code=404, detail=f"unknown vessel id: {vessel_id!r}")

    row = repository.add_stent(
        vessel_id,
        request.model_name,
        request.location_frac,
        request.deployment_state,
        request.effectiveness,
        progression_final_effectiveness=request.progression_final_effectiveness,
        progression_duration_s=request.progression_duration_s,
        progression_shape=request.progression_shape,
    )
    return _stent_response(row)


@router.get(
    "/procedures/{procedure_id}/vessels",
    response_model=VesselListResponse,
    summary="List all vessels recorded for one procedure",
    responses={404: {"description": "No procedure with this id exists."}},
)
def list_vessels_for_procedure(
    procedure_id: str,
    repository: VesselRepository = Depends(get_vessel_repository),
    procedures: ProcedureRepository = Depends(get_procedure_repository),
) -> VesselListResponse:
    """Core Phase 2H, Requirement 2 ("a Procedure must identify its
    Vessel"). 404 on an unknown `procedure_id` (mirrors
    `list_procedures_for_patient`'s own "validate the parent exists"
    convention) -- distinct from an empty `vessels: []`, which means
    "this real procedure has no vessel recorded yet"."""
    try:
        procedures.get(procedure_id)
    except ProcedureNotFoundError:
        raise HTTPException(status_code=404, detail=f"unknown procedure id: {procedure_id!r}")
    return VesselListResponse(vessels=[_vessel_response(row) for row in repository.list_for_procedure(procedure_id)])
