"""Core Phase 1: MonitoringSession + Measurement + Prediction + Event
request/response contract.

A `MonitoringSession` is a distinct concept from the existing MVP
`backend.app.schemas.simulation.SimulationSession`: the MVP session is
an ephemeral, in-memory, immediately-started physics run
(`POST /simulation/start` runs the simulator synchronously); a
`MonitoringSession` is a persisted, patient/procedure-scoped tracking
record with its own create -> start -> stop lifecycle (Core Phase 1
API design: "create session" is listed separately from "start/stop
session lifecycle"). `simulation_session_id` is the seam between the
two -- a caller MAY supply one directly at `create` time (unvalidated
against the live store, unchanged from Phase 1), and (sprint fix)
`POST /monitoring/sessions/{id}/start` now populates it for real when
one wasn't already given: if the session has a `scenario_id` and no
`simulation_session_id` yet, starting it also starts a real
`SimulationSessionStore` session for that scenario and records its id
here -- the clinical/simulation runtime "translation boundary" this
schema was always meant to be, not duplicated data (this table never
stores pressure/flow/geometry values themselves; it only points at the
simulation session that owns them). See
`backend.app.api.monitoring.start_monitoring_session`.

`Measurement`/`Prediction`/`Event` are append-only, session-scoped
records. Only their read paths are exposed as API endpoints (matching
the Core Phase 1 API design's explicit "retrieve session measurements /
retrieve recent measurements / retrieve session prediction history /
retrieve session events" list, which names no write endpoint for any of
the three) -- no write endpoint exists, or is needed: the real-time
monitoring layer's own production write path is
`backend.app.services.simulation_stream._record_monitoring_snapshot`,
called from the WS stream loop for any session with a linked
`MonitoringSession`, never a REST call a client makes directly.

`PredictionResponse.disclaimer` imports the exact same
`NON_CLINICAL_DISCLAIMER` constant `POST /ml/predict`'s response and
the WebSocket's `ml_prediction` already use (Phase 10 Step 2) -- a
prediction record here can never carry a different disclaimer than the
rest of the system.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.app.schemas.inference import NON_CLINICAL_DISCLAIMER
from backend.app.schemas.simulation import ComparisonStatus


class MonitoringSessionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patient_id: str = Field(..., min_length=1, description="Must reference an existing patient.")
    procedure_id: str | None = Field(default=None, description="Must reference a procedure belonging to the same patient, if given.")
    vessel_id: str | None = Field(
        default=None,
        description=(
            "Core Phase 2I: the patient-specific clinical monitoring path. Must reference a "
            "vessel belonging to patient_id (and to procedure_id, if given). When set, starting "
            "this session derives its simulation configuration from that vessel's recorded "
            "lesion/stent data instead of a scenario preset -- mutually exclusive with "
            "scenario_id (see the model validator below)."
        ),
    )
    scenario_id: str | None = Field(
        default=None,
        description=(
            "Standalone/preset simulation path. Must reference a registered scenario "
            "(GET /scenarios), if given. Mutually exclusive with vessel_id: a clinical "
            "monitoring session must not silently fall back to a preset."
        ),
    )
    simulation_session_id: str | None = Field(
        default=None, description="Optional link to an existing MVP simulation session id. Not validated against the live simulation store in Phase 1."
    )

    @model_validator(mode="after")
    def _vessel_id_and_scenario_id_are_mutually_exclusive(self) -> "MonitoringSessionCreateRequest":
        if self.vessel_id is not None and self.scenario_id is not None:
            raise ValueError(
                "vessel_id and scenario_id are mutually exclusive -- a clinical monitoring "
                "session (vessel_id) must not also carry a preset scenario_id"
            )
        return self


class MonitoringSessionResponse(BaseModel):
    session_id: str
    patient_id: str
    procedure_id: str | None
    vessel_id: str | None
    simulation_session_id: str | None
    scenario_id: str | None
    status: str
    started_at: str | None
    ended_at: str | None
    created_at: str
    updated_at: str
    ws_url: str | None = Field(
        default=None,
        description=(
            "Sprint fix: the live-stream WebSocket path for this session's "
            "simulation_session_id (WS /simulation/{id}/stream), populated "
            "whenever simulation_session_id is set. Additive/backward-"
            "compatible -- null for a session with no linked simulation "
            "(no scenario_id, or not yet started)."
        ),
    )


class MonitoringSessionListResponse(BaseModel):
    sessions: list[MonitoringSessionResponse]


class SimulationClinicalContextResponse(BaseModel):
    """Core Phase 2H, Requirement 7: "the backend must be able to
    answer: which patient/procedure/vessel does this live simulation
    belong to" -- the reverse direction of the link
    `start_monitoring_session` already establishes forward
    (`MonitoringSession -> simulation_session_id`). `GET /vessels`
    has no patient/procedure-scoped listing today, so "vessel" is
    resolved by the caller chaining `GET /procedures/{procedure_id}
    /vessels` (Core Phase 2H) off `procedure_id` here, rather than this
    response duplicating vessel data it does not own.

    `simulation_session_live` is the explicit "stale monitoring
    session" signal named in the Core Phase 2H error-handling
    requirements: `SimulationSessionStore` is in-memory only (a backend
    restart, or the session naturally completing/being stopped, empties
    it) while `monitoring_sessions` is persisted SQLite -- so a
    `MonitoringSession` can reference a `simulation_session_id` that is
    perfectly real clinical history but is no longer an actually
    streamable session. `False` is not an error; it is an honest,
    structurally-expected answer, never silently reported as `True`.
    """

    monitoring_session_id: str
    patient_id: str
    procedure_id: str | None
    scenario_id: str | None
    monitoring_status: str
    simulation_session_id: str
    simulation_session_live: bool


class MeasurementResponse(BaseModel):
    measurement_id: str
    session_id: str
    recorded_at: str
    sim_time_s: float | None
    pressure_mmhg: float | None
    flow_ml_s: float | None
    velocity_m_s: float | None
    geometry: dict | None = Field(default=None, description="Small geometry/state snapshot, if recorded.")


class MeasurementListResponse(BaseModel):
    measurements: list[MeasurementResponse]


class PredictionResponse(BaseModel):
    prediction_id: str
    session_id: str
    recorded_at: str
    flow_state: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    model_version: str | None
    disclaimer: str = Field(default=NON_CLINICAL_DISCLAIMER)


class PredictionListResponse(BaseModel):
    predictions: list[PredictionResponse]


class EventResponse(BaseModel):
    event_id: str
    session_id: str
    recorded_at: str
    event_type: str
    severity: str
    message: str
    resolved: bool


class EventListResponse(BaseModel):
    events: list[EventResponse]


class PatientOverviewEntry(BaseModel):
    """Monitoring redesign: one row of the patient-first dashboard's
    patient list (`GET /monitoring/patient-overview`). Vessel/lesion/
    stent fields describe the patient's most recently created vessel,
    its latest lesion, and its latest deployed stent (or, if none is
    deployed, its latest stent) -- the same selection the simulation
    uses. `monitorable` is false, with a reason, when there is no vessel
    or no deployed stent."""

    patient_id: str
    label: str
    procedure_id: str | None = None
    vessel_id: str | None = None
    vessel_name: str | None = None
    baseline_radius_mm: float | None = None
    baseline_length_mm: float | None = None
    lesion_severity_pct: float | None = None
    stent_model: str | None = None
    stent_effectiveness: float | None = None
    stent_deployment_state: str | None = None
    residual_stenosis_pct: float | None = None
    """Narrowing left after the stent: the stenosis percentage Start
    Monitoring will actually simulate (the clinical scenario's own
    lesion severity and stent effectiveness, run through the
    simulator's `apply_stent`). `null` when the patient cannot be
    monitored."""
    progression_final_effectiveness: float | None = None
    """Simulated progression (time-compressed, synthetic) of the shown
    stent: the effectiveness it declines to during monitoring; with
    `progression_duration_s` and `progression_shape`. All `null` when the
    stent has no progression."""
    progression_duration_s: float | None = None
    progression_shape: str | None = None
    comparison_status: ComparisonStatus | None = None
    """Comparison view: the physics comparison status this patient's
    current vessel/lesion/stent produces against the healthy reference --
    the same status Start Monitoring shows, which is constant over a
    session -- so the list can show it before monitoring starts. Both
    runs go through the same simulator path a monitoring session uses.
    `null` when the patient cannot be monitored."""
    pressure_drop_ratio: float | None = None
    """Peak patient / reference pressure drop behind `comparison_status`."""
    monitorable: bool
    not_monitorable_reason: str | None = None


class PatientOverviewResponse(BaseModel):
    patients: list[PatientOverviewEntry]
