"""Physics-inspired reduced-order equations: geometry, Poiseuille-family
resistance (baseline + stenosis-extra), the pulsatile inlet waveform, and
the reduced-order stent-effect transform. Purely algebraic, per-timestep
-- no ODE state, no numerical solver. See docs/mathematical_model.md.
"""
from simulation.stentguard_sim.physics.geometry import cross_sectional_area, effective_radius
from simulation.stentguard_sim.physics.resistance import (
    baseline_and_stenosis_resistance,
    poiseuille_resistance,
)
from simulation.stentguard_sim.physics.stent import DEFAULT_STENT_EFFECTIVENESS, apply_stent
from simulation.stentguard_sim.physics.waveform import flow_waveform

__all__ = [
    "cross_sectional_area",
    "effective_radius",
    "poiseuille_resistance",
    "baseline_and_stenosis_resistance",
    "flow_waveform",
    "apply_stent",
    "DEFAULT_STENT_EFFECTIVENESS",
]
