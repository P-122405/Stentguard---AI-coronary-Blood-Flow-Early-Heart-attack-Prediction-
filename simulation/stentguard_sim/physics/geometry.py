"""Vessel geometry and the stenosis severity -> radius mapping.

All inputs/outputs here are SI (metres, square metres) — geometry.py is
part of the physics core and never sees mm.
"""
from __future__ import annotations

import math


def cross_sectional_area(radius_m: float) -> float:
    """A = pi * r^2"""
    return math.pi * radius_m**2


def effective_radius(baseline_radius_m: float, stenosis_percentage: float) -> float:
    """Effective lumen radius under a given percent-diameter stenosis.

    r_eff = r0 * (1 - stenosis_percentage / 100)

    stenosis_percentage=0   -> r_eff == baseline_radius_m exactly
    stenosis_percentage->100 -> r_eff -> 0 (rejected by ScenarioParams validation
                                            before it ever reaches this function)
    """
    return baseline_radius_m * (1.0 - stenosis_percentage / 100.0)
