"""Tests for simulation/stentguard_sim/dense_vessel_state.py (Core Phase 2D).

Checklist:
  1. Canonical VesselState invariants remain valid (node count, s_frac
     ordering/bounds, endpoints at 0.0/1.0) -- via VesselState's own
     __post_init__, exercised through real construction.
  2. Node ordering / s_frac bounds are deterministic.
  3. Geometry remains derived, never stored redundantly.
  4. Stenosis region is correctly represented, and agrees with the
     already-tested 3-node adapter's own derivation.
  5. Existing healthy-vessel behavior is preserved (no stenosis ->
     constant baseline radius, no location).
  6. Existing stenosis behavior is preserved (minimum radius at the
     lesion center, matching the severity->radius relationship).
  7. No unsupported spatial clinical quantities are fabricated
     (interior nodes carry no pressure/velocity; only real flow).
  8. Adapter behavior is deterministic.
  9. Existing Phase 2A/2B/2C tests continue passing -- verified by the
     full existing suite, not a test in this file.
"""
from __future__ import annotations

import pytest

from simulation.stentguard_sim.dense_vessel_state import (
    DEFAULT_DENSE_NODE_COUNT,
    dense_vessel_state_from_result,
)
from simulation.stentguard_sim.scenarios.presets import simulate, simulate_scenario
from simulation.stentguard_sim.vessel_geometry import build_vessel_geometry_from_state
from simulation.stentguard_sim.vessel_state import centered_lesion_interval_frac, vessel_state_from_result


@pytest.fixture()
def healthy_result():
    return simulate_scenario("healthy")


@pytest.fixture()
def severe_result():
    return simulate_scenario("severe")


# --------------------------------------------------------------------------
# 1-2. Canonical VesselState invariants / deterministic ordering.
# --------------------------------------------------------------------------


def test_default_node_count_matches_the_documented_constant(severe_result):
    state = dense_vessel_state_from_result(severe_result, idx=0)
    assert len(state.nodes) == DEFAULT_DENSE_NODE_COUNT == 21


def test_custom_n_samples_is_respected(severe_result):
    state = dense_vessel_state_from_result(severe_result, idx=0, n_samples=41)
    assert len(state.nodes) == 41


def test_n_samples_below_two_is_rejected(severe_result):
    with pytest.raises(ValueError, match="n_samples must be >= 2"):
        dense_vessel_state_from_result(severe_result, idx=0, n_samples=1)


def test_node_s_fracs_are_ordered_and_span_0_to_1(severe_result):
    state = dense_vessel_state_from_result(severe_result, idx=0)
    s_fracs = [node.s_frac for node in state.nodes]
    assert s_fracs == sorted(s_fracs)
    assert s_fracs[0] == 0.0
    assert s_fracs[-1] == 1.0
    assert all(0.0 <= s <= 1.0 for s in s_fracs)


def test_default_node_count_places_a_node_exactly_at_the_lesion_center(severe_result):
    state = dense_vessel_state_from_result(severe_result, idx=0)
    s_fracs = [node.s_frac for node in state.nodes]
    assert 0.5 in s_fracs


def test_rejects_out_of_range_idx(severe_result):
    with pytest.raises(ValueError, match="out of range"):
        dense_vessel_state_from_result(severe_result, idx=len(severe_result.time))


def test_rejects_negative_idx(severe_result):
    with pytest.raises(ValueError, match="out of range"):
        dense_vessel_state_from_result(severe_result, idx=-1)


# --------------------------------------------------------------------------
# 3. Geometry remains derived, never stored redundantly.
# --------------------------------------------------------------------------


def test_geometry_is_derived_on_demand_from_the_dense_state(severe_result):
    state = dense_vessel_state_from_result(severe_result, idx=0)
    geometry = build_vessel_geometry_from_state(state)

    assert geometry.nodes == state.nodes  # never a second, duplicated node tuple
    assert len(geometry.upper_boundary) == len(state.nodes)
    assert len(geometry.lower_boundary) == len(state.nodes)


def test_geometry_boundary_separation_is_smallest_at_the_stenosis_center(severe_result):
    state = dense_vessel_state_from_result(severe_result, idx=0)
    geometry = build_vessel_geometry_from_state(state)

    def _width(i: int) -> float:
        u, l = geometry.upper_boundary[i], geometry.lower_boundary[i]
        return ((u.x_mm - l.x_mm) ** 2 + (u.y_mm - l.y_mm) ** 2) ** 0.5

    widths = [_width(i) for i in range(len(state.nodes))]
    center_idx = [n.s_frac for n in state.nodes].index(0.5)
    assert widths[center_idx] == min(widths)
    assert widths[center_idx] < widths[0]
    assert widths[center_idx] < widths[-1]


# --------------------------------------------------------------------------
# 4. Stenosis region correctly represented, agreeing with the 3-node adapter.
# --------------------------------------------------------------------------


def test_stenosis_region_matches_the_3_node_adapters_own_derivation(severe_result):
    dense_state = dense_vessel_state_from_result(severe_result, idx=0)
    sparse_state = vessel_state_from_result(severe_result, idx=0)

    assert dense_state.stenosis.present == sparse_state.stenosis.present
    assert dense_state.stenosis.severity_pct == sparse_state.stenosis.severity_pct
    assert dense_state.stenosis.s_start_frac == pytest.approx(sparse_state.stenosis.s_start_frac)
    assert dense_state.stenosis.s_end_frac == pytest.approx(sparse_state.stenosis.s_end_frac)


def test_stenosis_region_location_matches_centered_lesion_interval(severe_result):
    state = dense_vessel_state_from_result(severe_result, idx=0)
    scenario = severe_result.scenario
    expected_start, expected_end = centered_lesion_interval_frac(
        scenario.vessel_length_mm, scenario.stenosis_length_mm
    )
    assert state.stenosis.s_start_frac == pytest.approx(expected_start)
    assert state.stenosis.s_end_frac == pytest.approx(expected_end)


# --------------------------------------------------------------------------
# 5. Existing healthy-vessel behavior is preserved.
# --------------------------------------------------------------------------


def test_healthy_vessel_has_no_stenosis_present(healthy_result):
    state = dense_vessel_state_from_result(healthy_result, idx=0)
    assert state.stenosis.present is False
    assert state.stenosis.severity_pct is None
    assert state.stenosis.s_start_frac is None
    assert state.stenosis.s_end_frac is None


def test_healthy_vessel_radius_is_constant_baseline_at_every_node(healthy_result):
    state = dense_vessel_state_from_result(healthy_result, idx=0)
    baseline = healthy_result.scenario.baseline_radius_mm
    assert all(node.radius_mm == pytest.approx(baseline) for node in state.nodes)


# --------------------------------------------------------------------------
# 6. Existing stenosis behavior is preserved (minimum radius at the center).
# --------------------------------------------------------------------------


def test_severe_stenosis_minimum_radius_occurs_at_the_lesion_center(severe_result):
    state = dense_vessel_state_from_result(severe_result, idx=0)
    scenario = severe_result.scenario

    radii = [node.radius_mm for node in state.nodes]
    min_idx = min(range(len(radii)), key=lambda i: radii[i])
    center_idx = [n.s_frac for n in state.nodes].index(0.5)
    assert min_idx == center_idx

    expected_min = scenario.baseline_radius_mm * (1 - scenario.stenosis_percentage / 100)
    assert radii[center_idx] == pytest.approx(expected_min)


def test_radius_equals_baseline_outside_the_lesion(severe_result):
    state = dense_vessel_state_from_result(severe_result, idx=0)
    scenario = severe_result.scenario
    start, end = state.stenosis.s_start_frac, state.stenosis.s_end_frac
    for node in state.nodes:
        if node.s_frac <= start or node.s_frac >= end:
            assert node.radius_mm == pytest.approx(scenario.baseline_radius_mm)


# --------------------------------------------------------------------------
# 7. No unsupported spatial clinical quantities are fabricated.
# --------------------------------------------------------------------------


def test_interior_nodes_carry_no_pressure_or_velocity(severe_result):
    state = dense_vessel_state_from_result(severe_result, idx=0)
    for node in state.nodes[1:-1]:
        assert node.pressure_mmhg is None
        assert node.velocity_m_s is None


def test_endpoints_carry_real_pressure_and_velocity(severe_result):
    idx = 50
    state = dense_vessel_state_from_result(severe_result, idx=idx)
    proximal, distal = state.nodes[0], state.nodes[-1]

    assert proximal.pressure_mmhg == severe_result.pressure[idx]
    assert proximal.velocity_m_s == severe_result.velocity.baseline[idx]

    assert distal.pressure_mmhg == severe_result.scenario.reference_pressure_mmhg
    assert distal.velocity_m_s == severe_result.velocity.baseline[idx]


def test_flow_is_real_and_conserved_across_every_node(severe_result):
    idx = 30
    state = dense_vessel_state_from_result(severe_result, idx=idx)
    flows = {node.flow_ml_s for node in state.nodes}
    assert flows == {severe_result.flow[idx]}


# --------------------------------------------------------------------------
# 8. Deterministic adapter behavior.
# --------------------------------------------------------------------------


def test_dense_vessel_state_is_deterministic_across_repeated_calls(severe_result):
    first = dense_vessel_state_from_result(severe_result, idx=0)
    second = dense_vessel_state_from_result(severe_result, idx=0)
    assert first == second


# --------------------------------------------------------------------------
# Cross-cutting: vessel_id / stent_effectiveness passthrough, simulation time.
# --------------------------------------------------------------------------


def test_vessel_id_and_stent_effectiveness_passthrough(severe_result):
    state = dense_vessel_state_from_result(
        severe_result, idx=0, vessel_id="v-42", stent_effectiveness=0.7
    )
    assert state.vessel_id == "v-42"
    assert state.stent.present is True
    assert state.stent.effectiveness == 0.7
    assert state.stent.s_start_frac is None
    assert state.stent.s_end_frac is None


def test_no_stent_effectiveness_means_stent_absent(severe_result):
    state = dense_vessel_state_from_result(severe_result, idx=0)
    assert state.stent.present is False
    assert state.stent.effectiveness is None


def test_simulation_time_matches_the_source_trajectory_sample(severe_result):
    idx = 77
    state = dense_vessel_state_from_result(severe_result, idx=idx)
    assert state.simulation_time_s == severe_result.time[idx]


def test_works_against_a_custom_continuous_severity_scenario():
    result = simulate(stenosis_percentage=42.0)
    state = dense_vessel_state_from_result(result, idx=0)
    assert state.stenosis.severity_pct == 42.0
    center_idx = [n.s_frac for n in state.nodes].index(0.5)
    expected_min = result.scenario.baseline_radius_mm * (1 - 42.0 / 100)
    assert state.nodes[center_idx].radius_mm == pytest.approx(expected_min)
