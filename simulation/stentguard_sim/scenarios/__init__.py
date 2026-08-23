"""Scenario presets and entry points (Phase 2): simulate_scenario(),
simulate(), simulate_before_stent(), simulate_after_stent().

YAML-based scenario-file loading/validation against a schema (as
originally sketched in architecture Section 12) is a later scenario-
generation phase, not implemented here -- Phase 2 only needs Python-
level scenario construction.
"""
from simulation.stentguard_sim.scenarios.presets import (
    PRESET_STENOSIS_PERCENTAGE,
    SEVERITY_CLASSES,
    classify_severity,
    simulate,
    simulate_after_stent,
    simulate_before_stent,
    simulate_scenario,
)

__all__ = [
    "SEVERITY_CLASSES",
    "PRESET_STENOSIS_PERCENTAGE",
    "classify_severity",
    "simulate_scenario",
    "simulate",
    "simulate_before_stent",
    "simulate_after_stent",
]
