"""Deterministic pulsatile inlet flow waveform.

Q(t) = Q_mean * (1 + A * sin(2*pi*t / T)),  T = 60 / heart_rate_bpm

A pure sinusoid: C-infinity continuous, trivially periodic, and exactly
reproducible cycle-to-cycle by construction (no per-cycle state, no
randomness). Positivity of Q(t) for all t is guaranteed by
ScenarioParams validation requiring 0 <= amplitude < 1 together with
mean_flow > 0 -- this module performs no clamping because none should
ever be needed for a validated scenario.
"""
from __future__ import annotations

import math


def flow_waveform(t_s: float, mean_flow_m3_s: float, amplitude: float, period_s: float) -> float:
    return mean_flow_m3_s * (1.0 + amplitude * math.sin(2.0 * math.pi * t_s / period_s))
