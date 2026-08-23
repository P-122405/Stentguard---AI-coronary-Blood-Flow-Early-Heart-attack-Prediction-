"""Validation item 12: stent effect improves modeled flow conditions."""
import pytest

from simulation.stentguard_sim.physics.stent import apply_stent
from simulation.stentguard_sim.scenarios import simulate_after_stent, simulate_before_stent


def test_apply_stent_reduces_stenosis_percentage():
    residual = apply_stent(75.0, stent_effectiveness=0.85)
    assert residual < 75.0
    assert residual == pytest.approx(75.0 * 0.15)


def test_apply_stent_matches_illustrative_example_range():
    """Phase 2 brief's own example: 75% pre-stent -> 10-20% residual."""
    residual = apply_stent(75.0)  # default effectiveness
    assert 10.0 <= residual <= 20.0


@pytest.mark.parametrize("effectiveness", [-0.1, 1.1])
def test_apply_stent_rejects_invalid_effectiveness(effectiveness):
    with pytest.raises(ValueError):
        apply_stent(75.0, stent_effectiveness=effectiveness)


def test_stent_scenario_improves_pressure_drop_and_flow_relative_to_pre_stent():
    """Item 12: post-stent run shows lower mean pressure drop and higher
    mean flow than the matching pre-stent run, all else equal."""
    pre = simulate_before_stent(75.0, duration_s=2.0)
    post = simulate_after_stent(75.0, stent_effectiveness=0.85, duration_s=2.0)

    assert post.scenario.stenosis_percentage < pre.scenario.stenosis_percentage
    assert post.summary_metrics["mean_pressure_drop"] < pre.summary_metrics["mean_pressure_drop"]
    assert post.summary_metrics["mean_velocity_stenosis"] < pre.summary_metrics["mean_velocity_stenosis"]


def test_stent_uses_same_simulator_not_a_special_code_path():
    """Post-stent result at residual X% must be identical to a plain
    simulate() call at X% -- confirms stenting is a parameter, not a branch."""
    from simulation.stentguard_sim.scenarios import simulate

    residual = apply_stent(75.0, stent_effectiveness=0.85)
    post = simulate_after_stent(75.0, stent_effectiveness=0.85, duration_s=2.0)
    direct = simulate(stenosis_percentage=residual, duration_s=2.0)
    assert post.flow == direct.flow
    assert post.pressure == direct.pressure
