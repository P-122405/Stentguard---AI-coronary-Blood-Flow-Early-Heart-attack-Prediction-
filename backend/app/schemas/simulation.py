"""Simulation session request/response contract (Phase 5 Steps 6B-7;
Section 26: ``POST /simulation/start`` "Begin a session, returns
session_id + ws_url", ``POST /simulation/{id}/stop`` "End a session",
``WS /simulation/{id}/stream``).

IMPORTANT ARCHITECTURE-VS-IMPLEMENTATION GAP (see the Step 6B report
for the full evidence trail -- summarized here since it directly
shapes this contract): Section 23/24's session design assumes a
solver that advances *incrementally in real time* (internal steps
sampled/throttled by a background asyncio task at the backend's own
emit rate, independent of solver stepping). The actual, as-built Phase
2 engine (``simulation.stentguard_sim.solver.run_simulation``) is
instead a synchronous, one-shot, purely-algebraic function: given a
scenario it computes the *entire* fixed time grid in one call
(~2 ms for a 10-second/0.01 s-timestep run) and returns the complete
trajectory immediately -- there is no incremental/streamable solver
state to advance. Step 6B's session model reflects that reality
honestly: "starting" a session runs the real simulation synchronously
and caches the complete result. Step 7 (WebSocket streaming, this
module's ``StreamFrame``/``StreamControlMessage``) replays that
already-cached trajectory over the connected socket at Section 23/37's
own ~20-30 Hz backend emit rate, at a 1:1 sim-time:wall-clock pace
(the natural reading of Section 9's "steps forward in real time" and
"near-real-time" framing, and the only ratio that keeps the animation
physiologically meaningful for the scenario's own heart_rate_bpm) --
see ``backend.app.services.simulation_stream``'s module docstring for
the full reasoning.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.app.schemas.inference import NON_CLINICAL_DISCLAIMER


class SessionStatus(str, Enum):
    """Deliberately just these two values -- the REST-visible session
    lifecycle (Step 6B) is unaffected by Step 7's WebSocket layer.
    Pause/resume (Section 24's WS control actions) is a stream-runtime
    concept scoped to one live WS connection, not a REST-visible
    session status: it never appears here, and deliberately does not
    widen Step 6B's already-tested contract. See
    ``backend.app.services.simulation_stream`` for where pause state
    actually lives."""

    RUNNING = "running"
    STOPPED = "stopped"


class SimulationStartRequest(BaseModel):
    """References one of the scenarios already validated by the Step
    6A registry (``GET /scenarios``) -- never a free-form parameter
    set, so a session can only ever run an already-approved,
    already-validated configuration."""

    model_config = ConfigDict(extra="forbid")

    scenario_id: str = Field(
        ..., min_length=1, description="Id of a registered scenario (see GET /scenarios).", examples=["severe"]
    )


class SimulationStartResponse(BaseModel):
    session_id: str = Field(..., description="Unique identifier for this simulation session.")
    scenario_id: str = Field(..., description="The scenario this session is running.")
    status: SessionStatus
    ws_url: str = Field(
        ...,
        description="Path of this session's live-stream WebSocket endpoint (Section 24).",
        examples=["/simulation/3fa85f64-5717-4562-b3fc-2c963f66afa6/stream"],
    )


class SimulationStopResponse(BaseModel):
    session_id: str
    status: SessionStatus


# --------------------------------------------------------------------------
# WebSocket stream payload (Phase 5 Step 7; Section 24).
# --------------------------------------------------------------------------


class PressureReading(BaseModel):
    proximal: float = Field(..., description="Inlet pressure, mmHg (the model's own time-varying output).")
    distal: float = Field(
        ...,
        description=(
            "Outlet pressure, mmHg. The model's fixed reference/outlet boundary "
            "condition (scenario.reference_pressure_mmhg) -- constant across "
            "the run, not a separately-simulated time series."
        ),
    )


class FlowReading(BaseModel):
    proximal: float = Field(..., description="Flow rate, mL/s.")
    distal: float = Field(
        ...,
        description=(
            "Flow rate, mL/s. Identical to `proximal` -- the model is an "
            "incompressible, non-compliant, non-branching single lumped "
            "segment (docs/mathematical_model.md §4), so flow rate is "
            "conserved along its length at every instant; there is no "
            "storage element that would let proximal and distal flow differ."
        ),
    )


class GeometrySummary(BaseModel):
    """Adapted from Section 24's ``geometry: {"nodes": [...]}``: the
    real Phase 2 model has no spatial node mesh at all (0D
    lumped-parameter, explicitly documented as having "no spatial
    discretization within a segment") -- fabricating node coordinates
    would misrepresent the model as spatially resolved when it isn't.
    This reports the real lumped geometric scalars instead."""

    baseline_radius_mm: float = Field(..., description="Nominal (healthy) vessel radius, mm.")
    effective_radius_mm: float = Field(..., description="Effective (narrowed) radius at the stenosis segment, mm.")
    vessel_length_mm: float = Field(..., description="Vessel segment length, mm.")
    stenosis_length_mm: float = Field(..., description="Length of the lumped stenosis segment, mm.")


class MLPredictionFrame(BaseModel):
    """Section 24's own ``ml_prediction`` shape, unchanged from
    ``backend.app.api.ml``'s ``MLPredictResponse`` semantics --
    `confidence` is a model confidence signal, never a diagnostic
    probability (Section 21/44).

    Phase 10 Step 2: ``disclaimer`` closes the Section 6/38 gap
    ("must appear in ... API responses that carry a prediction") --
    imports the exact same ``NON_CLINICAL_DISCLAIMER`` constant
    ``backend.app.api.ml.MLPredictResponse`` uses, so the WebSocket and
    REST prediction surfaces cannot independently drift."""

    flow_state: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    disclaimer: str = Field(default=NON_CLINICAL_DISCLAIMER)


class StreamFrame(BaseModel):
    """One server->client WebSocket push (Section 24). ``ml_prediction``
    is ``null`` until the first complete post-warmup feature window
    exists for this session's trajectory (Phase 3's own windowing
    policy -- ``datasets.stentguard_datasets.windowing``'s
    ``DEFAULT_WARMUP_CYCLES``/``DEFAULT_WINDOW_CYCLES``, reused
    unmodified, never re-tuned for streaming)."""

    t: float
    pressure: PressureReading
    flow: FlowReading
    geometry: GeometrySummary
    ml_prediction: MLPredictionFrame | None = None
    ml_available: bool = True
    """Core ML integration: distinguishes "the inference subsystem
    itself is unavailable" (``False`` -- the frozen model failed to
    load, or a scoring attempt raised) from "no prediction yet"
    (``ml_prediction is None`` while this stays ``True`` -- simply
    still warming up, the pre-existing and unchanged meaning of a null
    ``ml_prediction``). ``ml_prediction`` is always ``None`` whenever
    this is ``False`` -- a failed/unavailable inference subsystem never
    still carries a stale or partial prediction. Additive/backward-
    compatible: defaults ``True``, so an older test fixture or client
    that never sets it reads as "available," unchanged from today's
    actual behavior before this field existed. See
    ``simulation_stream.py``'s own docstring for exactly what can set
    this ``False`` and why a failure here must never crash the
    connection carrying real, unrelated pressure/flow/geometry data."""
    vessel_geometry: VesselGeometryPayload | None = None
    """Core Phase 2F: the canonical backend-derived vessel SHAPE
    (`VesselGeometryPayload`), additive and backward-compatible --
    an older client that doesn't know this field simply never reads
    it. Populated identically on every frame of a given session
    (computed once per WebSocket connection, never recomputed per
    tick -- see `simulation_stream.py`'s own docstring) because the
    real 0D engine's vessel shape does not change over a run; sending
    the same value on every frame (rather than a separate one-time
    message) is the simplest design that needs no new WS lifecycle
    concept on either side. `None` only if this session's shape could
    not be derived (never expected in practice, but never fabricated
    either)."""
    velocity: VelocityReading | None = None
    """Monitoring redesign: the patient run's velocity at this `t`
    (baseline segment and stenosis segment), straight from the cached
    `SimulationResult.velocity`. Additive; populated on every frame."""
    reference: ReferenceFrame | None = None
    """Monitoring redesign: the "Healthy reference (simulated)" values
    at the same `t` -- the same vessel simulated with 0% stenosis and no
    stent (see `backend.app.services.healthy_reference`). Additive;
    `None` only if a session has no reference run."""
    comparison: ComparisonFrame | None = None
    """Monitoring redesign: patient-vs-reference differences and the
    overall status, computed in the backend
    (`backend.app.services.comparison`). Additive; `None` exactly when
    `reference` is `None`."""
    ml_window_index: int | None = None
    published_at: str | None = None
    """The backend's publish time for this frame (ISO 8601, UTC). Live points, history and alarms share this clock;
    set by `SessionRunner._publish`."""
    beat: dict[str, Any] | None = None
    """The most recently completed cardiac cycle (per-beat mean, min and max), or None before the first one completes.
    Set by `SessionRunner._publish`; the same beat repeats on frames until the next cycle completes."""
    """Monitoring redesign: index of the feature window the current
    `ml_prediction` was scored on, counted over the whole continuous
    session (increases by one per cardiac cycle once windows start).
    `None` before the first window completes."""


class VelocityReading(BaseModel):
    """Mean cross-section velocity at one instant, m/s: in the
    unnarrowed (baseline) segment and in the stenosis segment."""

    baseline_m_s: float
    stenosis_m_s: float


class ReferenceFrame(BaseModel):
    """The healthy reference run at the same `t` as the patient frame
    it is attached to. `label` is always "Healthy reference
    (simulated)" -- a simulated comparator, never a real patient."""

    label: str
    pressure: PressureReading
    flow: FlowReading
    velocity: VelocityReading
    geometry: GeometrySummary
    vessel_geometry: VesselGeometryPayload | None = None


ComparisonStatus = Literal["within healthy range", "deviating", "significantly deviating"]


class ProgressionFrame(BaseModel):
    """Simulated progression (time-compressed, synthetic) at one frame:
    the stent effectiveness and residual narrowing of the step being
    streamed (`backend.app.services.progression`). A prescribed schedule,
    not a biological model; its time scale is arbitrary."""

    label: str
    effectiveness: float
    residual_stenosis_pct: float
    fraction_complete: float = Field(..., ge=0.0, le=1.0)
    active: bool
    """True until the final effectiveness is reached; then the final step
    is held for the rest of the session."""
    start_effectiveness: float
    final_effectiveness: float
    duration_s: float
    shape: Literal["linear", "sigmoid"]


TrendDirection = Literal["rising", "stable", "falling"]


class TrendFrame(BaseModel):
    """Trend of the patient/reference pressure-drop ratio over the last
    `window_s` (at most 10) simulated seconds. `seconds_to_next_threshold`
    is a linear extrapolation to `next_threshold` -- a straight-line
    estimate with no validated predictive value -- and is `None` unless
    the ratio is rising and below the top threshold."""

    direction: TrendDirection
    rate_per_s: float
    window_s: float
    next_threshold: float | None = None
    seconds_to_next_threshold: float | None = None


class ComparisonSummary(BaseModel):
    """Patient vs. healthy reference values that are constant over a
    session (comparison view). Every value is read from, or is plain
    arithmetic (difference, ratio, x2 for diameter, unit conversion) on,
    what the simulator already produced for the two cached runs:
    `scenario.stenosis_percentage`, `parameters.effective_radius_m` /
    `effective_area_m2` / `resistance_total_pa_s_m3`, and the maxima of
    `pressure_drop.total` and `velocity.stenosis` over the run. Peaks are
    over the whole cached run, which is periodic, so they are the
    per-beat peaks. Differences are patient minus reference; ratios are
    patient / reference."""

    patient_stenosis_pct: float
    reference_stenosis_pct: float
    stenosis_difference_pct_points: float

    patient_min_lumen_diameter_mm: float
    reference_min_lumen_diameter_mm: float
    min_lumen_diameter_difference_mm: float

    patient_lumen_area_mm2: float
    reference_lumen_area_mm2: float
    lumen_area_difference_mm2: float
    lumen_area_pct_of_reference: float

    patient_peak_pressure_drop_mmhg: float
    reference_peak_pressure_drop_mmhg: float
    peak_pressure_drop_difference_mmhg: float
    peak_pressure_drop_ratio: float

    patient_peak_stenosis_velocity_m_s: float
    reference_peak_stenosis_velocity_m_s: float
    peak_stenosis_velocity_difference_m_s: float
    peak_stenosis_velocity_ratio: float

    patient_resistance_pa_s_m3: float
    reference_resistance_pa_s_m3: float
    resistance_ratio: float

    within_healthy_range_max_ratio: float
    """The status thresholds on the pressure-drop ratio
    (`backend.app.services.comparison`), sent so the deviation chart
    draws the backend's values rather than a copy."""
    deviating_max_ratio: float


class ComparisonFrame(BaseModel):
    """Patient vs. healthy reference at one `t`. Differences are patient
    minus reference; percentages are relative to the reference value.
    `status` comes from `pressure_drop_ratio` against the synthetic,
    non-clinical thresholds in `backend.app.services.comparison`."""

    pressure_difference_mmhg: float
    pressure_difference_pct: float
    flow_difference_ml_s: float
    flow_difference_pct: float
    patient_pressure_drop_mmhg: float
    reference_pressure_drop_mmhg: float
    pressure_drop_ratio: float
    ml_flow_state: str | None = None
    ml_confidence: float | None = None
    status: ComparisonStatus
    pressure_drop_difference_mmhg: float
    """Comparison view: patient minus reference total pressure drop at
    this `t`, mmHg."""
    stenosis_velocity_difference_m_s: float
    """Comparison view: patient minus reference velocity at the narrowest
    section at this `t`, m/s (the reference's narrowest section is its
    unnarrowed lumen)."""
    stenosis_velocity_ratio: float
    """Comparison view: patient / reference velocity at the narrowest
    section at this `t`."""
    ml_agrees_with_status: bool | None = None
    """Comparison view: whether `ml_flow_state` falls in the same band as
    `status` (healthy <-> within healthy range, mild <-> deviating,
    moderate/severe <-> significantly deviating -- the thresholds sit at
    those class boundaries). `None` before the first prediction."""
    summary: ComparisonSummary
    """Comparison view: patient vs. reference values that do not change
    from frame to frame -- for a session with a simulated progression,
    those of the progression step currently streamed."""
    progression: ProgressionFrame | None = None
    """Simulated progression (time-compressed, synthetic) state at this
    frame; `None` when the stent has no progression. Nested here rather
    than at the top level of the frame so the frame's top-level shape is
    unchanged for every existing client."""
    trend: TrendFrame | None = None
    """Trend of `pressure_drop_ratio` over the last 10 simulated seconds,
    computed in the backend on every frame."""


class VesselGeometryPoint(BaseModel):
    """One rendering sample along the vessel's derived shape (Core
    Phase 2F). Mirrors ``simulation.stentguard_sim.vessel_geometry
    .VesselGeometry``'s per-index ``nodes``/``upper_boundary``/
    ``lower_boundary`` correspondence exactly, flattened into one flat
    record per index so the frontend never has to zip three parallel
    arrays back together. Carries ONLY position -- no radius, no
    pressure/flow/velocity -- since a renderer needs only the already-
    offset boundary to draw the vessel's outline; every hemodynamic
    quantity a renderer needs is already carried separately by
    ``StreamFrame.pressure``/``flow`` (unchanged by this phase)."""

    s_frac: float = Field(..., description="Position along the vessel centerline, 0 (proximal) to 1 (distal).")
    upper_x_mm: float
    upper_y_mm: float
    lower_x_mm: float
    lower_y_mm: float


class VesselGeometryPayload(BaseModel):
    """Additive, backward-compatible wire DTO (Core Phase 2F) carrying
    the canonical, backend-derived vessel SHAPE for rendering --
    distinct from (and additional to) ``GeometrySummary``'s existing
    lumped scalars, which are unchanged and still drive the frame's
    accessible text summary. Deliberately minimal: only what a
    renderer needs to draw the real outline and (optionally) highlight
    the real lesion interval -- never a raw dump of
    ``vessel_state.VesselState``/``vessel_geometry.VesselGeometry``'s
    internal Python types (those also carry pressure/flow/velocity and
    a ``radius_mm`` a renderer can derive from the boundary points
    anyway, so exposing them here would just invite a second, redundant
    representation on the wire).

    ``stenosis_s_start_frac``/``stenosis_s_end_frac`` are ``None`` when
    the scenario has no stenosis -- the real
    ``vessel_state.StenosisRegion`` convention, reused unmodified, never
    a fabricated interval. There is no analogous stent-location field:
    ``vessel_state.StentRegion.s_start_frac``/``s_end_frac`` remain
    ``None`` even for a stented scenario (real stent *location*
    modeling is still out of scope, per Core Phase 2C/2E) -- omitted
    here rather than wired through as an always-``None`` field that
    would invite a future reader to assume it is sometimes populated.

    ``stent_present``/``stent_effectiveness`` (sprint fix): the real
    ``vessel_state.StentRegion.present``/``effectiveness`` for this
    session -- previously computed but never actually reachable from a
    real request (see ``SimulationSession.stent_effectiveness``'s own
    docstring for the bug this closes). This is now the ONE stent-
    presence signal a frontend should read; it must not independently
    fetch ``GET /scenarios/{id}`` to learn the same fact a second way."""

    points: list[VesselGeometryPoint]
    stenosis_s_start_frac: float | None = None
    stenosis_s_end_frac: float | None = None
    stent_present: bool = False
    stent_effectiveness: float | None = None


class StreamControlMessage(BaseModel):
    """Client->server WebSocket control message (Section 24): exactly
    the three named actions, nothing else."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["pause", "resume", "stop"]
