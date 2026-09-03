"""Core Phase 1: Patient router (Core Phase 1 API design: "create
patient", "list patients", "retrieve patient").

Wires `backend.app.services.patient_repository` into FastAPI routes --
same dependency-injection shape every MVP router already uses
(`Depends(get_x)`). Contains no persistence or validation logic beyond
translating `PatientNotFoundError` to a 404, matching
`backend.app.api.simulation`'s own `SessionNotFoundError` -> 404
convention exactly.
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from backend.app.schemas.patient import PatientCreateRequest, PatientListResponse, PatientResponse
from backend.app.services.patient_repository import PatientNotFoundError, PatientRepository, get_patient_repository

router = APIRouter(prefix="/patients", tags=["patients"])


def _to_response(row: sqlite3.Row) -> PatientResponse:
    return PatientResponse(
        patient_id=row["patient_id"],
        label=row["label"],
        age_years=row["age_years"],
        sex=row["sex"],
        notes=row["notes"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


@router.post("", response_model=PatientResponse, summary="Create a research-record patient")
def create_patient(
    request: PatientCreateRequest,
    repository: PatientRepository = Depends(get_patient_repository),
) -> PatientResponse:
    row = repository.create(request.label, request.age_years, request.sex, request.notes)
    return _to_response(row)


@router.get("", response_model=PatientListResponse, summary="List all patients")
def list_patients(
    repository: PatientRepository = Depends(get_patient_repository),
) -> PatientListResponse:
    return PatientListResponse(patients=[_to_response(row) for row in repository.list_all()])


@router.get(
    "/{patient_id}",
    response_model=PatientResponse,
    summary="Retrieve one patient",
    responses={404: {"description": "No patient with this id exists."}},
)
def get_patient(
    patient_id: str,
    repository: PatientRepository = Depends(get_patient_repository),
) -> PatientResponse:
    try:
        row = repository.get(patient_id)
    except PatientNotFoundError:
        raise HTTPException(status_code=404, detail=f"unknown patient id: {patient_id!r}")
    return _to_response(row)
