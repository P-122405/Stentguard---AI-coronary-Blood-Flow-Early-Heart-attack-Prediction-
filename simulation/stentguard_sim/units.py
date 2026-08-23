"""Unit conversion boundary for the StentGuard simulator.

The physics core (``physics/``) works exclusively in SI units (metres,
pascals, cubic-metres-per-second, seconds, pascal-seconds). Scenario
configuration and simulation results use clinical/display units (mm,
mmHg, mL/s, bpm). These are the ONLY functions in the codebase allowed
to convert between the two — no other module should hard-code a
conversion constant.
"""
from __future__ import annotations

MM_PER_M = 1_000.0
PA_PER_MMHG = 133.322
M3_PER_ML = 1e-6


def mm_to_m(value_mm: float) -> float:
    return value_mm / MM_PER_M


def m_to_mm(value_m: float) -> float:
    return value_m * MM_PER_M


def mmhg_to_pa(value_mmhg: float) -> float:
    return value_mmhg * PA_PER_MMHG


def pa_to_mmhg(value_pa: float) -> float:
    return value_pa / PA_PER_MMHG


def ml_per_s_to_m3_per_s(value_ml_s: float) -> float:
    return value_ml_s * M3_PER_ML


def m3_per_s_to_ml_per_s(value_m3_s: float) -> float:
    return value_m3_s / M3_PER_ML


def bpm_to_period_s(heart_rate_bpm: float) -> float:
    """Cardiac period T = 60 / HR."""
    return 60.0 / heart_rate_bpm
