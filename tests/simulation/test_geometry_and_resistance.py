"""Validation items 1-4, 6, 11, 13 (geometry, resistance, velocity, units)."""
import math

import pytest

from simulation.stentguard_sim.physics.geometry import cross_sectional_area, effective_radius
from simulation.stentguard_sim.physics.resistance import baseline_and_stenosis_resistance
from simulation.stentguard_sim.scenarios import simulate, simulate_scenario
from simulation.stentguard_sim.units import (
    bpm_to_period_s,
    m3_per_s_to_ml_per_s,
    mm_to_m,
    ml_per_s_to_m3_per_s,
    mmhg_to_pa,
    pa_to_mmhg,
)


def test_healthy_stenosis_produces_baseline_radius():
    """Item 1: 0% stenosis -> effective radius exactly equals baseline radius."""
    r0 = mm_to_m(1.5)
    assert effective_radius(r0, 0.0) == r0


def test_increasing_stenosis_decreases_effective_radius():
    """Item 2: monotonic radius decrease."""
    r0 = mm_to_m(1.5)
    radii = [effective_radius(r0, pct) for pct in (0, 10, 25, 55, 80, 99)]
    assert all(b < a for a, b in zip(radii, radii[1:]))


def test_increasing_stenosis_increases_resistance():
    """Item 3: monotonic resistance increase (both baseline+extra combined)."""
    r0 = mm_to_m(1.5)
    L = mm_to_m(40.0)
    L_sten = mm_to_m(6.0)
    mu = 3.5e-3
    totals = []
    for pct in (0, 10, 25, 55, 80, 99):
        r_eff = effective_radius(r0, pct)
        r_base, r_extra = baseline_and_stenosis_resistance(L, r0, L_sten, r_eff, mu)
        totals.append(r_base + r_extra)
    assert all(b > a for a, b in zip(totals, totals[1:]))


def test_zero_stenosis_has_exactly_zero_extra_resistance():
    """R_extra must vanish exactly at 0% stenosis, not just approximately."""
    r0 = mm_to_m(1.5)
    r_base, r_extra = baseline_and_stenosis_resistance(
        mm_to_m(40.0), r0, mm_to_m(6.0), effective_radius(r0, 0.0), 3.5e-3
    )
    assert r_extra == 0.0
    assert r_base > 0.0


def test_increasing_stenosis_increases_pressure_loss_under_equivalent_conditions():
    """Item 4: same waveform/geometry except stenosis_percentage -> higher mean pressure drop."""
    common = dict(heart_rate_bpm=75.0, mean_flow_ml_s=4.0, waveform_amplitude=0.4, duration_s=2.0)
    drops = []
    for pct in (0, 10, 25, 55, 80):
        result = simulate(stenosis_percentage=pct, **common)
        drops.append(result.summary_metrics["mean_pressure_drop"])
    assert all(b > a for a, b in zip(drops, drops[1:]))


def test_velocity_follows_v_equals_q_over_a():
    """Item 6."""
    result = simulate_scenario("moderate", duration_s=1.0)
    A_eff = result.parameters.effective_area_m2
    for q_ml_s, v_stenosis in zip(result.flow, result.velocity.stenosis):
        q_si = ml_per_s_to_m3_per_s(q_ml_s)
        assert math.isclose(v_stenosis, q_si / A_eff, rel_tol=1e-9)


def test_smaller_radius_produces_higher_velocity_for_same_flow():
    """Item 11: at any given timestep, the narrower (stenosis) cross-section
    shows higher velocity than the baseline cross-section, for the same flow."""
    result = simulate_scenario("severe", duration_s=1.0)
    assert all(
        v_sten > v_base for v_sten, v_base in zip(result.velocity.stenosis, result.velocity.baseline)
    )


@pytest.mark.parametrize(
    "forward,backward,value",
    [
        (mm_to_m, lambda m: m * 1000.0, 1.5),
        (mmhg_to_pa, pa_to_mmhg, 80.0),
        (ml_per_s_to_m3_per_s, m3_per_s_to_ml_per_s, 4.0),
    ],
)
def test_unit_conversions_are_reversible(forward, backward, value):
    """Item 13."""
    assert math.isclose(backward(forward(value)), value, rel_tol=1e-9)


def test_bpm_to_period_matches_definition():
    """Item 9 (partial, structural): T = 60 / HR exactly, by definition."""
    assert bpm_to_period_s(75.0) == pytest.approx(0.8)
    assert bpm_to_period_s(60.0) == pytest.approx(1.0)
