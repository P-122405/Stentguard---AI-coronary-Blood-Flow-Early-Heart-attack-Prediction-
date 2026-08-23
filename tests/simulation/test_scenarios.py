"""Scenario preset generation and the synthetic severity-class labeling
(explicitly NOT a clinical diagnostic scale -- see docs/mathematical_model.md)."""
import pytest

from simulation.stentguard_sim.scenarios import (
    SEVERITY_CLASSES,
    classify_severity,
    simulate,
    simulate_scenario,
)


@pytest.mark.parametrize("name", ["healthy", "mild", "moderate", "severe"])
def test_named_presets_run_and_land_in_their_own_class(name):
    result = simulate_scenario(name)
    low, high = SEVERITY_CLASSES[name]
    assert low <= result.scenario.stenosis_percentage <= high
    assert classify_severity(result.scenario.stenosis_percentage) == name


def test_unknown_preset_name_raises():
    with pytest.raises(ValueError):
        simulate_scenario("critical")


@pytest.mark.parametrize("pct", [0, 25, 55, 80])
def test_custom_continuous_stenosis_percentage(pct):
    """Phase 2 brief's own worked examples must all run cleanly."""
    result = simulate(stenosis_percentage=pct)
    assert result.scenario.stenosis_percentage == pct


def test_preset_overrides_are_applied():
    result = simulate_scenario("severe", heart_rate_bpm=120.0)
    assert result.scenario.heart_rate_bpm == 120.0
