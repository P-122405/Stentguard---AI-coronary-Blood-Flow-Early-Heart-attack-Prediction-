"""Validation items 5, 9, 10 (flow bounds, waveform period, mean-flow scaling)."""
import math

from simulation.stentguard_sim.scenarios import simulate
from simulation.stentguard_sim.validation import all_finite, all_positive


def test_flow_remains_within_reasonable_numerical_bounds():
    """Item 5: no NaN/Inf, and flow stays within [Q_mean*(1-A), Q_mean*(1+A)]."""
    mean_flow = 4.0
    amplitude = 0.4
    result = simulate(stenosis_percentage=25.0, mean_flow_ml_s=mean_flow, waveform_amplitude=amplitude)
    assert all_finite(result.flow)
    assert all_positive(result.flow)
    lower = mean_flow * (1 - amplitude)
    upper = mean_flow * (1 + amplitude)
    assert all(lower - 1e-9 <= q <= upper + 1e-9 for q in result.flow)


def test_waveform_period_matches_sixty_over_heart_rate():
    """Item 9: successive peaks are spaced by T = 60/HR."""
    heart_rate = 75.0
    expected_period = 60.0 / heart_rate
    result = simulate(
        stenosis_percentage=0.0,
        heart_rate_bpm=heart_rate,
        duration_s=4.0,
        timestep_s=0.001,
        waveform_amplitude=0.4,
    )
    # locate local maxima in the flow trace
    peak_times = [
        t
        for i, t in enumerate(result.time)
        if 0 < i < len(result.flow) - 1
        and result.flow[i] > result.flow[i - 1]
        and result.flow[i] > result.flow[i + 1]
    ]
    assert len(peak_times) >= 2
    spacings = [b - a for a, b in zip(peak_times, peak_times[1:])]
    for spacing in spacings:
        assert math.isclose(spacing, expected_period, rel_tol=0.02)


def test_increasing_mean_flow_increases_flow_output():
    """Item 10."""
    means = []
    for mean_flow in (2.0, 4.0, 8.0):
        result = simulate(stenosis_percentage=25.0, mean_flow_ml_s=mean_flow, duration_s=1.0)
        means.append(result.summary_metrics["mean_flow"])
    assert all(b > a for a, b in zip(means, means[1:]))


def test_pressure_is_derived_from_flow_via_resistance():
    """Pressure drop must equal Q * R_total (ΔP = Q×R), never be independently generated."""
    from simulation.stentguard_sim.units import ml_per_s_to_m3_per_s, pa_to_mmhg

    result = simulate(stenosis_percentage=55.0, duration_s=1.0)
    R_total = result.parameters.resistance_total_pa_s_m3
    for q_ml_s, dp_mmhg in zip(result.flow, result.pressure_drop.total):
        expected_dp_mmhg = pa_to_mmhg(ml_per_s_to_m3_per_s(q_ml_s) * R_total)
        assert math.isclose(dp_mmhg, expected_dp_mmhg, rel_tol=1e-9)

    for p_mmhg, dp_mmhg in zip(result.pressure, result.pressure_drop.total):
        assert math.isclose(p_mmhg - result.scenario.reference_pressure_mmhg, dp_mmhg, rel_tol=1e-9)
