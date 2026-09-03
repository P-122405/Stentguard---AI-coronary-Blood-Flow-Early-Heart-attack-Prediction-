"""Core Phase 1: Procedure request/response contract.

`procedure_type`/`target_vessel` are deliberately free-text, not a
coded clinical taxonomy (e.g. SNOMED/ICD) -- Phase 1 is foundation
scope (Core Phase 1 request, "do not over-engineer"); a real coded
taxonomy is a later-phase concern if it's ever needed at all. Every
`Procedure` here is a synthetic research/demo record, same framing as
`backend.app.schemas.patient`.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ProcedureCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patient_id: str = Field(..., min_length=1, description="Must reference an existing patient.")
    procedure_type: str = Field(..., min_length=1, examples=["diagnostic_angiography"])
    performed_at: str = Field(..., min_length=1, description="ISO 8601 date/time.", examples=["2026-09-03T10:00:00Z"])
    target_vessel: str = Field(..., min_length=1, description="Free-text vessel label, e.g. 'LAD'.")
    status: str = Field(default="planned", description="e.g. planned / in_progress / completed / cancelled.")
    notes: str | None = Field(default=None)


class ProcedureResponse(BaseModel):
    procedure_id: str
    patient_id: str
    procedure_type: str
    performed_at: str
    target_vessel: str
    status: str
    notes: str | None
    created_at: str
    updated_at: str


class ProcedureListResponse(BaseModel):
    procedures: list[ProcedureResponse]
