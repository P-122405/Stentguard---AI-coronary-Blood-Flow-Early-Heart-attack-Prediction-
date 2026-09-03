"""Core Phase 1: Vessel/Lesion/Stent response contract.

Read-only in Phase 1 (Core Phase 1 API scope explicitly lists only
"retrieve vessel" / "retrieve vessel state" -- no create/update
endpoint is wired yet; see `backend.app.services.vessel_repository`'s
own docstring for why the repository's `create_vessel`/`add_lesion`/
`add_stent` methods exist and are tested despite that).

Field shapes intentionally mirror the existing MVP
`backend.app.schemas.scenario.ScenarioConfig` vocabulary
(`baseline_radius_mm`, `severity_pct`, `effectiveness`, ...) rather
than inventing parallel names for the same concepts -- this is the
architectural seam a later Core phase can use to derive a
patient/vessel-specific scenario for the existing simulation engine,
without this schema needing to change.
"""
from __future__ import annotations

from pydantic import BaseModel


class LesionResponse(BaseModel):
    lesion_id: str
    vessel_id: str
    location_frac: float | None
    severity_pct: float
    length_mm: float
    created_at: str
    updated_at: str


class StentResponse(BaseModel):
    stent_id: str
    vessel_id: str
    model_name: str | None
    location_frac: float | None
    deployment_state: str
    effectiveness: float | None
    created_at: str
    updated_at: str


class VesselResponse(BaseModel):
    vessel_id: str
    patient_id: str
    procedure_id: str | None
    name: str
    vessel_type: str | None
    baseline_radius_mm: float
    baseline_length_mm: float
    created_at: str
    updated_at: str


class VesselStateResponse(BaseModel):
    """`GET /vessels/{id}/state`: the vessel plus its current lesion(s)
    and stent(s) in one response -- the natural unit a monitoring UI
    needs to render vessel/stent state (Core Phase 1 frontend section),
    without three separate round trips."""

    vessel: VesselResponse
    lesions: list[LesionResponse]
    stents: list[StentResponse]
