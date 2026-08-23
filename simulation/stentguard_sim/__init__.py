"""StentGuard simulation engine -- Phase 2: physics-inspired reduced-order
coronary blood-flow simulator.

Supersedes the originally-planned 3-node RC-network / pressure-ODE model
(architecture Sections 10-13) with a simpler, purely algebraic model with
no ODE integration, chosen for a final-year academic project's
simplicity/explainability/validation goals. See
docs/mathematical_model.md for the full specification.

Not a medical device; not a CFD or clinically validated hemodynamic
model. All values are outputs of an illustrative, reduced-order
simulation.

Public API:
    simulate_scenario(name, **overrides)      -- named preset ("healthy"/"mild"/"moderate"/"severe")
    simulate(stenosis_percentage, **overrides) -- custom continuous severity
    simulate_before_stent(stenosis_percentage, **overrides)
    simulate_after_stent(stenosis_percentage, stent_effectiveness=..., **overrides)
    ScenarioParams, SimulationResult
"""
from simulation.stentguard_sim.parameters import ScenarioParams
from simulation.stentguard_sim.results import SimulationResult
from simulation.stentguard_sim.scenarios import (
    SEVERITY_CLASSES,
    classify_severity,
    simulate,
    simulate_after_stent,
    simulate_before_stent,
    simulate_scenario,
)

__all__ = [
    "ScenarioParams",
    "SimulationResult",
    "SEVERITY_CLASSES",
    "classify_severity",
    "simulate_scenario",
    "simulate",
    "simulate_before_stent",
    "simulate_after_stent",
]
