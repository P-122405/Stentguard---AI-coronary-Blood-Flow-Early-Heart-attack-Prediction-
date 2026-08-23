"""Simulation output contract.

Time-series values and summary metrics are kept in clearly separate
containers (SimulationResult.time/flow/pressure/pressure_drop/velocity
vs. SimulationResult.summary_metrics) per the Phase 2 output-interface
requirement.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from simulation.stentguard_sim.parameters import ScenarioParams

MODEL_VERSION = "phase2-physics-inspired-0.1.0"

UNITS = {
    "time": "s",
    "flow": "mL/s",
    "pressure": "mmHg",
    "pressure_drop": "mmHg",
    "velocity": "m/s",
}


@dataclass(frozen=True)
class PressureDrop:
    total: list[float]
    baseline: list[float]
    stenosis_extra: list[float]


@dataclass(frozen=True)
class Velocity:
    baseline: list[float]
    stenosis: list[float]


@dataclass(frozen=True)
class ResolvedPhysicsParameters:
    """Physical quantities resolved once per run, in SI, before the
    per-timestep loop -- kept alongside the result for traceability."""

    baseline_radius_m: float
    effective_radius_m: float
    baseline_area_m2: float
    effective_area_m2: float
    resistance_baseline_pa_s_m3: float
    resistance_stenosis_extra_pa_s_m3: float
    resistance_total_pa_s_m3: float
    cardiac_period_s: float


@dataclass(frozen=True)
class SimulationResult:
    metadata: dict
    scenario: ScenarioParams
    parameters: ResolvedPhysicsParameters

    # time-series values (one entry per simulated timestep)
    time: list[float]
    flow: list[float]
    pressure: list[float]
    pressure_drop: PressureDrop
    velocity: Velocity

    # aggregate values, distinct from the time-series above
    summary_metrics: dict = field(default_factory=dict)


def build_metadata(scenario_name: str) -> dict:
    return {
        "scenario_name": scenario_name,
        "model_version": MODEL_VERSION,
        "model_kind": "physics-inspired reduced-order simulation (not CFD, not clinically validated)",
        "units": dict(UNITS),
    }


def compute_summary_metrics(
    flow: list[float],
    pressure: list[float],
    pressure_drop: PressureDrop,
    velocity: Velocity,
    stenosis_percentage: float,
) -> dict:
    return {
        "mean_flow": _mean(flow),
        "peak_flow": max(flow),
        "min_flow": min(flow),
        "mean_pressure": _mean(pressure),
        "min_pressure": min(pressure),
        "max_pressure": max(pressure),
        "mean_velocity_baseline": _mean(velocity.baseline),
        "peak_velocity_baseline": max(velocity.baseline),
        "mean_velocity_stenosis": _mean(velocity.stenosis),
        "peak_velocity_stenosis": max(velocity.stenosis),
        "mean_pressure_drop": _mean(pressure_drop.total),
        "max_pressure_drop": max(pressure_drop.total),
        "mean_pressure_drop_baseline": _mean(pressure_drop.baseline),
        "mean_pressure_drop_stenosis_extra": _mean(pressure_drop.stenosis_extra),
        "stenosis_percentage": stenosis_percentage,
    }


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)
