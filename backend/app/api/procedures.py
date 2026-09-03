"""Core Phase 1: Procedure router (Core Phase 1 API design: "create
procedure", "retrieve procedure", "list procedures for patient").

No router-level prefix (unlike every other router) because its three
routes span two resource paths (`/procedures/...` and the
patient-nested `/patients/{patient_id}/procedures`) -- the same
hybrid-path shape the Core Phase 1 API design itself specifies. Each
route's full path is written out explicitly instead.
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from backend.app.schemas.procedure import ProcedureCreateRequest, ProcedureListResponse, ProcedureResponse
from backend.app.services.patient_repository import PatientRepository, get_patient_repository
from backend.app.services.procedure_repository import (
    ProcedureNotFoundError,
    ProcedureRepository,
    get_procedure_repository,
)

router = APIRouter(tags=["procedures"])


def _to_response(row: sqlite3.Row) -> ProcedureResponse:
    return ProcedureResponse(
        procedure_id=row["procedure_id"],
        patient_id=row["patient_id"],
        procedure_type=row["procedure_type"],
        performed_at=row["performed_at"],
        target_vessel=row["target_vessel"],
        status=row["status"],
        notes=row["notes"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


@router.post(
    "/procedures",
    response_model=ProcedureResponse,
    summary="Create a procedure for an existing patient",
    responses={404: {"description": "No patient with the given patient_id exists."}},
)
def create_procedure(
    request: ProcedureCreateRequest,
    procedures: ProcedureRepository = Depends(get_procedure_repository),
    patients: PatientRepository = Depends(get_patient_repository),
) -> ProcedureResponse:
    if not patients.exists(request.patient_id):
        raise HTTPException(status_code=404, detail=f"unknown patient id: {request.patient_id!r}")

    row = procedures.create(
        patient_id=request.patient_id,
        procedure_type=request.procedure_type,
        performed_at=request.performed_at,
        target_vessel=request.target_vessel,
        status=request.status,
        notes=request.notes,
    )
    return _to_response(row)


@router.get(
    "/procedures/{procedure_id}",
    response_model=ProcedureResponse,
    summary="Retrieve one procedure",
    responses={404: {"description": "No procedure with this id exists."}},
)
def get_procedure(
    procedure_id: str,
    procedures: ProcedureRepository = Depends(get_procedure_repository),
) -> ProcedureResponse:
    try:
        row = procedures.get(procedure_id)
    except ProcedureNotFoundError:
        raise HTTPException(status_code=404, detail=f"unknown procedure id: {procedure_id!r}")
    return _to_response(row)


@router.get(
    "/patients/{patient_id}/procedures",
    response_model=ProcedureListResponse,
    summary="List all procedures for one patient",
    responses={404: {"description": "No patient with this id exists."}},
)
def list_procedures_for_patient(
    patient_id: str,
    procedures: ProcedureRepository = Depends(get_procedure_repository),
    patients: PatientRepository = Depends(get_patient_repository),
) -> ProcedureListResponse:
    if not patients.exists(patient_id):
        raise HTTPException(status_code=404, detail=f"unknown patient id: {patient_id!r}")
    return ProcedureListResponse(procedures=[_to_response(row) for row in procedures.list_for_patient(patient_id)])
