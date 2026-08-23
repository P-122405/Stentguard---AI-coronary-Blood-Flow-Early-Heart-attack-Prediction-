"""Simulation engine — Phase 2 physics-inspired model.

NOTE ON NAMING: this module predates Phase 2's architectural change and
is kept as `solver.py` to avoid an unnecessary rename of the Phase 1
scaffold. There is, however, no numerical solver here anymore: the
Phase 2 model is purely algebraic per timestep (no ODE, no compliance,
no adaptive integration) -- see docs/mathematical_model.md for why this
supersedes the previously planned 3-node RC-network/solve_ivp approach.

`run_simulation` is the single entry point: given a validated
ScenarioParams, it builds a fixed time grid, evaluates the pulsatile
flow waveform and the resulting pressure/velocity at every sample, and
returns a SimulationResult. Every value is a deterministic function of
`t` and the input parameters -- no randomness anywhere in this module.
"""
from __future__ import annotations

from simulation.stentguard_sim.parameters import ScenarioParams
from simulation.stentguard_sim.physics.geometry import cross_sectional_area, effective_radius
from simulation.stentguard_sim.physics.resistance import baseline_and_stenosis_resistance
from simulation.stentguard_sim.physics.waveform import flow_waveform
from simulation.stentguard_sim.results import (
    PressureDrop,
    ResolvedPhysicsParameters,
    SimulationResult,
    Velocity,
    build_metadata,
    compute_summary_metrics,
)
from simulation.stentguard_sim.units import (
    bpm_to_period_s,
    m3_per_s_to_ml_per_s,
    ml_per_s_to_m3_per_s,
    mm_to_m,
    mmhg_to_pa,
    pa_to_mmhg,
)


def run_simulation(scenario: ScenarioParams) -> SimulationResult:
    # --- Section: convert to SI once, at the physics-core boundary ---
    baseline_radius_m = mm_to_m(scenario.baseline_radius_mm)
    vessel_length_m = mm_to_m(scenario.vessel_length_mm)
    stenosis_length_m = mm_to_m(scenario.stenosis_length_mm)
    mean_flow_m3_s = ml_per_s_to_m3_per_s(scenario.mean_flow_ml_s)
    reference_pressure_pa = mmhg_to_pa(scenario.reference_pressure_mmhg)
    period_s = bpm_to_period_s(scenario.heart_rate_bpm)

    # --- Section: resolve geometry/resistance once per run ---
    effective_radius_m = effective_radius(baseline_radius_m, scenario.stenosis_percentage)
    baseline_area_m2 = cross_sectional_area(baseline_radius_m)
    effective_area_m2 = cross_sectional_area(effective_radius_m)
    resistance_baseline, resistance_extra = baseline_and_stenosis_resistance(
        vessel_length_m=vessel_length_m,
        baseline_radius_m=baseline_radius_m,
        stenosis_length_m=stenosis_length_m,
        effective_radius_m=effective_radius_m,
        viscosity_pa_s=scenario.blood_viscosity_pa_s,
    )
    resistance_total = resistance_baseline + resistance_extra

    resolved_parameters = ResolvedPhysicsParameters(
        baseline_radius_m=baseline_radius_m,
        effective_radius_m=effective_radius_m,
        baseline_area_m2=baseline_area_m2,
        effective_area_m2=effective_area_m2,
        resistance_baseline_pa_s_m3=resistance_baseline,
        resistance_stenosis_extra_pa_s_m3=resistance_extra,
        resistance_total_pa_s_m3=resistance_total,
        cardiac_period_s=period_s,
    )

    # --- Section: fixed timestep grid (no adaptive stepping needed) ---
    n_steps = int(round(scenario.duration_s / scenario.timestep_s)) + 1
    time = [i * scenario.timestep_s for i in range(n_steps)]

    # --- Section: per-timestep algebraic evaluation ---
    flow_si = [flow_waveform(t, mean_flow_m3_s, scenario.waveform_amplitude, period_s) for t in time]
    pressure_drop_baseline_si = [q * resistance_baseline for q in flow_si]
    pressure_drop_extra_si = [q * resistance_extra for q in flow_si]
    pressure_drop_total_si = [
        base + extra for base, extra in zip(pressure_drop_baseline_si, pressure_drop_extra_si)
    ]
    pressure_inlet_si = [reference_pressure_pa + dp for dp in pressure_drop_total_si]
    velocity_baseline_si = [q / baseline_area_m2 for q in flow_si]
    velocity_stenosis_si = [q / effective_area_m2 for q in flow_si]

    # --- Section: convert back to display units at the output boundary ---
    flow = [m3_per_s_to_ml_per_s(q) for q in flow_si]
    pressure = [pa_to_mmhg(p) for p in pressure_inlet_si]
    pressure_drop = PressureDrop(
        total=[pa_to_mmhg(x) for x in pressure_drop_total_si],
        baseline=[pa_to_mmhg(x) for x in pressure_drop_baseline_si],
        stenosis_extra=[pa_to_mmhg(x) for x in pressure_drop_extra_si],
    )
    velocity = Velocity(baseline=velocity_baseline_si, stenosis=velocity_stenosis_si)

    summary_metrics = compute_summary_metrics(
        flow=flow,
        pressure=pressure,
        pressure_drop=pressure_drop,
        velocity=velocity,
        stenosis_percentage=scenario.stenosis_percentage,
    )

    return SimulationResult(
        metadata=build_metadata(scenario.name),
        scenario=scenario,
        parameters=resolved_parameters,
        time=time,
        flow=flow,
        pressure=pressure,
        pressure_drop=pressure_drop,
        velocity=velocity,
        summary_metrics=summary_metrics,
    )
