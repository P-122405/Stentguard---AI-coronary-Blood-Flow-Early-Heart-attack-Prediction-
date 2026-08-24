"""Window-level feature extraction, matching the approved feature
schema in `datasets.stentguard_datasets.schema.FEATURE_COLUMNS` exactly.

Pure/in-memory: no filesystem writes, no randomness, no global mutable
state. Reimplements no physics -- every feature is a plain summary
statistic computed over signal arrays that already came out of the
Phase 2 simulator (via `windowing.Window`, or the small adapter in this
module for a full `SimulationResult`).

Statistics:
    mean -- arithmetic mean.
    std  -- population standard deviation (ddof=0, i.e. equivalent to
            numpy.std(..., ddof=0) / statistics.pstdev), never the
            sample (ddof=1) variant, per the approved Phase 3 design.
    pulsatility index -- (max - min) / mean. Undefined for a zero-mean
            signal; rather than silently returning NaN/Inf this raises
            ValueError, since a zero-mean physical flow/pressure signal
            is itself already a modeling anomaly worth surfacing loudly.

Leakage safety: the feature record is mechanically checked against
`FEATURE_COLUMNS` before being returned (see `_finalize_record`) --
ground-truth/label-source columns (stenosis_percentage, severity_class,
stent_state, stent_effectiveness, pre_stent_stenosis_percentage,
resistance_total_pa_s_m3, effective_radius_m, effective_area_m2) are
never assembled into a feature record in the first place, and this
check would catch it immediately if one ever were.
"""
from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from typing import Any

from datasets.stentguard_datasets.schema import FEATURE_COLUMNS
from datasets.stentguard_datasets.windowing import (
    DEFAULT_STEP_CYCLES,
    DEFAULT_WARMUP_CYCLES,
    DEFAULT_WINDOW_CYCLES,
    Window,
    extract_windows,
)
from simulation.stentguard_sim.results import SimulationResult

# Canonical raw signal names this module reads out of a window/adapter --
# matches schema.RAW_COLUMNS minus "run_id"/"t".
FLOW = "flow_ml_s"
PRESSURE = "pressure_mmhg"
PRESSURE_DROP_TOTAL = "pressure_drop_total_mmhg"
VELOCITY_BASELINE = "velocity_baseline_m_s"
VELOCITY_STENOSIS = "velocity_stenosis_m_s"


def simulation_result_to_signal_map(result: SimulationResult) -> dict[str, list[float]]:
    """The only adapter between the real Phase 2 `SimulationResult` and
    the canonical raw signal names used by windowing/features. Maps
    existing output fields 1:1 -- computes nothing, duplicates no
    physics."""
    return {
        FLOW: list(result.flow),
        PRESSURE: list(result.pressure),
        PRESSURE_DROP_TOTAL: list(result.pressure_drop.total),
        "pressure_drop_baseline_mmhg": list(result.pressure_drop.baseline),
        "pressure_drop_stenosis_extra_mmhg": list(result.pressure_drop.stenosis_extra),
        VELOCITY_BASELINE: list(result.velocity.baseline),
        VELOCITY_STENOSIS: list(result.velocity.stenosis),
    }


def extract_window_features(
    window: Window,
    run_id: str,
    heart_rate_bpm: float,
    baseline_radius_mm: float,
    mean_flow_ml_s: float,
    waveform_amplitude: float,
) -> dict[str, Any]:
    """Compute one feature row (dict) for a single window. Deterministic,
    pure, no filesystem/network/random access. Output keys are exactly
    `schema.FEATURE_COLUMNS`, in that order."""
    flow = window.signals[FLOW]
    pressure = window.signals[PRESSURE]
    pressure_drop_total = window.signals[PRESSURE_DROP_TOTAL]
    velocity_baseline = window.signals[VELOCITY_BASELINE]
    velocity_stenosis = window.signals[VELOCITY_STENOSIS]

    record = {
        "run_id": run_id,
        "window_index": window.window_index,
        "flow_mean": _mean(flow),
        "flow_std": _population_std(flow),
        "flow_pulsatility_index": _pulsatility_index(flow),
        "pressure_mean": _mean(pressure),
        "pressure_std": _population_std(pressure),
        "pressure_pulsatility_index": _pulsatility_index(pressure),
        "pressure_drop_total_mean": _mean(pressure_drop_total),
        "pressure_drop_total_std": _population_std(pressure_drop_total),
        "pressure_drop_total_max": _finite_max(pressure_drop_total),
        "velocity_baseline_mean": _mean(velocity_baseline),
        "velocity_stenosis_mean": _mean(velocity_stenosis),
        "velocity_stenosis_max": _finite_max(velocity_stenosis),
        "velocity_stenosis_std": _population_std(velocity_stenosis),
        "heart_rate_bpm": heart_rate_bpm,
        "baseline_radius_mm": baseline_radius_mm,
        "mean_flow_ml_s": mean_flow_ml_s,
        "waveform_amplitude": waveform_amplitude,
        "window_start_s": window.start_s,
        "window_end_s": window.end_s,
        "n_cycles_in_window": window.n_cycles_in_window,
    }
    return _finalize_record(record)


def extract_features_from_result(
    result: SimulationResult,
    run_id: str,
    warmup_cycles: int = DEFAULT_WARMUP_CYCLES,
    window_cycles: float = DEFAULT_WINDOW_CYCLES,
    step_cycles: float = DEFAULT_STEP_CYCLES,
) -> list[dict[str, Any]]:
    """Full pipeline for one simulation run: adapt -> warm-up removal ->
    windowing -> per-window features. One feature row per window,
    ordered by window_index. The known-configuration columns
    (heart_rate_bpm, baseline_radius_mm, mean_flow_ml_s,
    waveform_amplitude) are read from `result.scenario` -- the actual
    resolved `ScenarioParams` used to produce `result` -- not re-derived."""
    scenario = result.scenario
    signal_map = simulation_result_to_signal_map(result)
    windows = extract_windows(
        result.time,
        signal_map,
        scenario.heart_rate_bpm,
        warmup_cycles=warmup_cycles,
        window_cycles=window_cycles,
        step_cycles=step_cycles,
    )
    return [
        extract_window_features(
            window,
            run_id=run_id,
            heart_rate_bpm=scenario.heart_rate_bpm,
            baseline_radius_mm=scenario.baseline_radius_mm,
            mean_flow_ml_s=scenario.mean_flow_ml_s,
            waveform_amplitude=scenario.waveform_amplitude,
        )
        for window in windows
    ]


def _finalize_record(record: dict[str, Any]) -> dict[str, Any]:
    """Mechanically enforce the leakage policy: the record must contain
    exactly FEATURE_COLUMNS, no more, no less, in FEATURE_COLUMNS order."""
    record_keys = set(record)
    expected_keys = set(FEATURE_COLUMNS)
    if record_keys != expected_keys:
        missing = expected_keys - record_keys
        extra = record_keys - expected_keys
        raise ValueError(
            f"feature record does not match FEATURE_COLUMNS (missing={sorted(missing)}, "
            f"extra={sorted(extra)})"
        )
    return {column: record[column] for column in FEATURE_COLUMNS}


def _validate_finite(values: Sequence[float], label: str) -> None:
    if len(values) == 0:
        raise ValueError(f"{label}: signal must not be empty")
    for v in values:
        if not math.isfinite(v):
            raise ValueError(f"{label}: signal contains non-finite value(s) (NaN/Inf)")


def _mean(values: Sequence[float]) -> float:
    _validate_finite(values, "mean")
    return statistics.fmean(values)


def _population_std(values: Sequence[float]) -> float:
    """Population standard deviation (ddof=0) -- equivalent to
    numpy.std(values, ddof=0)."""
    _validate_finite(values, "std")
    return statistics.pstdev(values)


def _pulsatility_index(values: Sequence[float]) -> float:
    """(max - min) / mean. Raises ValueError for a zero (or otherwise
    non-finite-producing) mean instead of silently returning NaN/Inf --
    a deliberate design choice per the approved Phase 3 spec."""
    _validate_finite(values, "pulsatility_index")
    mean = statistics.fmean(values)
    if mean == 0:
        raise ValueError("pulsatility index is undefined for a zero-mean signal")
    return (max(values) - min(values)) / mean


def _finite_max(values: Sequence[float]) -> float:
    _validate_finite(values, "max")
    return max(values)
