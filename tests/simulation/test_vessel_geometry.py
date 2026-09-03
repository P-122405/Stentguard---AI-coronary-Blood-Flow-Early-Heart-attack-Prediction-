"""Tests for simulation/stentguard_sim/vessel_geometry.py (Core Phase 2B).

Numbered per the Phase 2B brief's own Step 13 checklist:
  1. Straight centerline produces valid boundaries.
  2. Curved centerline produces curved boundaries.
  3. Constant radius produces approximately constant vessel width.
  4. Variable radius produces variable vessel width.
  5. Localized narrow radius produces localized narrowing.
  6. Boundary points remain paired with centerline samples.
  7. s positions remain ordered.
  8. Invalid radius values are rejected.
  9. Radius/profile length mismatch is rejected.
  10. Coincident centerline points are handled/rejected deterministically.
  11. Geometry generation is deterministic.
  12. Existing Phase 2A tests still pass -- verified via the full suite,
      not a test in this file.
  13. Existing Phase 1/MVP tests still pass -- verified via the full
      suite, not a test in this file.
Plus the additional Step 9 edge cases (minimum samples, sharp
curvature, very small radius) and integration with a real, simulation-
derived VesselState (Phase 2A's own `vessel_state_from_result`).
"""
from __future__ import annotations

import math

import pytest

from simulation.stentguard_sim.scenarios.presets import simulate_scenario
from simulation.stentguard_sim.vessel_geometry import (
    Point2D,
    VesselGeometry,
    build_vessel_geometry,
    build_vessel_geometry_from_state,
    generate_default_centerline,
    radius_at,
    with_radius_profile,
)
from simulation.stentguard_sim.vessel_state import SpatialNode, vessel_state_from_result


def _distance(a: Point2D, b: Point2D) -> float:
    return math.hypot(a.x_mm - b.x_mm, a.y_mm - b.y_mm)


def _width_at(geometry: VesselGeometry, i: int) -> float:
    return _distance(geometry.upper_boundary[i], geometry.lower_boundary[i])


def _node(**overrides):
    defaults = dict(
        s_frac=0.0, x_mm=0.0, y_mm=0.0, radius_mm=2.0,
        pressure_mmhg=None, flow_ml_s=None, velocity_m_s=None,
    )
    defaults.update(overrides)
    return SpatialNode(**defaults)


# --------------------------------------------------------------------------
# 1. Straight centerline produces valid boundaries.
# --------------------------------------------------------------------------


def test_straight_centerline_produces_valid_boundaries():
    nodes = generate_default_centerline(10, vessel_length_mm=40.0, baseline_radius_mm=2.0, lateral_amplitude_mm=0.0)
    assert all(n.y_mm == 0.0 for n in nodes)  # confirms this really is the straight special case

    geometry = build_vessel_geometry(nodes)
    # A straight, horizontal centerline offsets purely vertically.
    for i, node in enumerate(nodes):
        assert geometry.upper_boundary[i].x_mm == pytest.approx(node.x_mm)
        assert geometry.upper_boundary[i].y_mm == pytest.approx(node.radius_mm)
        assert geometry.lower_boundary[i].y_mm == pytest.approx(-node.radius_mm)


# --------------------------------------------------------------------------
# 2. Curved centerline produces curved boundaries.
# --------------------------------------------------------------------------


def test_curved_centerline_produces_a_non_straight_upper_boundary():
    nodes = generate_default_centerline(30, vessel_length_mm=40.0, baseline_radius_mm=2.0)
    geometry = build_vessel_geometry(nodes)

    ys = [p.y_mm for p in geometry.upper_boundary]
    # Not collinear: a straight line's y-values would be an exact
    # linear function of index; a real sinusoidal curve's are not.
    first, last = ys[0], ys[-1]
    linear_interp = [first + (last - first) * i / (len(ys) - 1) for i in range(len(ys))]
    assert any(abs(y - li) > 0.1 for y, li in zip(ys, linear_interp))


def test_curved_centerline_geometry_matches_the_organic_not_two_lines_intent():
    """The MVP's own two-parallel-lines shape is exactly a straight
    centerline with constant radius -- confirm the curved default is
    geometrically distinct from that degenerate case."""
    straight = build_vessel_geometry(
        generate_default_centerline(20, 40.0, 2.0, lateral_amplitude_mm=0.0)
    )
    curved = build_vessel_geometry(generate_default_centerline(20, 40.0, 2.0))
    assert straight.upper_boundary != curved.upper_boundary


# --------------------------------------------------------------------------
# 3. Constant radius produces approximately constant vessel width.
# --------------------------------------------------------------------------


def test_constant_radius_gives_approximately_constant_width():
    nodes = generate_default_centerline(20, 40.0, 2.0)  # constant baseline_radius_mm=2.0 everywhere
    geometry = build_vessel_geometry(nodes)
    widths = [_width_at(geometry, i) for i in range(len(nodes))]
    assert all(w == pytest.approx(4.0, abs=1e-6) for w in widths)


# --------------------------------------------------------------------------
# 4. Variable radius produces variable vessel width.
# --------------------------------------------------------------------------


def test_variable_radius_gives_variable_width():
    nodes = generate_default_centerline(7, 40.0, 2.0)
    nodes = with_radius_profile(nodes, [2.0, 2.0, 1.9, 1.5, 1.9, 2.0, 2.0])
    geometry = build_vessel_geometry(nodes)
    widths = [_width_at(geometry, i) for i in range(len(nodes))]
    assert len(set(round(w, 6) for w in widths)) > 1  # genuinely not all equal


# --------------------------------------------------------------------------
# 5. Localized narrow radius produces localized narrowing.
# --------------------------------------------------------------------------


def test_localized_narrowing_is_narrowest_at_the_lesion_center():
    nodes = generate_default_centerline(7, 40.0, 2.0, lateral_amplitude_mm=0.0)
    nodes = with_radius_profile(nodes, [2.0, 2.0, 1.8, 1.5, 1.8, 2.0, 2.0])
    geometry = build_vessel_geometry(nodes)
    widths = [_width_at(geometry, i) for i in range(len(nodes))]

    center = 3
    assert widths[center] < widths[0]
    assert widths[center] < widths[-1]
    assert widths[center] == pytest.approx(3.0, abs=1e-6)  # 2 * 1.5


def test_vessel_recovers_to_baseline_width_after_the_lesion():
    nodes = generate_default_centerline(7, 40.0, 2.0, lateral_amplitude_mm=0.0)
    nodes = with_radius_profile(nodes, [2.0, 2.0, 1.8, 1.5, 1.8, 2.0, 2.0])
    geometry = build_vessel_geometry(nodes)
    assert _width_at(geometry, 0) == pytest.approx(_width_at(geometry, -1), abs=1e-6)


# --------------------------------------------------------------------------
# 6. Boundary points remain paired with centerline samples.
# --------------------------------------------------------------------------


def test_boundary_arrays_are_the_same_length_as_nodes():
    nodes = generate_default_centerline(15, 40.0, 2.0)
    geometry = build_vessel_geometry(nodes)
    assert len(geometry.nodes) == len(nodes)
    assert len(geometry.upper_boundary) == len(nodes)
    assert len(geometry.lower_boundary) == len(nodes)


def test_boundary_distance_from_centerline_approximately_equals_radius():
    nodes = generate_default_centerline(20, 40.0, 2.5)
    geometry = build_vessel_geometry(nodes)
    for i, node in enumerate(nodes):
        center = Point2D(node.x_mm, node.y_mm)
        assert _distance(center, geometry.upper_boundary[i]) == pytest.approx(node.radius_mm, rel=1e-6)
        assert _distance(center, geometry.lower_boundary[i]) == pytest.approx(node.radius_mm, rel=1e-6)


def test_upper_and_lower_boundaries_are_symmetric_around_the_centerline():
    nodes = generate_default_centerline(20, 40.0, 2.0)
    geometry = build_vessel_geometry(nodes)
    for i, node in enumerate(nodes):
        midpoint_x = (geometry.upper_boundary[i].x_mm + geometry.lower_boundary[i].x_mm) / 2
        midpoint_y = (geometry.upper_boundary[i].y_mm + geometry.lower_boundary[i].y_mm) / 2
        assert midpoint_x == pytest.approx(node.x_mm, abs=1e-9)
        assert midpoint_y == pytest.approx(node.y_mm, abs=1e-9)


# --------------------------------------------------------------------------
# 7. s positions remain ordered.
# --------------------------------------------------------------------------


def test_s_fracs_stay_non_decreasing_through_geometry_nodes():
    nodes = generate_default_centerline(25, 40.0, 2.0)
    geometry = build_vessel_geometry(nodes)
    s_fracs = [n.s_frac for n in geometry.nodes]
    assert s_fracs == sorted(s_fracs)


def test_build_vessel_geometry_rejects_out_of_order_s_frac():
    nodes = (_node(s_frac=0.0, x_mm=0.0), _node(s_frac=0.8, x_mm=8.0), _node(s_frac=0.3, x_mm=3.0), _node(s_frac=1.0, x_mm=10.0))
    with pytest.raises(ValueError, match="non-decreasing s_frac"):
        build_vessel_geometry(nodes)


# --------------------------------------------------------------------------
# 8. Invalid radius values are rejected.
# --------------------------------------------------------------------------


def test_zero_radius_is_rejected_at_node_construction():
    with pytest.raises(ValueError, match="radius_mm must be > 0"):
        _node(radius_mm=0.0)


def test_negative_radius_is_rejected_at_node_construction():
    with pytest.raises(ValueError, match="radius_mm must be > 0"):
        _node(radius_mm=-1.0)


def test_with_radius_profile_rejects_a_non_positive_value():
    nodes = generate_default_centerline(3, 40.0, 2.0)
    with pytest.raises(ValueError, match="radius_mm must be > 0"):
        with_radius_profile(nodes, [2.0, 0.0, 2.0])


# --------------------------------------------------------------------------
# 9. Radius/profile length mismatch is rejected.
# --------------------------------------------------------------------------


def test_with_radius_profile_rejects_a_length_mismatch():
    nodes = generate_default_centerline(5, 40.0, 2.0)
    with pytest.raises(ValueError, match="must match nodes length"):
        with_radius_profile(nodes, [2.0, 2.0, 1.5])


# --------------------------------------------------------------------------
# 10. Coincident centerline points are handled/rejected deterministically.
# --------------------------------------------------------------------------


def test_coincident_adjacent_points_are_rejected():
    nodes = (_node(s_frac=0.0, x_mm=0.0, y_mm=0.0), _node(s_frac=0.5, x_mm=0.0, y_mm=0.0), _node(s_frac=1.0, x_mm=10.0, y_mm=0.0))
    with pytest.raises(ValueError, match="must not be coincident"):
        build_vessel_geometry(nodes)


def test_coincident_rejection_is_deterministic_across_repeated_calls():
    nodes = (_node(s_frac=0.0, x_mm=5.0, y_mm=5.0), _node(s_frac=1.0, x_mm=5.0, y_mm=5.0))
    for _ in range(3):
        with pytest.raises(ValueError, match="must not be coincident"):
            build_vessel_geometry(nodes)


# --------------------------------------------------------------------------
# 11. Geometry generation is deterministic.
# --------------------------------------------------------------------------


def test_generation_is_deterministic_across_repeated_calls():
    a = generate_default_centerline(17, 40.0, 2.0)
    b = generate_default_centerline(17, 40.0, 2.0)
    assert a == b


def test_boundary_generation_is_deterministic_across_repeated_calls():
    nodes = generate_default_centerline(17, 40.0, 2.0)
    first = build_vessel_geometry(nodes)
    second = build_vessel_geometry(nodes)
    assert first == second


# --------------------------------------------------------------------------
# Additional Step 9 edge cases.
# --------------------------------------------------------------------------


def test_minimum_valid_sample_count_of_two_works():
    nodes = generate_default_centerline(2, 40.0, 2.0)
    geometry = build_vessel_geometry(nodes)
    assert len(geometry.nodes) == 2


def test_generate_default_centerline_rejects_fewer_than_two_samples():
    with pytest.raises(ValueError, match="n_samples must be >= 2"):
        generate_default_centerline(1, 40.0, 2.0)


def test_build_vessel_geometry_rejects_a_single_node():
    with pytest.raises(ValueError, match="at least 2 nodes"):
        build_vessel_geometry((_node(s_frac=0.0),))


def test_build_vessel_geometry_rejects_zero_nodes():
    with pytest.raises(ValueError, match="at least 2 nodes"):
        build_vessel_geometry(())


def test_very_sharp_curvature_still_produces_finite_valid_boundaries():
    nodes = generate_default_centerline(
        40, vessel_length_mm=40.0, baseline_radius_mm=2.0,
        lateral_amplitude_mm=15.0, undulation_cycles=3.0,
    )
    geometry = build_vessel_geometry(nodes)
    for i, node in enumerate(nodes):
        assert math.isfinite(geometry.upper_boundary[i].x_mm)
        assert math.isfinite(geometry.upper_boundary[i].y_mm)
        # distance-from-centerline invariant must still hold under sharp curvature
        center = Point2D(node.x_mm, node.y_mm)
        assert _distance(center, geometry.upper_boundary[i]) == pytest.approx(node.radius_mm, rel=1e-6)


def test_very_small_radius_does_not_crash_and_stays_offset_correctly():
    nodes = generate_default_centerline(10, 40.0, baseline_radius_mm=0.001)
    geometry = build_vessel_geometry(nodes)
    for i, node in enumerate(nodes):
        assert _width_at(geometry, i) == pytest.approx(0.002, abs=1e-9)


# --------------------------------------------------------------------------
# radius_at (Step 7 interpolation).
# --------------------------------------------------------------------------


def test_radius_at_matches_a_sampled_node_exactly():
    nodes = generate_default_centerline(5, 40.0, 2.0)
    nodes = with_radius_profile(nodes, [2.0, 1.8, 1.5, 1.8, 2.0])
    assert radius_at(nodes, 0.5) == pytest.approx(1.5)


def test_radius_at_interpolates_linearly_between_samples():
    nodes = generate_default_centerline(3, 40.0, 2.0)  # s = 0.0, 0.5, 1.0
    nodes = with_radius_profile(nodes, [2.0, 1.0, 2.0])
    assert radius_at(nodes, 0.25) == pytest.approx(1.5)  # midway between 2.0 and 1.0


def test_radius_at_clamps_outside_the_sampled_span():
    nodes = generate_default_centerline(5, 40.0, 2.0)
    nodes = with_radius_profile(nodes, [1.9, 1.8, 1.5, 1.8, 1.9])
    assert radius_at(nodes, -0.5) == pytest.approx(1.9)
    assert radius_at(nodes, 1.5) == pytest.approx(1.9)


# --------------------------------------------------------------------------
# Integration with the real Phase 2A VesselState.
# --------------------------------------------------------------------------


def test_build_vessel_geometry_from_state_uses_a_real_simulation_derived_state():
    result = simulate_scenario("severe")
    state = vessel_state_from_result(result, idx=0)
    geometry = build_vessel_geometry_from_state(state)

    assert geometry.nodes == state.nodes  # geometry never duplicates VesselState's own nodes
    assert len(geometry.upper_boundary) == 3  # matches the 2A adapter's 3-node (proximal/throat/distal) output
    # The throat node (index 1) is the narrowed one in a real severe-stenosis result.
    assert _width_at(geometry, 1) < _width_at(geometry, 0)
    assert _width_at(geometry, 1) < _width_at(geometry, 2)


def test_vessel_state_module_is_completely_unmodified_by_phase_2b():
    """vessel_geometry.py must be the only new file touching this
    concern -- vessel_state.VesselState itself gains no geometry field
    (Step 11's own architectural decision, documented in
    build_vessel_geometry_from_state's docstring)."""
    from simulation.stentguard_sim.vessel_state import VesselState

    field_names = {f for f in VesselState.__dataclass_fields__}
    assert "geometry" not in field_names
    assert field_names == {
        "scenario_id", "simulation_time_s", "nodes", "stenosis", "stent", "model_version", "vessel_id",
    }
