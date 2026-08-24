"""Warm-up removal and fixed sliding-window extraction over a Phase 2
simulation trajectory.

This module is deliberately independent of the simulator: it operates on
plain `time` / `signals` arrays (as produced by
`simulation.stentguard_sim.results.SimulationResult`, but nothing here
imports that module) and reimplements none of the physics. It is pure
and in-memory -- no filesystem access, no randomness.

Warm-up policy (Phase 3 design doc, Section 16 -- "Discard warm-up
transient (first N cycles, until pulsatile steady state)"):
    Discard the first `DEFAULT_WARMUP_CYCLES` (2) cardiac cycles.
    Note the Phase 2 model is a pure sinusoid with no per-cycle state
    (see physics/waveform.py) so there is no actual transient to settle
    -- this warm-up discard is applied anyway, uniformly, to follow the
    approved architecture's preprocessing pipeline and to keep the
    pipeline correct if the underlying physics ever gains real
    transient dynamics.

Windowing policy (same doc section, "slide a fixed-width window (e.g.
2-3 cardiac cycles)"):
    window duration = `DEFAULT_WINDOW_CYCLES` (2) cardiac cycles
    step duration    = `DEFAULT_STEP_CYCLES` (1) cardiac cycle
Both are computed from the scenario's actual heart_rate_bpm
(cycle_s = 60 / heart_rate_bpm), never hardcoded in seconds.

Only complete windows are emitted: a window is included only if the
time array actually covers its full [start, start + window_duration_s]
span. Trailing data that doesn't fill a full window is dropped, never
padded or resampled. If dropping incomplete data would leave zero
windows, a ValueError is raised instead of silently returning an empty
list.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

DEFAULT_WARMUP_CYCLES: int = 2
DEFAULT_WINDOW_CYCLES: float = 2.0
DEFAULT_STEP_CYCLES: float = 1.0


@dataclass(frozen=True)
class Window:
    """One complete, non-resampled slice of a trajectory."""

    window_index: int
    start_s: float
    end_s: float
    time: tuple[float, ...]
    signals: dict[str, tuple[float, ...]]
    n_cycles_in_window: float


def cardiac_cycle_duration_s(heart_rate_bpm: float) -> float:
    """T = 60 / heart_rate_bpm -- identical convention to
    simulation.stentguard_sim.units.bpm_to_period_s, kept independent
    here since windowing.py must not import the simulator."""
    _validate_heart_rate(heart_rate_bpm)
    return 60.0 / heart_rate_bpm


def remove_warmup(
    time: Sequence[float],
    signals: Mapping[str, Sequence[float]],
    heart_rate_bpm: float,
    warmup_cycles: int = DEFAULT_WARMUP_CYCLES,
) -> tuple[list[float], dict[str, list[float]]]:
    """Discard the first `warmup_cycles` cardiac cycles, using the
    actual time array (not an assumed samples-per-cycle count) to find
    the cutoff. Raises ValueError if too little data remains rather
    than silently returning an empty/near-empty series."""
    _validate_time_and_signals(time, signals)
    _validate_heart_rate(heart_rate_bpm)
    if warmup_cycles < 0:
        raise ValueError(f"warmup_cycles must be >= 0, got {warmup_cycles!r}")

    cycle_s = cardiac_cycle_duration_s(heart_rate_bpm)
    warmup_duration_s = warmup_cycles * cycle_s
    eps = _tolerance(time)
    cutoff = time[0] + warmup_duration_s

    start_idx = _first_index_at_or_after(time, cutoff, eps)
    if start_idx is None:
        raise ValueError(
            f"Insufficient data after warm-up: {warmup_cycles} warm-up cycle(s) "
            f"({warmup_duration_s:.6g}s) exceed the simulated duration "
            f"({time[-1] - time[0]:.6g}s)."
        )

    trimmed_time = list(time[start_idx:])
    if len(trimmed_time) < 2:
        raise ValueError(
            "Insufficient data after warm-up: fewer than 2 samples remain "
            f"({len(trimmed_time)} sample(s))."
        )
    trimmed_signals = {name: list(values[start_idx:]) for name, values in signals.items()}
    return trimmed_time, trimmed_signals


def window_time_series(
    time: Sequence[float],
    signals: Mapping[str, Sequence[float]],
    heart_rate_bpm: float,
    window_duration_s: float,
    step_duration_s: float,
) -> list[Window]:
    """Slide a fixed-duration, fixed-step window across `time`/`signals`.

    Only complete windows are emitted (default/only behavior in v1):
    a window is included only when the time array actually covers its
    full span. Any incomplete trailing remainder is dropped. Original
    input sequences are never mutated or resampled -- windows are exact
    sub-slices of the original samples.

    `n_cycles_in_window` is computed from the *actual* elapsed time of
    each window (end_s - start_s) / cycle_s, not from a sample count,
    so it reflects the real discrete-grid boundary of that window.

    Raises ValueError if zero complete windows can be formed, rather
    than silently returning an empty list.
    """
    _validate_time_and_signals(time, signals)
    _validate_heart_rate(heart_rate_bpm)
    if not (math.isfinite(window_duration_s) and window_duration_s > 0):
        raise ValueError(f"window_duration_s must be > 0, got {window_duration_s!r}")
    if not (math.isfinite(step_duration_s) and step_duration_s > 0):
        raise ValueError(f"step_duration_s must be > 0, got {step_duration_s!r}")

    time = list(time)
    signals = {name: list(values) for name, values in signals.items()}
    cycle_s = cardiac_cycle_duration_s(heart_rate_bpm)
    eps = _tolerance(time)

    t0 = time[0]
    t_last = time[-1]
    windows: list[Window] = []
    k = 0
    while True:
        window_start = t0 + k * step_duration_s
        window_end = window_start + window_duration_s
        if window_end > t_last + eps:
            break

        start_idx = _first_index_at_or_after(time, window_start, eps)
        end_idx = _last_index_at_or_before(time, window_end, eps)
        if start_idx is None or end_idx is None or end_idx <= start_idx:
            break

        actual_start = time[start_idx]
        actual_end = time[end_idx]
        windows.append(
            Window(
                window_index=k,
                start_s=actual_start,
                end_s=actual_end,
                time=tuple(time[start_idx : end_idx + 1]),
                signals={
                    name: tuple(values[start_idx : end_idx + 1])
                    for name, values in signals.items()
                },
                n_cycles_in_window=(actual_end - actual_start) / cycle_s,
            )
        )
        k += 1

    if not windows:
        raise ValueError(
            "No complete windows could be formed: window_duration_s="
            f"{window_duration_s:.6g}s exceeds the available duration "
            f"({t_last - t0:.6g}s)."
        )
    return windows


def extract_windows(
    time: Sequence[float],
    signals: Mapping[str, Sequence[float]],
    heart_rate_bpm: float,
    warmup_cycles: int = DEFAULT_WARMUP_CYCLES,
    window_cycles: float = DEFAULT_WINDOW_CYCLES,
    step_cycles: float = DEFAULT_STEP_CYCLES,
) -> list[Window]:
    """Full v1 pipeline: warm-up removal, then fixed 2-cycle windows on
    a 1-cycle step, all derived from the actual heart_rate_bpm."""
    trimmed_time, trimmed_signals = remove_warmup(time, signals, heart_rate_bpm, warmup_cycles)
    cycle_s = cardiac_cycle_duration_s(heart_rate_bpm)
    window_duration_s = window_cycles * cycle_s
    step_duration_s = step_cycles * cycle_s
    return window_time_series(
        trimmed_time, trimmed_signals, heart_rate_bpm, window_duration_s, step_duration_s
    )


def _validate_heart_rate(heart_rate_bpm: float) -> None:
    if not math.isfinite(heart_rate_bpm) or heart_rate_bpm <= 0:
        raise ValueError(f"heart_rate_bpm must be > 0, got {heart_rate_bpm!r}")


def _validate_time_and_signals(
    time: Sequence[float], signals: Mapping[str, Sequence[float]]
) -> None:
    if len(time) == 0:
        raise ValueError("time array must not be empty")
    if len(signals) == 0:
        raise ValueError("signals mapping must not be empty")
    for name, values in signals.items():
        if len(values) != len(time):
            raise ValueError(
                f"signal '{name}' has length {len(values)}, expected {len(time)} (== len(time))"
            )
    if not all(math.isfinite(t) for t in time):
        raise ValueError("time array contains non-finite values (NaN/Inf)")
    for i in range(1, len(time)):
        if time[i] <= time[i - 1]:
            raise ValueError(
                "time array must be strictly increasing "
                f"(found time[{i - 1}]={time[i - 1]!r} >= time[{i}]={time[i]!r}, "
                "non-monotonic or duplicate timestamps)"
            )


def _min_spacing(time: Sequence[float]) -> float:
    if len(time) < 2:
        return 0.0
    return min(time[i + 1] - time[i] for i in range(len(time) - 1))


def _tolerance(time: Sequence[float]) -> float:
    spacing = _min_spacing(time)
    return spacing / 2.0 if spacing > 0 else 1e-9


def _first_index_at_or_after(time: Sequence[float], target: float, eps: float) -> int | None:
    for i, t in enumerate(time):
        if t >= target - eps:
            return i
    return None


def _last_index_at_or_before(time: Sequence[float], target: float, eps: float) -> int | None:
    result = None
    for i, t in enumerate(time):
        if t <= target + eps:
            result = i
        else:
            break
    return result
