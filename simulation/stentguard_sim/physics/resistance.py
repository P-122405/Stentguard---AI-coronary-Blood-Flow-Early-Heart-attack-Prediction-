"""Poiseuille-inspired flow resistance, split into a baseline vessel term
and an additional stenosis-only term.

Both terms use the identical Hagen-Poiseuille formula family
(R = 8*mu*L / (pi*r^4)) so they are dimensionally and physically
consistent with each other -- the "stenosis effect" is not a separate,
independently-sourced empirical formula bolted onto a different one.

All inputs/outputs are SI.
"""
from __future__ import annotations

import math


def poiseuille_resistance(length_m: float, radius_m: float, viscosity_pa_s: float) -> float:
    """R = 8 * eta * L / (pi * r^4)  [Pa*s/m^3]

    Represents: viscous resistance of one cylindrical segment under
    steady, fully-developed laminar flow of a Newtonian fluid.
    Assumptions: Newtonian, laminar, fully-developed (no entrance
    length), rigid geometry for the duration of one simulation run.
    """
    return 8.0 * viscosity_pa_s * length_m / (math.pi * radius_m**4)


def baseline_and_stenosis_resistance(
    vessel_length_m: float,
    baseline_radius_m: float,
    stenosis_length_m: float,
    effective_radius_m: float,
    viscosity_pa_s: float,
) -> tuple[float, float]:
    """Return (R_base, R_extra).

    R_base  = resistance of the whole vessel at its healthy (baseline)
              radius -- always present, independent of stenosis severity.
    R_extra = the ADDITIONAL resistance contributed by narrowing, over
              the stenosis segment length only:

                  R_extra = 8*eta*L_sten/pi * (1/r_eff^4 - 1/r0^4)

              At effective_radius_m == baseline_radius_m this is exactly
              zero (same value subtracted from itself), so the
              zero-stenosis limiting case is exact by construction, not
              approximately small. R_extra increases strictly
              monotonically as effective_radius_m decreases.
    """
    r_base = poiseuille_resistance(vessel_length_m, baseline_radius_m, viscosity_pa_s)
    r_extra = (
        8.0
        * viscosity_pa_s
        * stenosis_length_m
        / math.pi
        * (1.0 / effective_radius_m**4 - 1.0 / baseline_radius_m**4)
    )
    return r_base, r_extra
