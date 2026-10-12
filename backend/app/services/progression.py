"""Simulated progression (time-compressed, synthetic): a stent's
effectiveness declining over a monitoring session, as a prescribed
schedule -- a demonstration of in-stent restenosis, NOT a biological
model of it, on an arbitrary, compressed time scale.

DESIGN
------
The 0D simulator has no state that evolves; each run is a steady
periodic trajectory for one fixed configuration. A progression is
therefore precomputed as a sequence of STEPS, each a full ordinary run
of the same `ScenarioConfig` with a slightly lower stent effectiveness,
through the same `simulation_session._run_scenario` ->
`simulate_after_stent()` path every session uses. No physics happens
here: this module only decides *which effectiveness* each step uses and
*which step and sample* to stream at a given time. Every pressure, flow,
velocity and geometry value still comes from the simulator.

- Steps change at HEARTBEAT BOUNDARIES only. A heartbeat is taken to
  start at the flow minimum of the cardiac cycle (end-diastole), found
  from the simulated flow waveform itself. That is where flow is lowest
  and momentarily flat, so the change of configuration at the switch
  adds the smallest possible jump to pressure and velocity (both are
  proportional to flow) and no extra jump from the waveform's own slope.
- One step per heartbeat while the schedule moves, each changing the
  residual narrowing by at most `MAX_STEP_PP` percentage points. If a
  requested schedule would need a bigger change per beat (a short
  duration with a large decline), each beat moves by `MAX_STEP_PP` and
  the progression finishes later than requested rather than jumping.
- After the final effectiveness is reached the last step is held for
  the rest of the session.
- The schedule runs on the stream's own elapsed time, which already
  excludes paused time, so pausing the stream pauses the progression.

The healthy reference is unaffected: it is the session's one constant
reference run.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from typing import Literal

from backend.app.schemas.scenario import ScenarioConfig, StentConfig
from backend.app.schemas.simulation import ComparisonSummary
from simulation.stentguard_sim.physics.stent import apply_stent
from simulation.stentguard_sim.results import SimulationResult

PROGRESSION_LABEL = "Simulated progression (time-compressed, synthetic)"

ProgressionShape = Literal["linear", "sigmoid"]

# Largest change in residual narrowing between consecutive steps,
# percentage points.
MAX_STEP_PP = 1.0

# Steepness of the sigmoid schedule (a logistic over the duration,
# rescaled to run exactly from 0 to 1). 10 puts the steepest part in the
# middle third; its peak slope is ~2.5x the linear schedule's.
SIGMOID_STEEPNESS = 10.0


@dataclass(frozen=True)
class ProgressionSpec:
    """A stent's recorded progression: effectiveness declines from
    `start_effectiveness` to `final_effectiveness` over `duration_s`
    seconds of monitoring, following `shape`."""

    start_effectiveness: float
    final_effectiveness: float
    duration_s: float
    shape: ProgressionShape = "linear"


def schedule_fraction(shape: ProgressionShape, x: float) -> float:
    """Fraction of the decline completed at normalised time `x` (0 at the
    start, 1 at the end of the duration), clamped to [0, 1]."""
    x = min(max(x, 0.0), 1.0)
    if shape == "linear":
        return x
    k = SIGMOID_STEEPNESS
    lo = 1.0 / (1.0 + math.exp(k / 2))
    hi = 1.0 / (1.0 + math.exp(-k / 2))
    return (1.0 / (1.0 + math.exp(-k * (x - 0.5))) - lo) / (hi - lo)


def scheduled_effectiveness(spec: ProgressionSpec, t: float) -> float:
    """Effectiveness the schedule prescribes `t` seconds into monitoring."""
    fraction = schedule_fraction(spec.shape, t / spec.duration_s)
    return spec.start_effectiveness + (spec.final_effectiveness - spec.start_effectiveness) * fraction


@dataclass
class ProgressionStep:
    """One step: the configuration streamed from `start_s` until the next
    step's `start_s` (or for ever, for the last step)."""

    start_s: float
    effectiveness: float
    residual_stenosis_pct: float
    result: SimulationResult
    summary: ComparisonSummary | None = None
    vessel_geometry: object | None = None  # VesselGeometryPayload, filled by the stream
    windows: list[dict] | None = None  # ML feature windows, computed lazily


@dataclass
class ProgressionPlan:
    spec: ProgressionSpec
    lesion_pct: float
    period_s: float
    beat_offset_s: float
    """Time of the first flow minimum: steps switch at
    `beat_offset_s + n * period_s`."""
    steps: list[ProgressionStep] = field(default_factory=list)

    @property
    def final_step_start_s(self) -> float:
        return self.steps[-1].start_s

    def step_index_at(self, elapsed_s: float) -> int:
        """Index of the step active `elapsed_s` into the stream."""
        if elapsed_s < self.beat_offset_s or len(self.steps) == 1:
            return 0
        k = 1 + math.floor((elapsed_s - self.beat_offset_s) / self.period_s + 1e-9)
        return min(k, len(self.steps) - 1)

    def fraction_complete(self, step_index: int) -> float:
        start = self.spec.start_effectiveness
        span = start - self.spec.final_effectiveness
        return min(max((start - self.steps[step_index].effectiveness) / span, 0.0), 1.0)

    def is_active(self, step_index: int) -> bool:
        return step_index < len(self.steps) - 1


def flow_minimum_offset_s(result: SimulationResult, period_s: float) -> float:
    """Time of the flow minimum within the first cardiac cycle, read from
    the simulated flow waveform."""
    dt = result.time[1] - result.time[0]
    n = max(1, round(period_s / dt))
    first_cycle = result.flow[:n]
    return result.time[min(range(len(first_cycle)), key=first_cycle.__getitem__)]


def build_progression_plan(config: ScenarioConfig, spec: ProgressionSpec, run) -> ProgressionPlan:
    """Precompute every step. `run` is `simulation_session._run_scenario`
    (passed in to keep this module free of a session-store import); each
    step is `config` with only the stent effectiveness changed.

    Step 0 is `config` itself -- the run the session already streams
    without a progression -- so the start of a progressive session is
    exactly what it would have been."""
    lesion = config.stenosis.severity_pct
    period = 60.0 / config.heart_rate_bpm
    first = run(config)
    plan = ProgressionPlan(
        spec=spec,
        lesion_pct=lesion,
        period_s=period,
        beat_offset_s=flow_minimum_offset_s(first, period),
    )
    plan.steps.append(
        ProgressionStep(
            start_s=0.0,
            effectiveness=spec.start_effectiveness,
            residual_stenosis_pct=apply_stent(lesion, spec.start_effectiveness),
            result=first,
        )
    )
    # apply_stent is linear in effectiveness with slope `lesion` percentage
    # points per unit, so this is the largest effectiveness change that
    # keeps a step within MAX_STEP_PP of narrowing.
    max_de = MAX_STEP_PP / lesion if lesion > 0 else 1.0
    effectiveness = spec.start_effectiveness
    n = 0
    while effectiveness > spec.final_effectiveness + 1e-12:
        start_s = plan.beat_offset_s + n * period
        target = scheduled_effectiveness(spec, start_s)
        effectiveness = max(target, effectiveness - max_de, spec.final_effectiveness)
        if start_s >= spec.duration_s and target <= spec.final_effectiveness:
            effectiveness = max(effectiveness, spec.final_effectiveness)
        step_config = config.model_copy(
            update={
                "id": f"{config.id}--progression-{n + 1}",
                "stent": StentConfig(present=True, effectiveness=effectiveness),
            }
        )
        plan.steps.append(
            ProgressionStep(
                start_s=start_s,
                effectiveness=effectiveness,
                residual_stenosis_pct=apply_stent(lesion, effectiveness),
                result=run(step_config),
            )
        )
        n += 1
    return plan


def progression_sample(plan: ProgressionPlan, elapsed_s: float) -> tuple[int, int, float]:
    """Map stream time to `(step index, sample index, wire t)`. Every step
    is a periodic steady state from t = 0, so the sample is the one at the
    same phase of the cardiac cycle; `t` on the wire is the start of the
    current cycle plus that sample's time, so it never goes back."""
    k = plan.step_index_at(elapsed_s)
    time = plan.steps[k].result.time
    dt = time[1] - time[0]
    cycle_start = math.floor(elapsed_s / plan.period_s + 1e-9) * plan.period_s
    phase = elapsed_s - cycle_start
    idx = min(int(math.floor(phase / dt + 1e-9)), len(time) - 1)
    return k, idx, cycle_start + time[idx]


# --------------------------------------------------------------------------
# Trend of the pressure-drop ratio
# --------------------------------------------------------------------------

TREND_WINDOW_S = 10.0
# Below this rate (ratio units per simulated second) the ratio counts as
# stable: 0.01 over the 10 s window.
STABLE_RATE_PER_S = 0.001
# Hysteresis on the direction, so a rate hovering at the boundary does not
# flip the label beat by beat: leaving "stable" needs |rate| above
# TREND_ENTER_RATE_PER_S; returning to "stable" from rising/falling needs
# |rate| below TREND_EXIT_RATE_PER_S (half of it).
TREND_ENTER_RATE_PER_S = STABLE_RATE_PER_S
TREND_EXIT_RATE_PER_S = STABLE_RATE_PER_S / 2
# Rates are only reported once this much history exists (one heartbeat
# at 75 bpm), so the very first frames do not report a spurious slope.
MIN_TREND_WINDOW_S = 0.8

TrendDirection = Literal["rising", "stable", "falling"]


@dataclass(frozen=True)
class Trend:
    direction: TrendDirection
    rate_per_s: float
    window_s: float
    next_threshold: float | None
    seconds_to_next_threshold: float | None


def compute_trend(
    history: "deque[tuple[float, float]] | list[tuple[float, float]]",
    thresholds: tuple[float, ...],
    previous: TrendDirection = "stable",
) -> Trend:
    """Trend of the pressure-drop ratio from `history`, a time-ordered
    list of `(t, ratio)` covering (at most) the last `TREND_WINDOW_S`
    simulated seconds, newest last.

    `rate_per_s` is (newest - oldest) / (time between them). When the
    ratio is rising and below the top threshold, `seconds_to_next_threshold`
    is the linear extrapolation to the next threshold above it -- a
    straight-line estimate, not a prediction. It is `None` when the ratio
    is stable or falling, or already above every threshold.

    `previous` is the direction reported on the last frame. The direction
    has hysteresis: it leaves "stable" only when |rate| exceeds
    `TREND_ENTER_RATE_PER_S`, and a rising/falling trend stays so until
    |rate| drops below `TREND_EXIT_RATE_PER_S`."""
    if len(history) < 2:
        return Trend("stable", 0.0, 0.0, None, None)
    t0, r0 = history[0]
    t1, r1 = history[-1]
    window = t1 - t0
    if window < MIN_TREND_WINDOW_S:
        return Trend("stable", 0.0, window, None, None)
    rate = (r1 - r0) / window
    rising_above = TREND_EXIT_RATE_PER_S if previous == "rising" else TREND_ENTER_RATE_PER_S
    falling_below = -TREND_EXIT_RATE_PER_S if previous == "falling" else -TREND_ENTER_RATE_PER_S
    if rate > rising_above:
        direction: TrendDirection = "rising"
    elif rate < falling_below:
        direction = "falling"
    else:
        direction = "stable"
    next_threshold = next((th for th in sorted(thresholds) if th > r1), None)
    seconds = None
    if direction == "rising" and next_threshold is not None:
        seconds = (next_threshold - r1) / rate
    return Trend(direction, rate, window, next_threshold, seconds)


def push_ratio(history: "deque[tuple[float, float]]", t: float, ratio: float) -> None:
    """Append `(t, ratio)` and drop entries older than `TREND_WINDOW_S`."""
    history.append((t, ratio))
    while history and t - history[0][0] > TREND_WINDOW_S + 1e-9:
        history.popleft()
