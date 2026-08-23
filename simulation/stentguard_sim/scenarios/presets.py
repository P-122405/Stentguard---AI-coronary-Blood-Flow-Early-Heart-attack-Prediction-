"""Named synthetic scenario presets and the scenario-level entry points.

SEVERITY_CLASSES below are the project's synthetic labeling convention
(also used later by the ML classification task) and MUST NOT be
described as clinical diagnostic thresholds -- they exist purely to
give the classifier well-separated classes to predict.
"""
from __future__ import annotations

from simulation.stentguard_sim.parameters import ScenarioParams
from simulation.stentguard_sim.physics.stent import DEFAULT_STENT_EFFECTIVENESS, apply_stent
from simulation.stentguard_sim.results import SimulationResult
from simulation.stentguard_sim.solver import run_simulation

# Synthetic severity-class ranges (percent diameter stenosis), NOT a
# clinical diagnostic grading scale.
SEVERITY_CLASSES: dict[str, tuple[float, float]] = {
    "healthy": (0.0, 9.0),
    "mild": (10.0, 49.0),
    "moderate": (50.0, 69.0),
    "severe": (70.0, 99.0),
}

# One illustrative stenosis_percentage per named preset -- chosen as a
# representative interior point of each synthetic class, matching the
# Phase 2 brief's own worked examples.
PRESET_STENOSIS_PERCENTAGE: dict[str, float] = {
    "healthy": 0.0,
    "mild": 25.0,
    "moderate": 55.0,
    "severe": 80.0,
}


def classify_severity(stenosis_percentage: float) -> str:
    """Map a continuous stenosis_percentage to its synthetic severity
    class. Purely a labeling convenience -- never used by the physics."""
    for label, (low, high) in SEVERITY_CLASSES.items():
        if low <= stenosis_percentage <= high:
            return label
    raise ValueError(f"stenosis_percentage {stenosis_percentage} outside all defined classes")


def simulate_scenario(name: str, **overrides) -> SimulationResult:
    """Run one of the named synthetic presets: 'healthy' | 'mild' |
    'moderate' | 'severe'. Any ScenarioParams field may be overridden,
    e.g. simulate_scenario("severe", heart_rate_bpm=100)."""
    key = name.lower()
    if key not in PRESET_STENOSIS_PERCENTAGE:
        raise ValueError(
            f"Unknown scenario preset '{name}'. Expected one of: "
            f"{sorted(PRESET_STENOSIS_PERCENTAGE)}"
        )
    stenosis_percentage = overrides.pop("stenosis_percentage", PRESET_STENOSIS_PERCENTAGE[key])
    scenario = ScenarioParams(name=key, stenosis_percentage=stenosis_percentage, **overrides)
    return run_simulation(scenario)


def simulate(stenosis_percentage: float, name: str | None = None, **overrides) -> SimulationResult:
    """Run a custom scenario at any continuous stenosis_percentage in [0, 100)."""
    scenario_name = name or f"custom-{stenosis_percentage:g}pct"
    scenario = ScenarioParams(
        name=scenario_name, stenosis_percentage=stenosis_percentage, **overrides
    )
    return run_simulation(scenario)


def simulate_before_stent(stenosis_percentage: float, **overrides) -> SimulationResult:
    """Pre-stent scenario -- identical to `simulate`, named for clarity
    when paired with `simulate_after_stent`."""
    name = overrides.pop("name", f"pre-stent-{stenosis_percentage:g}pct")
    return simulate(stenosis_percentage=stenosis_percentage, name=name, **overrides)


def simulate_after_stent(
    stenosis_percentage: float,
    stent_effectiveness: float = DEFAULT_STENT_EFFECTIVENESS,
    **overrides,
) -> SimulationResult:
    """Post-stent scenario: applies the reduced-order stent-effect
    transform (physics.stent.apply_stent) to get a residual stenosis
    percentage, then runs the identical simulator on that residual --
    stenting is a different parameter set, never a different code path."""
    residual_stenosis_percentage = apply_stent(stenosis_percentage, stent_effectiveness)
    name = overrides.pop(
        "name", f"post-stent-{stenosis_percentage:g}pct-to-{residual_stenosis_percentage:.1f}pct"
    )
    return simulate(stenosis_percentage=residual_stenosis_percentage, name=name, **overrides)
