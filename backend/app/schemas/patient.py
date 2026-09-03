"""Core Phase 1: Patient request/response contract.

RESEARCH-PROTOTYPE SAFETY NOTE (Section 6/38's non-clinical framing
extends here): every `Patient` this backend can create is a
locally-entered, synthetic research/demo record -- never real Protected
Health Information. `label` is deliberately a free-text research
identifier (e.g. "Patient A", "Demo 003"), not a real legal name field,
and no field here is validated against or intended to represent a real
person. This module does not add authentication, access control, or
any PHI-handling safeguard, because none of those apply to synthetic
research records; a real deployment handling real patient data would
need all three before this schema could be reused as-is.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class PatientCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(
        ..., min_length=1, description="Research-record display identifier (not a real legal name).", examples=["Demo Patient A"]
    )
    age_years: int | None = Field(default=None, ge=0, le=130, description="Synthetic/research age, if applicable.")
    sex: str | None = Field(default=None, description="Free-text, research-record field.")
    notes: str | None = Field(default=None, description="Free-text research notes.")


class PatientResponse(BaseModel):
    patient_id: str
    label: str
    age_years: int | None
    sex: str | None
    notes: str | None
    created_at: str
    updated_at: str


class PatientListResponse(BaseModel):
    patients: list[PatientResponse]
