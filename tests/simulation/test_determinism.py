"""Validation items 7-8: determinism / repeatability."""
from simulation.stentguard_sim.scenarios import simulate_scenario


def test_healthy_simulation_is_deterministic():
    """Item 7."""
    a = simulate_scenario("healthy")
    b = simulate_scenario("healthy")
    assert a.flow == b.flow
    assert a.pressure == b.pressure


def test_running_same_scenario_twice_gives_equivalent_results():
    """Item 8, generalized beyond the healthy case."""
    for name in ("healthy", "mild", "moderate", "severe"):
        a = simulate_scenario(name)
        b = simulate_scenario(name)
        assert a.time == b.time
        assert a.flow == b.flow
        assert a.pressure == b.pressure
        assert a.velocity.baseline == b.velocity.baseline
        assert a.velocity.stenosis == b.velocity.stenosis
        assert a.summary_metrics == b.summary_metrics
