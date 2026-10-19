"""Simulation WebSocket streaming (Phase 5 Step 7; Section 24:
``WS /simulation/{id}/stream``).

CORE DESIGN DECISION (see ``backend.app.schemas.simulation``'s module
docstring for the full architecture-vs-implementation gap this
responds to): the real Phase 2 engine computes a scenario's complete
trajectory synchronously at ``POST /simulation/start`` time (Step 6B)
-- there is no incremental solver state to advance. This module
therefore *replays* that already-cached, already-complete trajectory
over the connected socket, paced at a 1:1 sim-time:wall-clock ratio,
throttled to Section 23/37's own explicit ``~20-30 Hz`` backend emit
rate (``BACKEND_EMIT_HZ`` below, fixed at the range's midpoint). This
is the only pacing ratio consistent with Section 9's "steps forward in
real time" framing and the scenario's own physiologically-scaled
``heart_rate_bpm`` -- any other fixed ratio would be an arbitrary
invented number with no textual support.

CONTINUOUS MONITORING (redesign): the stream no longer ends when the
cached trajectory does. After the first pass it keeps replaying a whole
number of post-warm-up cardiac cycles (``compute_loop_segment`` /
``stream_position`` below), with ``t`` increasing monotonically, until
the client sends "stop", the session is stopped via REST, or the client
disconnects -- a disconnect stops the session immediately (and its
linked MonitoringSession), so no session runs on with no viewer. The ML
prediction is re-scored for every newly completed feature window over
the whole session (``ml_window_position``). Only a degenerate trajectory
shorter than one cardiac cycle keeps the old "ends with the trajectory"
behaviour.

Backpressure (Section 24: "the backend drops intermediate states
rather than queuing") falls out of this design for free: each tick
computes "which already-cached trajectory sample corresponds to right
now" by elapsed wall-clock time, not by iterating trajectory points
one at a time -- there is no internal queue to build a backlog in, so
a slow send loop simply skips over interior samples on its next tick
rather than needing an explicit drop mechanism.

Reuses, never duplicates: ``datasets.stentguard_datasets.features
.extract_features_from_result`` (Phase 3's own trajectory -> feature
-window pipeline, unmodified) for the periodic ``ml_prediction``, and
``backend.app.services.inference.get_inference_service`` (Step 1's
singleton, unmodified) to score each completed window. No new physics,
windowing, or ML logic exists in this module.

CORE PHASE 2F: ``StreamFrame.vessel_geometry`` (the canonical
backend-derived vessel shape for rendering) is computed exactly ONCE
per WS connection -- via ``vessel_geometry_payload.build_vessel_geometry
_payload`` -- right where ``windows`` already is, then reused unchanged
on every emitted frame. The real 0D engine's vessel shape does not vary
across a trajectory (see that module's own docstring), so recomputing
it on every ~40ms tick would be pure waste for a value that never
changes; this mirrors ``_compute_windows``'s own existing "once per
session, not per tick" pattern. The geometry-construction logic itself
lives entirely in ``vessel_geometry_payload.py``, not here -- this
module only calls it and threads the one resulting value into
``_build_frame``.

Pause/resume/stop (Section 24's WS control messages) and disconnect
-timeout cleanup are scoped entirely to this module's own per-session
connection state (``_ConnectionState``) -- Step 6B's
``SimulationSession``/``SimulationSessionStore`` is read (``.get()``)
and, for ``stop``, called (``.stop()``) but never otherwise modified,
per "extend the existing session model/store only as necessary."
Timeout-cleanup covers "connected, then disconnected, and didn't
reconnect within the timeout" only -- not "never connected after
``/start``", since covering that would require modifying Step 6B's
already-tested ``/start`` handler, which this step deliberately leaves
untouched.

Known, bounded latency: the loop checks ``session.status`` once at the
top of each tick, before waiting up to ``BACKEND_EMIT_INTERVAL_S`` for
a control message. A stop issued externally (via
``POST /simulation/{id}/stop`` on a *different* connection, or the
disconnect-timeout cleanup) while a tick is already waiting is only
noticed on the *next* tick -- at most one already-in-flight frame may
still be delivered after such an external stop. This is inherent to
any tick-based poll and is bounded by ``BACKEND_EMIT_INTERVAL_S``
(~40 ms); a stop issued via this same connection's own WS "stop"
control message has no such delay, since it's handled inline.

REAL-TIME MONITORING LAYER -- persisted measurements/predictions/events
(Core monitoring integration): a session's ``monitoring_session_id``
(``SimulationSession.monitoring_session_id``, already resolved
in-memory by ``store.get()`` -- no SQLite lookup needed to know
whether this session is clinically linked at all) gates everything
below; a plain, non-clinical session (the overwhelming majority --
every ``POST /simulation/start`` caller) never touches
``monitoring_repository``/SQLite at all, so this feature adds zero
overhead and zero new test-isolation burden to the plain path.

For a linked session: LIVE STREAM STATE (every ``StreamFrame``, ~25 Hz,
Section 23/37) and PERSISTED MONITORING MEASUREMENTS (SQLite
``measurements``/``predictions``/``events`` rows) are deliberately
different rates -- persisting every tick would be ~25 rows/second of
near-duplicate data for no analytical benefit and a real, avoidable
database-write cost. ``MEASUREMENT_RECORD_INTERVAL_S`` throttles
measurement rows to at most one per simulated second (using the
trajectory's own ``t``, not wall-clock -- consistent regardless of
real-time playback speed); prediction rows are written only when the
scored ``ml_prediction`` actually changes (windows already update at
most every few seconds, per Phase 3's own warmup/window-cycle policy,
so this is inherently rare, not a second throttle bolted on). No
geometry is persisted on any measurement row: ``vessel_geometry`` is
already computed once per connection (immediately above) and does not
vary across a trajectory (see that computation's own docstring) --
writing the same ~21-point payload into every measurement row would be
pure duplication for a value already retrievable from
``GET /vessels/{id}/state`` or the live stream itself.

The one event type this module ever records --
``event_type="flow_state_severe"`` -- fires once per transition INTO
the "severe" class (never a repeated row for a sustained severe
reading, never for any other class), because it is the only
transition this system can honestly call clinically meaningful without
inventing a triage/alerting design this phase does not attempt (see
``backend.app.schemas.monitoring``'s own module docstring on
``record_event`` existing, tested, but never called in production
before this).
"""
from __future__ import annotations

import asyncio
import bisect
from collections import deque
import json
import math
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from backend.app.schemas.simulation import (
    ComparisonFrame,
    ComparisonSummary,
    ProgressionFrame,
    TrendFrame,
    FlowReading,
    GeometrySummary,
    MLPredictionFrame,
    PressureReading,
    ReferenceFrame,
    SessionStatus,
    StreamControlMessage,
    StreamFrame,
    VelocityReading,
    VesselGeometryPayload,
)
from backend.app.services.comparison import (
    DEVIATING_MAX_RATIO,
    STATUS_EVENT_SEVERITY,
    STATUS_WITHIN_HEALTHY_RANGE,
    WITHIN_HEALTHY_RANGE_MAX_RATIO,
    build_comparison_summary,
    difference,
    ml_agrees_with_status,
    pressure_drop_ratio,
    ratio,
    status_for_pressure_drop_ratio,
)
from backend.app.services.healthy_reference import REFERENCE_LABEL
from backend.app.services.progression import (
    PROGRESSION_LABEL,
    ProgressionPlan,
    ProgressionStep,
    compute_trend,
    progression_sample,
    push_ratio,
)
from backend.app.schemas.inference import CANONICAL_CLASS_LABELS, InferenceRequest
from backend.app.services.inference import InferenceService, get_inference_service
from backend.app.services.ml_batch import get_ward_ml_batcher
from backend.app.services.monitoring_repository import MonitoringRepository, get_monitoring_repository
from backend.app.services.simulation_session import (
    SessionNotFoundError,
    SimulationSession,
    SimulationSessionStore,
)
from backend.app.services.vessel_geometry_payload import (
    build_reference_vessel_geometry_payload,
    build_vessel_geometry_payload,
)
from datasets.stentguard_datasets.features import extract_features_from_result
from datasets.stentguard_datasets.windowing import (
    DEFAULT_STEP_CYCLES,
    DEFAULT_WARMUP_CYCLES,
    DEFAULT_WINDOW_CYCLES,
    cardiac_cycle_duration_s,
)
from ml.stentguard_ml.features.loader import MODEL_FEATURE_COLUMNS
from simulation.stentguard_sim.results import SimulationResult
from simulation.stentguard_sim.units import m_to_mm

# Section 23/37's own explicit range ("~20-30 Hz", "Backend emit rate |
# ~20-30 Hz, independent of solver step rate"). Fixed at the range's
# midpoint -- a documented default, not an arbitrary invention.
BACKEND_EMIT_HZ = 25.0
BACKEND_EMIT_INTERVAL_S = 1.0 / BACKEND_EMIT_HZ

# Section 24: "a session with no connected client for a configurable
# timeout is stopped automatically". 30s is a considered default;
# genuinely configurable via this module constant.
DISCONNECT_TIMEOUT_S = 30.0

# WS close codes (application-defined range 4000-4999, since standard
# codes have no direct "not found"/"already ended" analog).
WS_CLOSE_SESSION_NOT_FOUND = 4404
WS_CLOSE_SESSION_ALREADY_STOPPED = 4409

# Real-time monitoring layer: at most one persisted measurement row per
# this many simulated seconds (module docstring's own "LIVE STREAM
# STATE vs. PERSISTED MONITORING MEASUREMENTS" section) -- a considered
# default, not a claim that this is the only reasonable choice.
MEASUREMENT_RECORD_INTERVAL_S = 1.0

SEVERE_FLOW_STATE = "severe"

# A "trend_warning" event is written the first time the linear estimate
# of the time to the next status threshold drops below this many
# simulated seconds -- at most once per threshold per session.
TREND_WARNING_S = 30.0
STATUS_THRESHOLDS = (WITHIN_HEALTHY_RANGE_MAX_RATIO, DEVIATING_MAX_RATIO)


_runners: dict[str, "SessionRunner"] = {}

# Patient detail history, kept per session at three resolutions (see SessionRunner):
#   samples: about 4 a second (HISTORY_INTERVAL_S) for the newest HISTORY_FULL_RES_S seconds;
#   coarse:  one point per simulated second for the rest of HISTORY_WINDOW_S;
#   beats:   one aggregate per cardiac cycle (mean, min and max) for the whole HISTORY_WINDOW_S.
# Memory is bounded by these windows, not by the length of the run.
HISTORY_INTERVAL_S = 0.25
HISTORY_FULL_RES_S = 300.0
HISTORY_WINDOW_S = 1800.0

# Values averaged when samples are folded into a coarse point.
_MEAN_KEYS = (
    "patient_pressure_drop_mmhg",
    "reference_pressure_drop_mmhg",
    "pressure_drop_ratio",
    "patient_flow_ml_s",
    "reference_flow_ml_s",
    "patient_velocity_m_s",
    "reference_velocity_m_s",
)
# Quantities summarised per beat: mean, min and max of each.
BEAT_QUANTITIES = (
    "patient_pressure_drop_mmhg",
    "reference_pressure_drop_mmhg",
    "patient_flow_ml_s",
    "reference_flow_ml_s",
    "patient_velocity_m_s",
    "reference_velocity_m_s",
)


def history_point_from_frame(frame: dict[str, Any], wall_time: float) -> dict[str, Any] | None:
    """The values the patient detail view plots, copied from one published frame (no arithmetic
    here). `wall_time` (seconds since the epoch) is the frame's publish time: the same clock the
    live points and the alarms use. `None` when the frame has no comparison (no reference)."""
    comparison = frame.get("comparison")
    if comparison is None:
        return None
    reference = frame.get("reference") or {}
    return {
        "t": frame["t"],
        "at": datetime.fromtimestamp(wall_time, timezone.utc).isoformat(),
        "patient_pressure_drop_mmhg": comparison["patient_pressure_drop_mmhg"],
        "reference_pressure_drop_mmhg": comparison["reference_pressure_drop_mmhg"],
        "pressure_drop_ratio": comparison["pressure_drop_ratio"],
        "status": comparison["status"],
        "ml_flow_state": comparison.get("ml_flow_state"),
        "ml_agrees_with_status": comparison.get("ml_agrees_with_status"),
        "patient_flow_ml_s": frame["flow"]["proximal"],
        "reference_flow_ml_s": (reference.get("flow") or {}).get("proximal"),
        "patient_velocity_m_s": (frame.get("velocity") or {}).get("stenosis_m_s"),
        "reference_velocity_m_s": (reference.get("velocity") or {}).get("stenosis_m_s"),
    }


def _mean(values: list[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return sum(present) / len(present) if present else None


def _mean_point(points: list[dict[str, Any]]) -> dict[str, Any]:
    """Several samples folded into one point: means of the numbers, the last status and time."""
    last = points[-1]
    agreed = [p["ml_agrees_with_status"] for p in points if p["ml_agrees_with_status"] is not None]
    out: dict[str, Any] = {
        # Both times come from the first sample, so a point's simulated time and its publish time describe
        # the same moment. The alarm markers rely on that pairing.
        "t": points[0]["t"],
        "at": points[0]["at"],
        "status": last["status"],
        "ml_flow_state": last["ml_flow_state"],
        "ml_agrees_with_status": agreed[-1] if agreed else None,
    }
    for key in _MEAN_KEYS:
        out[key] = _mean([p[key] for p in points])
    return out


def _beat_summary(index: int, period: float, points: list[dict[str, Any]]) -> dict[str, Any]:
    """One cardiac cycle, summarised from the frames published during it."""
    out: dict[str, Any] = {
        "index": index,
        "t": index * period + period / 2,
        "at": points[-1]["at"],
        "period_s": period,
        "sample_count": len(points),
        "status": points[-1]["status"],
        "pressure_drop_ratio_mean": _mean([p["pressure_drop_ratio"] for p in points]),
    }
    for key in BEAT_QUANTITIES:
        values = [p[key] for p in points if p[key] is not None]
        out[f"{key}_mean"] = sum(values) / len(values) if values else None
        out[f"{key}_min"] = min(values) if values else None
        out[f"{key}_max"] = max(values) if values else None
    return out


def history_for(session_id: str) -> dict[str, list[dict[str, Any]]]:
    """The session's buffered points and beats, oldest first. Both empty when no runner exists for it.
    Never creates a runner."""
    runner = _runners.get(session_id)
    if runner is None:
        return {"points": [], "beats": []}
    return {"points": runner.history_points(), "beats": list(runner.beats)}


def reset_stream_state() -> None:
    """Test-only hook: cancel every session runner and drop their state.
    Never called from production code."""
    for runner in _runners.values():
        runner.cancel()
    _runners.clear()



def _trajectory_index_at(elapsed_s: float, time: list[float]) -> int:
    """Pure function: given elapsed real seconds since playback start
    (1:1 pacing) and the trajectory's own time grid, return the index
    of the last already-computed sample at or before `elapsed_s`.
    Clamped to the first/last index outside the trajectory's span.
    Binary search -- correct regardless of whether the grid happens to
    be uniformly spaced.
    """
    if not time:
        raise ValueError("time grid must not be empty")
    if elapsed_s <= time[0]:
        return 0
    if elapsed_s >= time[-1]:
        return len(time) - 1
    idx = bisect.bisect_right(time, elapsed_s) - 1
    return max(0, idx)


# --------------------------------------------------------------------------
# CONTINUOUS MONITORING (redesign): the cached trajectory is replayed
# without a time limit by looping a whole number of post-warm-up cardiac
# cycles. Every simulated quantity in this 0D model is a function of the
# periodic flow waveform Q(t) only (docs/mathematical_model.md §3), so a
# segment that starts at the end of warm-up and spans exactly N periods
# can be repeated end-to-start with no jump in pressure or flow: the
# sample after the last one in the segment is, by periodicity, the first
# one in the segment. `t` on the wire keeps increasing monotonically
# (`time[idx] + loops * loop_length`); only the sample lookup wraps.
# No simulator call or physics happens here -- this is index arithmetic
# over the already-cached SimulationResult.
# --------------------------------------------------------------------------

# Tolerance for "a whole number of cycles fits" against float rounding
# of the sample grid -- far below one 0.01 s timestep.
_CYCLE_FIT_EPS = 1e-9


@dataclass(frozen=True)
class LoopSegment:
    """The repeatable part of a cached trajectory: `[start_s, start_s +
    length_s)`, where `length_s` is exactly `n_cycles` cardiac periods."""

    start_s: float
    period_s: float
    n_cycles: int

    @property
    def length_s(self) -> float:
        return self.n_cycles * self.period_s

    @property
    def end_s(self) -> float:
        return self.start_s + self.length_s


def compute_loop_segment(
    time: list[float], heart_rate_bpm: float, warmup_cycles: int = DEFAULT_WARMUP_CYCLES
) -> LoopSegment | None:
    """Largest whole number of cardiac cycles that fits in the cached
    trajectory after Phase 3's own warm-up (the same
    `DEFAULT_WARMUP_CYCLES` the ML windows use). Falls back to starting
    at t=0 if not even one cycle fits after warm-up, and returns `None`
    if the trajectory is shorter than one cycle -- such a session keeps
    the original "stream ends when the trajectory ends" behaviour."""
    if len(time) < 2:
        return None
    period_s = cardiac_cycle_duration_s(heart_rate_bpm)
    t0, t_last = time[0], time[-1]
    for start_s in (t0 + warmup_cycles * period_s, t0):
        n_cycles = math.floor((t_last - start_s) / period_s + _CYCLE_FIT_EPS)
        if n_cycles >= 1:
            return LoopSegment(start_s=start_s, period_s=period_s, n_cycles=n_cycles)
    return None


def stream_position(elapsed_s: float, time: list[float], loop: LoopSegment | None) -> tuple[int, float]:
    """Map monotonic stream time to `(trajectory index, wire t)`.

    Inside the first pass (or with no loop segment) this is exactly the
    original `_trajectory_index_at` lookup with `t = time[idx]`. Past the
    end of the loop segment, `elapsed_s` is folded back into
    `[loop.start_s, loop.end_s)` by whole loop lengths, and the reported
    `t` is shifted forward by the same amount, so it never goes back."""
    if loop is None or elapsed_s < loop.end_s:
        idx = _trajectory_index_at(elapsed_s, time)
        return idx, time[idx]
    loops = math.floor((elapsed_s - loop.start_s) / loop.length_s)
    folded = elapsed_s - loops * loop.length_s
    idx = _trajectory_index_at(folded, time)
    return idx, time[idx] + loops * loop.length_s


def ml_window_position(
    elapsed_s: float, windows: list[dict[str, Any]], loop: LoopSegment | None
) -> tuple[int | None, float]:
    """Which feature window the ML prediction should score at
    `elapsed_s`: returns `(window_index, lookup_elapsed_s)`.
    `window_index` counts completed windows over the whole, unbounded
    session (one more per cardiac cycle) and `lookup_elapsed_s` is the
    time to hand `_latest_ml_prediction` so it selects the cached window
    equivalent to it.

    Within the cached trajectory this is the original behaviour exactly
    (`lookup_elapsed_s == elapsed_s`). Past the last cached window, the
    windows Phase 3's policy would produce (a new one every
    `DEFAULT_STEP_CYCLES`, each spanning `DEFAULT_WINDOW_CYCLES`) are
    counted in extended time, and window k is scored with cached window
    `k mod len(windows)`. Every window of this periodic trajectory starts
    at a whole-cycle offset and spans whole cycles, so all of them carry
    the same feature content up to sample-grid alignment: the prediction
    is genuinely re-scored for each new window; it is simply not
    expected to change for a steady-state vessel."""
    completed = sum(1 for w in windows if w["window_end_s"] <= elapsed_s)
    if not windows or loop is None or elapsed_s <= windows[-1]["window_end_s"]:
        return (completed - 1 if completed else None), elapsed_s
    period = loop.period_s
    first_start = windows[0]["window_start_s"]
    k = math.floor(
        (elapsed_s - first_start - DEFAULT_WINDOW_CYCLES * period) / (DEFAULT_STEP_CYCLES * period) + _CYCLE_FIT_EPS
    )
    k = max(k, len(windows) - 1)
    return k, windows[k % len(windows)]["window_end_s"]


def _compute_windows(session: SimulationSession) -> list[dict[str, Any]]:
    """Phase 3's own feature-window pipeline, run once per session
    (idempotent, pure, deterministic) against the already-cached
    complete trajectory. A session too short for even one post-warmup
    window (Phase 3's own `ValueError`) simply never has an
    `ml_prediction` -- not a bug, not fabricated data."""
    try:
        return extract_features_from_result(session.result, run_id=session.session_id)
    except ValueError:
        return []


@dataclass
class _StepView:
    """What `_build_frame` and the geometry builder read from a session,
    for one progression step: that step's run, the session's (constant)
    healthy reference, and the step's stent effectiveness."""

    result: SimulationResult
    reference_result: SimulationResult | None
    stent_effectiveness: float
    session_id: str


def _progression_window_index(elapsed_s: float, period_s: float) -> int | None:
    """Session-wide index of the most recently completed ML feature
    window for a progressive session: the first completes after Phase 3's
    warm-up plus one window (`DEFAULT_WARMUP_CYCLES + DEFAULT_WINDOW_CYCLES`
    beats), then one per `DEFAULT_STEP_CYCLES` beats -- the same cadence as
    a session without a progression."""
    beats = elapsed_s / period_s - DEFAULT_WARMUP_CYCLES - DEFAULT_WINDOW_CYCLES
    if beats < -_CYCLE_FIT_EPS:
        return None
    return math.floor(beats / DEFAULT_STEP_CYCLES + _CYCLE_FIT_EPS)


def _score_progression_step(
    step: ProgressionStep, run_id: str, inference_service: InferenceService | None
) -> tuple[MLPredictionFrame | None, bool]:
    """Score the feature window of one progression step. Each step is a
    steady periodic run, so every one of its windows carries the same
    features; the window scored is its first. (The window actually
    streamed spans two beats, which may belong to two steps up to
    `MAX_STEP_PP` apart; it is scored as the step active at its end.)
    Runs in the ML worker thread."""
    windows = _step_windows(step, run_id)
    if not windows:
        return _safe_latest_ml_prediction([], 0.0, inference_service)
    return _safe_latest_ml_prediction(windows, windows[0]["window_end_s"], inference_service)


def _step_windows(step: ProgressionStep, run_id: str) -> list[dict[str, Any]]:
    """The step's feature windows, extracted once and cached on the step. Runs in a worker thread."""
    if step.windows is None:
        try:
            step.windows = extract_features_from_result(step.result, run_id=run_id)
        except ValueError:
            step.windows = []
    return step.windows


def _progression_frame(plan: ProgressionPlan, k: int) -> ProgressionFrame:
    step = plan.steps[k]
    return ProgressionFrame(
        label=PROGRESSION_LABEL,
        effectiveness=step.effectiveness,
        residual_stenosis_pct=step.residual_stenosis_pct,
        fraction_complete=plan.fraction_complete(k),
        active=plan.is_active(k),
        start_effectiveness=plan.spec.start_effectiveness,
        final_effectiveness=plan.spec.final_effectiveness,
        duration_s=plan.spec.duration_s,
        shape=plan.spec.shape,
    )


def _latest_ml_prediction(
    windows: list[dict[str, Any]], elapsed_s: float, service: InferenceService
) -> MLPredictionFrame | None:
    """The most recently *completed* window at or before `elapsed_s`
    (a window in progress can't be scored yet) -- `None` if no window
    has completed. Reuses `InferenceService.predict()` unmodified;
    feature values come directly from Phase 3's own window dict, in
    `MODEL_FEATURE_COLUMNS` order -- never re-derived.

    Raises on a genuine inference failure (this function's own
    "unexpected flow_state" check, or any exception `service.predict()`
    itself raises) -- deliberately NOT swallowed here, so the failure
    is still visible to anything calling this function directly (e.g.
    tests). `_safe_latest_ml_prediction` below is the streaming loop's
    own, separate crash-safety wrapper around this -- see its
    docstring for why the two are kept distinct."""
    completed = [w for w in windows if w["window_end_s"] <= elapsed_s]
    if not completed:
        return None
    latest = completed[-1]
    feature_values = tuple(float(latest[name]) for name in MODEL_FEATURE_COLUMNS)
    request = InferenceRequest(features=feature_values)
    result = service.predict(request)
    if result.flow_state not in CANONICAL_CLASS_LABELS:
        raise ValueError(f"unexpected flow_state from inference service: {result.flow_state!r}")
    return MLPredictionFrame(flow_state=result.flow_state, confidence=result.confidence)


def _safe_latest_ml_prediction(
    windows: list[dict[str, Any]], elapsed_s: float, service: InferenceService | None
) -> tuple[MLPredictionFrame | None, bool]:
    """Core ML integration: the streaming loop's own crash-safety
    boundary around `_latest_ml_prediction` -- returns
    `(prediction, ml_available)` and NEVER raises, so a real, unrelated
    pressure/flow/geometry stream a client is actively watching can
    never be brought down by an inference failure (a corrupted feature
    value, a transient model error, ...). `service is None` (the model
    failed to load for this connection -- see `stream_session`'s own
    try/except around its one-time `get_inference_service()` call)
    short-circuits to `(None, False)` without even attempting a call.
    `ml_available=False` on any exception; `(None, True)` is the
    ordinary "still warming up" case (unchanged from before this
    function existed), never confused with genuine unavailability."""
    if service is None:
        return None, False
    try:
        return _latest_ml_prediction(windows, elapsed_s, service), True
    except Exception:
        return None, False


async def _ward_ml_score(
    windows: list[dict[str, Any]], elapsed_s: float, service: InferenceService | None
) -> tuple[MLPredictionFrame | None, bool]:
    """Ward patients' ML scoring. Same result as `_safe_latest_ml_prediction`, but the
    prediction is made by the shared ward batcher, together with the other ward patients'
    windows that complete in the same tick. Never raises (a failing window is reported as
    unavailable, like the single-patient path)."""
    if service is None:
        return None, False
    completed = [w for w in windows if w["window_end_s"] <= elapsed_s]
    if not completed:
        return None, True
    try:
        latest = completed[-1]
        request = InferenceRequest(features=tuple(float(latest[name]) for name in MODEL_FEATURE_COLUMNS))
        response = await get_ward_ml_batcher().score(service, request)
    except Exception:
        return None, False
    return MLPredictionFrame(flow_state=response.flow_state, confidence=response.confidence), True


async def _ward_progression_score(
    step: ProgressionStep, run_id: str, service: InferenceService | None
) -> tuple[MLPredictionFrame | None, bool]:
    """`_score_progression_step` for a ward patient: the step's windows come from the
    worker thread (cached per step), then the step's first window goes to the shared batcher."""
    if service is None:
        return None, False
    windows = await asyncio.to_thread(_step_windows, step, run_id)
    return await _ward_ml_score(windows, windows[0]["window_end_s"] if windows else 0.0, service)


def _readings(
    result: SimulationResult, idx: int
) -> tuple[PressureReading, FlowReading, VelocityReading, GeometrySummary]:
    """Straight field copies from one sample of a cached result."""
    scenario = result.scenario
    return (
        PressureReading(proximal=result.pressure[idx], distal=scenario.reference_pressure_mmhg),
        FlowReading(proximal=result.flow[idx], distal=result.flow[idx]),
        VelocityReading(baseline_m_s=result.velocity.baseline[idx], stenosis_m_s=result.velocity.stenosis[idx]),
        GeometrySummary(
            baseline_radius_mm=scenario.baseline_radius_mm,
            effective_radius_mm=m_to_mm(result.parameters.effective_radius_m),
            vessel_length_mm=scenario.vessel_length_mm,
            stenosis_length_mm=scenario.stenosis_length_mm,
        ),
    )


def _reference_index(session: SimulationSession, idx: int) -> int | None:
    """The reference run shares the patient run's time grid (same
    duration and timestep), so the same index is the same `t`. `None`
    if there is no reference or, defensively, the grids differ."""
    reference = session.reference_result
    if reference is None or len(reference.time) != len(session.result.time):
        return None
    return idx


def _build_comparison(
    result: SimulationResult,
    reference: SimulationResult,
    idx: int,
    pressure: PressureReading,
    flow: FlowReading,
    reference_pressure: PressureReading,
    reference_flow: FlowReading,
    velocity: VelocityReading,
    reference_velocity: VelocityReading,
    ml_prediction: MLPredictionFrame | None,
    summary: ComparisonSummary,
) -> ComparisonFrame:
    pressure_diff, pressure_pct = difference(pressure.proximal, reference_pressure.proximal)
    flow_diff, flow_pct = difference(flow.proximal, reference_flow.proximal)
    patient_drop = result.pressure_drop.total[idx]
    reference_drop = reference.pressure_drop.total[idx]
    drop_ratio = pressure_drop_ratio(patient_drop, reference_drop)
    status = status_for_pressure_drop_ratio(drop_ratio)
    ml_flow_state = ml_prediction.flow_state if ml_prediction else None
    return ComparisonFrame(
        pressure_difference_mmhg=pressure_diff,
        pressure_difference_pct=pressure_pct,
        flow_difference_ml_s=flow_diff,
        flow_difference_pct=flow_pct,
        patient_pressure_drop_mmhg=patient_drop,
        reference_pressure_drop_mmhg=reference_drop,
        pressure_drop_ratio=drop_ratio,
        ml_flow_state=ml_flow_state,
        ml_confidence=ml_prediction.confidence if ml_prediction else None,
        status=status,
        pressure_drop_difference_mmhg=patient_drop - reference_drop,
        stenosis_velocity_difference_m_s=velocity.stenosis_m_s - reference_velocity.stenosis_m_s,
        stenosis_velocity_ratio=ratio(velocity.stenosis_m_s, reference_velocity.stenosis_m_s),
        ml_agrees_with_status=ml_agrees_with_status(ml_flow_state, status),
        summary=summary,
    )


def _build_frame(
    session: SimulationSession,
    idx: int,
    t: float,
    ml: tuple[MLPredictionFrame | None, bool],
    vessel_geometry: VesselGeometryPayload,
    reference_geometry: VesselGeometryPayload | None = None,
    ml_window_index: int | None = None,
    comparison_summary: ComparisonSummary | None = None,
) -> StreamFrame:
    result = session.result
    ml_prediction, ml_available = ml
    pressure, flow, velocity, geometry = _readings(result, idx)

    reference_frame: ReferenceFrame | None = None
    comparison: ComparisonFrame | None = None
    ref_idx = _reference_index(session, idx)
    if ref_idx is not None:
        reference = session.reference_result
        ref_pressure, ref_flow, ref_velocity, ref_geometry = _readings(reference, ref_idx)
        reference_frame = ReferenceFrame(
            label=REFERENCE_LABEL,
            pressure=ref_pressure,
            flow=ref_flow,
            velocity=ref_velocity,
            geometry=ref_geometry,
            vessel_geometry=reference_geometry,
        )
        if comparison_summary is None:
            comparison_summary = build_comparison_summary(result, reference)
        comparison = _build_comparison(
            result,
            reference,
            idx,
            pressure,
            flow,
            ref_pressure,
            ref_flow,
            velocity,
            ref_velocity,
            ml_prediction,
            comparison_summary,
        )

    return StreamFrame(
        t=t,
        pressure=pressure,
        flow=flow,
        geometry=geometry,
        ml_prediction=ml_prediction,
        ml_available=ml_available,
        vessel_geometry=vessel_geometry,
        velocity=velocity,
        reference=reference_frame,
        comparison=comparison,
        ml_window_index=ml_window_index if ml_prediction is not None else None,
    )


@dataclass
class _MonitoringRecordState:
    """Per-connection, in-memory-only bookkeeping for the throttled
    measurement/prediction/event writes below -- deliberately NOT part
    of `_ConnectionState` (that struct is keyed by `session_id` and
    survives a disconnect/reconnect within `DISCONNECT_TIMEOUT_S`; this
    one is local to one `stream_session()` call, exactly like
    `paused_duration`/`pause_started_at` already are, since a fresh
    reconnect naturally re-establishing its own throttle window is the
    correct behavior, not a bug -- at most one extra measurement row
    across a reconnect is immaterial)."""

    monitoring_session_id: str | None
    last_measurement_t: float | None = None
    last_prediction: tuple[str, float] | None = None
    last_status: str | None = None
    trend_warned_thresholds: set[float] = field(default_factory=set)


def _record_monitoring_snapshot(
    monitoring: MonitoringRepository,
    record_state: _MonitoringRecordState,
    frame: StreamFrame,
    model_version: str,
) -> None:
    """No-op when this session has no linked `MonitoringSession`
    (`record_state.monitoring_session_id is None` -- the overwhelming
    majority of sessions). Otherwise: at most one measurement row per
    `MEASUREMENT_RECORD_INTERVAL_S` of simulated time, and a prediction
    row only when the scored class/confidence actually changes -- see
    this module's own docstring for why. Never raises out into the
    streaming loop: a persistence failure must not be allowed to break
    the live stream a client is actively watching (mirrors this
    module's existing "malformed control message is ignored, never
    crashes the connection" tolerance for a different failure mode).
    """
    monitoring_session_id = record_state.monitoring_session_id
    if monitoring_session_id is None:
        return

    try:
        if (
            record_state.last_measurement_t is None
            or frame.t - record_state.last_measurement_t >= MEASUREMENT_RECORD_INTERVAL_S
        ):
            monitoring.record_measurement(
                session_id=monitoring_session_id,
                sim_time_s=frame.t,
                pressure_mmhg=frame.pressure.proximal,
                flow_ml_s=frame.flow.proximal,
                velocity_m_s=None,
                geometry=None,
            )
            record_state.last_measurement_t = frame.t

        if frame.ml_prediction is not None:
            prediction_key = (frame.ml_prediction.flow_state, frame.ml_prediction.confidence)
            if prediction_key != record_state.last_prediction:
                monitoring.record_prediction(
                    session_id=monitoring_session_id,
                    flow_state=frame.ml_prediction.flow_state,
                    confidence=frame.ml_prediction.confidence,
                    model_version=model_version,
                    disclaimer=frame.ml_prediction.disclaimer,
                )
                previous_flow_state = record_state.last_prediction[0] if record_state.last_prediction else None
                if frame.ml_prediction.flow_state == SEVERE_FLOW_STATE and previous_flow_state != SEVERE_FLOW_STATE:
                    monitoring.record_event(
                        session_id=monitoring_session_id,
                        event_type="flow_state_severe",
                        severity="warning",
                        message=(
                            f"ML flow-state classification transitioned to 'severe' "
                            f"(confidence {frame.ml_prediction.confidence:.2f}) at t={frame.t:.2f}s -- "
                            "a simulated classification signal, not a diagnosis or a real-patient alert."
                        ),
                    )
                record_state.last_prediction = prediction_key

        if frame.comparison is not None:
            status = frame.comparison.status
            # An event on every change of level. The first status of a
            # session counts as a change from the healthy baseline the
            # reference represents, so a session that starts deviating is
            # recorded and one that starts within range is not. In this 0D
            # model the status is constant within a session (see
            # backend.app.services.comparison), so in practice this records
            # at most one event per session.
            if status != (record_state.last_status or STATUS_WITHIN_HEALTHY_RANGE):
                monitoring.record_event(
                    session_id=monitoring_session_id,
                    event_type="comparison_status_changed",
                    severity=STATUS_EVENT_SEVERITY[status],
                    message=(
                        f"Comparison with the healthy reference (simulated) changed to {status!r} "
                        f"(pressure-drop ratio {frame.comparison.pressure_drop_ratio:.2f}) at t={frame.t:.2f}s -- "
                        "a synthetic, non-clinical threshold, not a diagnosis or a real-patient alert."
                    ),
                )
            record_state.last_status = status

            trend = frame.comparison.trend
            if (
                trend is not None
                and trend.seconds_to_next_threshold is not None
                and trend.next_threshold is not None
                and trend.seconds_to_next_threshold < TREND_WARNING_S
                and trend.next_threshold not in record_state.trend_warned_thresholds
            ):
                monitoring.record_event(
                    session_id=monitoring_session_id,
                    event_type="trend_warning",
                    severity="warning",
                    message=(
                        f"Pressure-drop ratio {frame.comparison.pressure_drop_ratio:.2f} rising at "
                        f"{trend.rate_per_s:.4f}/s; linear estimate {trend.seconds_to_next_threshold:.0f} s "
                        f"to the {trend.next_threshold} threshold at t={frame.t:.2f}s -- a straight-line "
                        "extrapolation of a simulated, synthetic progression, not a prediction or a "
                        "real-patient alert."
                    ),
                )
                record_state.trend_warned_thresholds.add(trend.next_threshold)
    except Exception:
        # Persistence is additive to the live stream, never load-bearing
        # for it -- see this function's own docstring.
        pass


def _stop_after_disconnect(
    session_id: str,
    store: SimulationSessionStore,
    monitoring_session_id: str | None,
    monitoring: MonitoringRepository | None,
) -> None:
    """Stop the simulation session (idempotent `store.stop()`) and, when
    linked, its still-running MonitoringSession. Never raises: the
    socket is already gone, so there is nobody to report a failure to."""
    try:
        store.stop(session_id)
    except SessionNotFoundError:
        pass
    if monitoring_session_id is not None and monitoring is not None:
        try:
            if monitoring.get_session(monitoring_session_id)["status"] == "running":
                monitoring.stop_session(monitoring_session_id)
        except Exception:
            pass


def _cancel_task(task: asyncio.Task | None) -> None:
    """Cancel one of the stream loop's pending tasks (the control-message
    read, or an ML scoring thread's future), if any, and mark any exception
    it already finished with (e.g. a disconnect) as retrieved -- the loop is
    exiting, so nothing is left to act on it."""
    if task is None:
        return
    if task.done():
        if not task.cancelled():
            task.exception()
    else:
        task.cancel()




class SessionRunner:
    """Server-side owner of one session's stream loop.

    The loop runs as its own task, independent of any WebSocket. It computes
    each frame once, writes the monitoring snapshot once, and publishes the
    frame to every subscribed viewer. Pause, resume and stop act on the
    runner, so viewers can come and go without affecting the simulation.
    """

    def __init__(self, session_id: str, store: SimulationSessionStore) -> None:
        self.session_id = session_id
        self.store = store
        self.ward_owned = False
        self._subscribers: set[asyncio.Queue] = set()
        self._not_paused = asyncio.Event()
        self._not_paused.set()
        self._wake = asyncio.Event()
        self._controlled = False
        self._start = 0.0
        self._paused_duration = 0.0
        self._pause_started_at: float | None = None
        self._next_emit = 0.0
        self._task: asyncio.Task | None = None
        # The most recent published frame, for the ward summary (None until the first frame).
        self.latest: dict[str, Any] | None = None
        # The patient detail history (see HISTORY_INTERVAL_S and the beat summaries above).
        self._samples: deque[dict[str, Any]] = deque()
        self._coarse: deque[dict[str, Any]] = deque()
        self._coarse_open: list[dict[str, Any]] = []
        self.beats: deque[dict[str, Any]] = deque()
        self.latest_beat: dict[str, Any] | None = None
        self._beat_open: dict[str, Any] | None = None
        self._beat_period_s: float | None = None
        self._beat_period_known = False
        self._last_sample_t: float | None = None

    @property
    def finished(self) -> bool:
        return self._task is not None and self._task.done()

    @property
    def viewer_count(self) -> int:
        return len(self._subscribers)

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.ensure_future(self._run())

    def cancel(self) -> None:
        if self._task is not None and not self._task.done():
            self._task.cancel()

    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue()
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        self._subscribers.discard(queue)

    def pause(self) -> None:
        if self._not_paused.is_set():
            self._not_paused.clear()
            self._pause_started_at = asyncio.get_running_loop().time()
        self._control()

    def resume(self) -> None:
        if not self._not_paused.is_set():
            now = asyncio.get_running_loop().time()
            assert self._pause_started_at is not None
            self._paused_duration += now - self._pause_started_at
            self._pause_started_at = None
            self._not_paused.set()
            self._next_emit = now
        self._control()

    def stop(self) -> None:
        try:
            self.store.stop(self.session_id)
        except SessionNotFoundError:
            pass
        self._control()

    def _control(self) -> None:
        self._controlled = True
        self._wake.set()

    async def _publish(self, payload: dict[str, Any]) -> None:
        now = time.time()
        # The one clock for this frame: live points, history and alarms all read this publish time.
        payload["published_at"] = datetime.fromtimestamp(now, timezone.utc).isoformat()
        self.latest = payload
        self._record_frame(payload, now)
        payload["beat"] = self.latest_beat
        for queue in tuple(self._subscribers):
            queue.put_nowait(payload)

    def _record_frame(self, frame: dict[str, Any], now: float) -> None:
        point = history_point_from_frame(frame, now)
        if point is None:
            return
        self._accumulate_beat(point)
        t = point["t"]
        if self._last_sample_t is not None and 0 <= t - self._last_sample_t < HISTORY_INTERVAL_S:
            return
        self._last_sample_t = t
        self._add_sample(point)

    def _beat_period(self) -> float | None:
        """Seconds per cardiac cycle, from the session's heart rate. Read once; None if the session is unknown."""
        if not self._beat_period_known:
            self._beat_period_known = True
            if self.store is not None:
                try:
                    heart_rate = self.store.get(self.session_id).result.scenario.heart_rate_bpm
                    self._beat_period_s = 60.0 / float(heart_rate)
                except Exception:
                    self._beat_period_s = None
        return self._beat_period_s

    def _accumulate_beat(self, point: dict[str, Any]) -> None:
        period = self._beat_period()
        if period is None or period <= 0:
            return
        index = math.floor(point["t"] / period + 1e-9)
        if self._beat_open is not None and self._beat_open["index"] != index:
            finished = _beat_summary(self._beat_open["index"], period, self._beat_open["points"])
            self.beats.append(finished)
            self.latest_beat = finished
            self._beat_open = None
            while self.beats and point["t"] - self.beats[0]["t"] > HISTORY_WINDOW_S:
                self.beats.popleft()
        if self._beat_open is None:
            self._beat_open = {"index": index, "points": []}
        self._beat_open["points"].append(point)

    def _add_sample(self, point: dict[str, Any]) -> None:
        self._samples.append(point)
        newest = point["t"]
        while self._samples and newest - self._samples[0]["t"] > HISTORY_FULL_RES_S:
            self._compact(self._samples.popleft())
        while self._coarse and newest - self._coarse[0]["t"] > HISTORY_WINDOW_S:
            self._coarse.popleft()

    def _compact(self, sample: dict[str, Any]) -> None:
        """Folds a sample that has left the full-resolution window into one point per simulated second."""
        if self._coarse_open and math.floor(self._coarse_open[0]["t"]) != math.floor(sample["t"]):
            self._coarse.append(_mean_point(self._coarse_open))
            self._coarse_open = []
        self._coarse_open.append(sample)

    def history_points(self) -> list[dict[str, Any]]:
        """Coarse points, then the open coarse second, then full-resolution samples. Oldest first."""
        out = list(self._coarse)
        if self._coarse_open:
            out.append(_mean_point(self._coarse_open))
        out.extend(self._samples)
        return out

    def _close_subscribers(self) -> None:
        for queue in tuple(self._subscribers):
            queue.put_nowait(None)

    async def _run(self) -> None:
        store = self.store
        session_id = self.session_id
        try:
            session = store.get(session_id)
        except SessionNotFoundError:
            self._close_subscribers()
            return

        windows = _compute_windows(session)
        # Core ML integration: attempted exactly once per connection, never
        # retried per-tick (a missing/corrupt model artifact is a
        # filesystem-read failure, not something a retry loop would fix
        # within one connection's lifetime -- see this module's own
        # docstring). A fresh connection attempts again, so recovery (the
        # artifact reappearing, a transient failure clearing) needs no
        # backend restart. Never raised out of this function: a missing
        # model must degrade this session's ml_prediction/ml_available to
        # (None, False) for its whole lifetime, never take down the
        # pressure/flow/geometry stream around it.
        try:
            inference_service: InferenceService | None = get_inference_service()
        except Exception:
            inference_service = None
        time_grid = session.result.time
        loop_segment = compute_loop_segment(time_grid, session.result.scenario.heart_rate_bpm)
        vessel_geometry = build_vessel_geometry_payload(session)
        reference_geometry = (
            build_reference_vessel_geometry_payload(session.reference_result)
            if session.reference_result is not None
            else None
        )
        # Simulated progression (time-compressed, synthetic): per-step views,
        # whose geometry payload and summary are filled on first use (the
        # steps themselves were precomputed at session start).
        plan = session.progression
        step_views = (
            [
                _StepView(step.result, session.reference_result, step.effectiveness, session.session_id)
                for step in plan.steps
            ]
            if plan is not None
            else []
        )
        # Trend: (t, pressure-drop ratio) over the last TREND_WINDOW_S, and the
        # last reported direction (compute_trend's hysteresis needs it).
        ratio_history: deque[tuple[float, float]] = deque()
        trend_direction = "stable"
        # Comparison view: constant over the session, so built once here
        # (like the geometry payloads) rather than on every tick.
        comparison_summary = (
            build_comparison_summary(session.result, session.reference_result)
            if session.reference_result is not None
            else None
        )
        # ML is re-scored once per newly completed feature window (keyed by
        # its session-wide window index), not on every ~40 ms tick. Scoring
        # takes ~130-220 ms, so it runs in a worker thread: done on the event
        # loop it blocked frame delivery for a quarter of every 0.8 s beat
        # (~20 Hz instead of 25). Frames keep carrying the previous prediction
        # -- and that prediction's own window index -- until the new one is
        # ready, so `ml_window_index` is always the window actually scored.
        ml_cache_key: object = object()
        ml_cached: tuple[MLPredictionFrame | None, bool] = (None, True)
        ml_task: asyncio.Task | None = None
        ml_task_key: object = object()
        # A ward patient's windows are scored by the shared ward batcher; a single-patient session scores its own.
        ward_batched = self.ward_owned

        # Real-time monitoring layer: `session.monitoring_session_id` is
        # already resolved in-memory (Core monitoring integration) -- a
        # plain, non-clinical session never touches monitoring_repository/
        # SQLite at all. See this module's own docstring.
        record_state = _MonitoringRecordState(monitoring_session_id=session.monitoring_session_id)
        monitoring_repo: MonitoringRepository | None = None
        if record_state.monitoring_session_id is not None:
            monitoring_repo = get_monitoring_repository()

        loop = asyncio.get_event_loop()
        self._start = loop.time()
        self._paused_duration = 0.0
        self._pause_started_at = None

        # PACING: frames are emitted on a fixed schedule (`next_emit`, one
        # BACKEND_EMIT_INTERVAL_S apart), not "wait one interval, then do a
        # frame's work". Waiting a full interval *after* each frame's work
        # (build, serialise, send, persist) plus OS timer rounding made the
        # real emit rate ~19 Hz instead of 25 Hz -- simulated time still
        # tracked wall-clock 1:1 (it is read from the clock), but every frame
        # skipped 3-13 samples. One long-lived receive task carries control
        # messages, so waiting for the next deadline never cancels a read.
        self._next_emit = self._start + BACKEND_EMIT_INTERVAL_S  # first frame one interval in, as before
        last_t_wire: float | None = None

        try:
            while True:
                try:
                    current = store.get(session_id)
                except SessionNotFoundError:
                    break
                if current.status == SessionStatus.STOPPED:
                    break

                wait_s = max(0.0, self._next_emit - loop.time()) if self._not_paused.is_set() else BACKEND_EMIT_INTERVAL_S
                self._wake.clear()
                try:
                    await asyncio.wait_for(self._wake.wait(), timeout=wait_s)
                except asyncio.TimeoutError:
                    pass
                if self._controlled:
                    # A pause, resume or stop arrived: re-check before emitting.
                    self._controlled = False
                    continue

                if not self._not_paused.is_set():
                    continue

                # Next deadline; after a stall longer than one interval, restart
                # the schedule from now rather than bursting to catch up.
                self._next_emit += BACKEND_EMIT_INTERVAL_S
                if self._next_emit < loop.time() - BACKEND_EMIT_INTERVAL_S:
                    self._next_emit = loop.time() + BACKEND_EMIT_INTERVAL_S

                elapsed = loop.time() - self._start - self._paused_duration
                frame_session: object = session
                frame_geometry = vessel_geometry
                frame_summary = comparison_summary
                progression_frame: ProgressionFrame | None = None
                if plan is None:
                    idx, t_wire = stream_position(elapsed, time_grid, loop_segment)
                else:
                    step_index, idx, t_wire = progression_sample(plan, elapsed)
                    step = plan.steps[step_index]
                    frame_session = step_views[step_index]
                    if step.vessel_geometry is None:
                        step.vessel_geometry = build_vessel_geometry_payload(frame_session)
                        if session.reference_result is not None:
                            step.summary = build_comparison_summary(step.result, session.reference_result)
                    frame_geometry = step.vessel_geometry
                    frame_summary = step.summary
                    progression_frame = _progression_frame(plan, step_index)
                if t_wire == last_t_wire:
                    # Two deadlines landed on the same 10 ms sample (OS timer
                    # jitter): no new sample, so no frame.
                    continue
                last_t_wire = t_wire
                if plan is None:
                    window_index, ml_lookup_elapsed = ml_window_position(elapsed, windows, loop_segment)
                else:
                    window_index, ml_lookup_elapsed = _progression_window_index(elapsed, plan.period_s), elapsed
                if ml_task is not None and ml_task.done():
                    # `_safe_latest_ml_prediction` never raises; a cancelled or
                    # failed thread is still reported as ML unavailable.
                    failed = ml_task.cancelled() or ml_task.exception() is not None
                    ml_cached = (None, False) if failed else ml_task.result()
                    ml_cache_key, ml_task = ml_task_key, None
                if ml_task is None and window_index != ml_cache_key:
                    if window_index is None:
                        # No complete window yet: nothing to score, and the check
                        # is cheap, so it stays inline -- which also reports an
                        # unavailable/failing inference service from frame one.
                        ml_cached = _safe_latest_ml_prediction(windows, ml_lookup_elapsed, inference_service)
                        ml_cache_key = None
                    elif plan is None:
                        scoring = (
                            _ward_ml_score(windows, ml_lookup_elapsed, inference_service)
                            if ward_batched
                            else asyncio.to_thread(_safe_latest_ml_prediction, windows, ml_lookup_elapsed, inference_service)
                        )
                        ml_task = asyncio.ensure_future(scoring)
                        ml_task_key = window_index
                    else:
                        window_end_s = (
                            DEFAULT_WARMUP_CYCLES + DEFAULT_WINDOW_CYCLES + window_index * DEFAULT_STEP_CYCLES
                        ) * plan.period_s
                        scored_step = plan.steps[plan.step_index_at(window_end_s)]
                        scoring = (
                            _ward_progression_score(scored_step, session.session_id, inference_service)
                            if ward_batched
                            else asyncio.to_thread(
                                _score_progression_step, scored_step, session.session_id, inference_service
                            )
                        )
                        ml_task = asyncio.ensure_future(scoring)
                        ml_task_key = window_index
                frame = _build_frame(
                    frame_session,
                    idx,
                    t_wire,
                    ml_cached,
                    frame_geometry,
                    reference_geometry,
                    ml_cache_key if isinstance(ml_cache_key, int) else None,
                    frame_summary,
                )
                if frame.comparison is not None:
                    push_ratio(ratio_history, t_wire, frame.comparison.pressure_drop_ratio)
                    trend = compute_trend(ratio_history, STATUS_THRESHOLDS, trend_direction)
                    trend_direction = trend.direction
                    frame.comparison.trend = TrendFrame(
                        direction=trend.direction,
                        rate_per_s=trend.rate_per_s,
                        window_s=trend.window_s,
                        next_threshold=trend.next_threshold,
                        seconds_to_next_threshold=trend.seconds_to_next_threshold,
                    )
                    frame.comparison.progression = progression_frame
                await self._publish(frame.model_dump())

                if monitoring_repo is not None:
                    # frame.ml_prediction is always None when inference_service is
                    # None (_safe_latest_ml_prediction's own short-circuit), so
                    # _record_monitoring_snapshot never actually reads model_version
                    # in that case -- this placeholder is never persisted.
                    model_version = inference_service.model_version if inference_service is not None else "unavailable"
                    _record_monitoring_snapshot(monitoring_repo, record_state, frame, model_version)

                if plan is None and loop_segment is None and idx >= len(time_grid) - 1:
                    # Degenerate trajectory shorter than one cardiac cycle:
                    # nothing periodic to repeat, so the original behaviour
                    # applies -- the stream (and the session) ends once it
                    # has been played out. Every normal session has a loop
                    # segment and streams until stopped or disconnected.
                    try:
                        store.stop(session_id)
                    except SessionNotFoundError:
                        pass
                    break
        finally:
            _cancel_task(ml_task)
            self._close_subscribers()



def runner_for(session_id: str, store: SimulationSessionStore) -> SessionRunner:
    """The session's runner, created if needed. Does not start it."""
    runner = _runners.get(session_id)
    if runner is None or runner.finished:
        runner = SessionRunner(session_id, store)
        _runners[session_id] = runner
    return runner


def _handle_control(runner: SessionRunner, finished: asyncio.Future) -> None:
    """Apply one control message from a viewer. Malformed messages are ignored."""
    try:
        message = finished.result()
    except json.JSONDecodeError:
        return
    try:
        control = StreamControlMessage.model_validate(message)
    except ValidationError:
        return
    if control.action == "pause":
        runner.pause()
    elif control.action == "resume":
        runner.resume()
    elif control.action == "stop":
        runner.stop()


async def _forward_frames(websocket: WebSocket, queue: asyncio.Queue) -> bool:
    """Send one viewer its frames until the runner closes the queue (True) or the socket fails (False)."""
    try:
        while True:
            payload = await queue.get()
            if payload is None:
                return True
            await websocket.send_json(payload)
    except Exception:
        return False


async def stream_session(websocket: WebSocket, session_id: str, store: SimulationSessionStore) -> None:
    """Attach a viewer to a session's stream. The first viewer starts the
    session's runner; later viewers subscribe to the same frames without a
    second loop. Control messages act on the runner. When the last viewer
    leaves (and the session is not owned by the ward), the session stops.
    """

    try:
        session = store.get(session_id)
    except SessionNotFoundError:
        # Red-team QA fix: a WebSocket close code only exists on a WS Close
        # frame, which the protocol can only send AFTER a successful
        # opening handshake (RFC 6455) -- closing with a code before
        # accept() sends no such frame at all; the ASGI server instead
        # rejects the handshake at the HTTP level (a real client sees a
        # bare HTTP 403, never code 4404). Starlette's in-process
        # `TestClient.websocket_connect` doesn't reproduce that real-socket
        # distinction, which is why `test_connect_to_unknown_session_closes_
        # with_4404` was green despite this. accept() first, exactly like
        # the already-stopped case below, so a real client actually
        # receives 4404 instead of an unlabeled abnormal closure.
        await websocket.accept()
        await websocket.close(code=WS_CLOSE_SESSION_NOT_FOUND, reason=f"unknown session id: {session_id!r}")
        return

    if session.status == SessionStatus.STOPPED:
        await websocket.accept()
        await websocket.close(code=WS_CLOSE_SESSION_ALREADY_STOPPED, reason="session already stopped")
        return

    await websocket.accept()
    runner = runner_for(session_id, store)
    runner.start()
    queue = runner.subscribe()
    monitoring_session_id = session.monitoring_session_id
    monitoring_repo = get_monitoring_repository() if monitoring_session_id is not None else None
    sender = asyncio.ensure_future(_forward_frames(websocket, queue))
    receiver = asyncio.ensure_future(websocket.receive_json())
    sender_ended_cleanly = False
    try:
        while True:
            done, _ = await asyncio.wait({sender, receiver}, return_when=asyncio.FIRST_COMPLETED)
            if sender in done:
                sender_ended_cleanly = sender.result()
                break
            finished, receiver = receiver, asyncio.ensure_future(websocket.receive_json())
            _handle_control(runner, finished)
    except WebSocketDisconnect:
        runner.unsubscribe(queue)
        if runner.viewer_count == 0 and not runner.ward_owned:
            _stop_after_disconnect(session_id, store, monitoring_session_id, monitoring_repo)
        return
    finally:
        _cancel_task(receiver)
        _cancel_task(sender)
        runner.unsubscribe(queue)
    if sender_ended_cleanly:
        # The runner finished: trajectory played out, or stopped via REST or a control message.
        await websocket.close()
    elif runner.viewer_count == 0 and not runner.ward_owned:
        # The socket failed while sending: treat it as the viewer leaving.
        _stop_after_disconnect(session_id, store, monitoring_session_id, monitoring_repo)
