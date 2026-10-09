"""Core Phase 1: Vessel/Lesion/Stent request/response contract.

Sprint update (clinical/simulation integration): create endpoints are
now wired for all three (`POST /vessels`, `POST /vessels/{id}/lesions`,
`POST /vessels/{id}/stents`) -- `backend.app.services.vessel_repository`'s
`create_vessel`/`add_lesion`/`add_stent` methods were already
implemented and tested; only the request schemas and router wiring
were missing. Read paths (`GET /vessels/{id}`, `GET /vessels/{id}/state`)
are unchanged.

Field shapes intentionally mirror the existing MVP
`backend.app.schemas.scenario.ScenarioConfig` vocabulary
(`baseline_radius_mm`, `severity_pct`, `effectiveness`, ...) rather
than inventing parallel names for the same concepts -- this is the
architectural seam a later Core phase can use to derive a
patient/vessel-specific scenario for the existing simulation engine,
without this schema needing to change.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class VesselCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patient_id: str = Field(..., min_length=1, description="Must reference an existing patient.")
    procedure_id: str | None = Field(
        default=None, description="Must reference a procedure belonging to the same patient, if given."
    )
    name: str = Field(..., min_length=1, examples=["LAD segment 1"])
    vessel_type: str | None = Field(default=None, examples=["coronary"])
    baseline_radius_mm: float = Field(..., gt=0.0)
    baseline_length_mm: float = Field(..., gt=0.0)


class LesionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_frac: float | None = Field(default=None, ge=0.0, le=1.0, description="Position along the vessel, 0..1.")
    severity_pct: float = Field(..., ge=0.0, lt=100.0, description="Percent luminal narrowing (100% is unrepresentable).")
    length_mm: float = Field(..., gt=0.0)


PROGRESSION_LABEL = "Simulated progression (time-compressed, synthetic)"
PROGRESSION_MIN_DURATION_S = 30.0
PROGRESSION_MAX_DURATION_S = 3600.0
ProgressionShape = Literal["linear", "sigmoid"]


class StentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_name: str | None = Field(default=None, description="Free-text device label -- not a coded device registry.")
    location_frac: float | None = Field(default=None, ge=0.0, le=1.0)
    deployment_state: str = Field(default="deployed", description="e.g. planned / deployed / retrieved.")
    effectiveness: float | None = Field(
        default=None, ge=0.0, le=1.0, description="Reduced-order effectiveness fed to the simulation stent-effect model."
    )
    progression_final_effectiveness: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description=(
            f"{PROGRESSION_LABEL}: the effectiveness the stent declines to during monitoring "
            "(in-stent restenosis as a prescribed schedule, not a biological model). Must be lower "
            "than `effectiveness`."
        ),
    )
    progression_duration_s: float | None = Field(
        default=None,
        ge=PROGRESSION_MIN_DURATION_S,
        le=PROGRESSION_MAX_DURATION_S,
        description=f"{PROGRESSION_LABEL}: seconds of monitoring over which the decline happens.",
    )
    progression_shape: ProgressionShape | None = Field(
        default=None, description=f"{PROGRESSION_LABEL}: 'linear' or 'sigmoid' (default 'linear')."
    )

    @model_validator(mode="after")
    def _progression_is_complete_and_declining(self) -> "StentCreateRequest":
        final, duration, shape = (
            self.progression_final_effectiveness,
            self.progression_duration_s,
            self.progression_shape,
        )
        if final is None and duration is None and shape is None:
            return self
        if final is None or duration is None:
            raise ValueError(
                "a simulated progression needs both progression_final_effectiveness and progression_duration_s"
            )
        if self.effectiveness is None:
            raise ValueError("a simulated progression needs a starting effectiveness to decline from")
        if not final < self.effectiveness:
            raise ValueError("progression_final_effectiveness must be lower than the starting effectiveness")
        if shape is None:
            self.progression_shape = "linear"
        return self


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
    progression_final_effectiveness: float | None = None
    progression_duration_s: float | None = None
    progression_shape: ProgressionShape | None = None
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


class VesselListResponse(BaseModel):
    """Core Phase 2H: `GET /procedures/{procedure_id}/vessels` -- the
    read side of "a Procedure must identify its Vessel". `vessels
    .procedure_id` (Core Phase 1 schema) already carries this
    relationship; this is simply the first endpoint that queries it in
    the procedure -> vessel direction. `vessels` is `[]`, never an
    error, for a procedure with none recorded yet -- matches
    `VesselStateResponse.lesions`/`.stents`'s own "empty, not missing"
    convention."""

    vessels: list[VesselResponse]
