"""Tests for simulation/stentguard_sim/stenosis_profile.py (Core Phase 2C).

Numbered per the Phase 2C brief's own Test Requirements checklist:
  1. Zero stenosis.
  2. Mild stenosis.
  3. Moderate/severe stenosis.
  4. Location.
  5. Outside lesion.
  6. Boundary continuity.
  7. Center minimum.
  8. Symmetry.
  9. Invalid severity.
  10. Invalid location.
  11. Invalid interval.
  12. Invalid node s_frac.
  13. Geometry integration.
  14. Zero-stenosis geometry.
  15. Existing Phase 2A/2B behavior -- verified by the full existing
      test suite passing unmodified, not a test in this file.
"""
from __future__ import annotations

import pytest

from simulation.stentguard_sim.stenosis_profile import stenosis_radius_profile
from simulation.stentguard_sim.vessel_geometry import (
    build_vessel_geometry,
    generate_default_centerline,
    with_radius_profile,
)

BASELINE_RADIUS_MM = 2.0


def _linspace(n: int) -> list[float]:
    return [i / (n - 1) for i in range(n)]


# --------------------------------------------------------------------------
# 1. Zero stenosis.
# --------------------------------------------------------------------------


def test_zero_severity_returns_baseline_radius_everywhere():
    node_s_fracs = _linspace(9)
    profile = stenosis_radius_profile(BASELINE_RADIUS_MM, 0.0, 0.4, 0.6, node_s_fracs)
    assert all(r == pytest.approx(BASELINE_RADIUS_MM) for r in profile)


# --------------------------------------------------------------------------
# 2. Mild stenosis.
# --------------------------------------------------------------------------


def test_mild_stenosis_minimum_matches_expected_relationship():
    node_s_fracs = [0.0, 0.5, 1.0]
    profile = stenosis_radius_profile(BASELINE_RADIUS_MM, 25.0, 0.0, 1.0, node_s_fracs)
    expected_min = BASELINE_RADIUS_MM * (1 - 25.0 / 100)
    assert profile[1] == pytest.approx(expected_min)


# --------------------------------------------------------------------------
# 3. Moderate/severe stenosis.
# --------------------------------------------------------------------------


@pytest.mark.parametrize("severity_pct", [55.0, 80.0, 99.0])
def test_moderate_and_severe_stenosis_minimum_matches_expected_relationship(severity_pct):
    node_s_fracs = [0.0, 0.5, 1.0]
    profile = stenosis_radius_profile(BASELINE_RADIUS_MM, severity_pct, 0.0, 1.0, node_s_fracs)
    expected_min = BASELINE_RADIUS_MM * (1 - severity_pct / 100)
    assert profile[1] == pytest.approx(expected_min)


# --------------------------------------------------------------------------
# 4. Location.
# --------------------------------------------------------------------------


def test_changing_lesion_location_moves_the_minimum_radius_region():
    node_s_fracs = _linspace(21)

    left_profile = stenosis_radius_profile(BASELINE_RADIUS_MM, 60.0, 0.1, 0.3, node_s_fracs)
    right_profile = stenosis_radius_profile(BASELINE_RADIUS_MM, 60.0, 0.7, 0.9, node_s_fracs)

    left_min_idx = min(range(len(node_s_fracs)), key=lambda i: left_profile[i])
    right_min_idx = min(range(len(node_s_fracs)), key=lambda i: right_profile[i])

    assert node_s_fracs[left_min_idx] == pytest.approx(0.2, abs=0.05)
    assert node_s_fracs[right_min_idx] == pytest.approx(0.8, abs=0.05)
    assert left_min_idx != right_min_idx


# --------------------------------------------------------------------------
# 5. Outside lesion.
# --------------------------------------------------------------------------


def test_radius_equals_baseline_before_start_and_after_end():
    node_s_fracs = [0.0, 0.1, 0.2, 0.35, 0.5, 0.65, 0.8, 0.9, 1.0]
    profile = stenosis_radius_profile(BASELINE_RADIUS_MM, 70.0, 0.35, 0.65, node_s_fracs)
    for s, r in zip(node_s_fracs, profile):
        if s <= 0.35 or s >= 0.65:
            assert r == pytest.approx(BASELINE_RADIUS_MM)


# --------------------------------------------------------------------------
# 6. Boundary continuity.
# --------------------------------------------------------------------------


def test_radius_equals_baseline_exactly_at_lesion_boundaries():
    profile = stenosis_radius_profile(BASELINE_RADIUS_MM, 70.0, 0.35, 0.65, [0.35, 0.65])
    assert profile[0] == pytest.approx(BASELINE_RADIUS_MM)
    assert profile[1] == pytest.approx(BASELINE_RADIUS_MM)


def test_radius_approaches_baseline_smoothly_near_the_boundaries():
    epsilon = 1e-4
    profile = stenosis_radius_profile(
        BASELINE_RADIUS_MM, 70.0, 0.35, 0.65, [0.35, 0.35 + epsilon, 0.65 - epsilon, 0.65]
    )
    assert profile[0] == pytest.approx(BASELINE_RADIUS_MM)
    assert profile[1] == pytest.approx(BASELINE_RADIUS_MM, abs=1e-3)
    assert profile[2] == pytest.approx(BASELINE_RADIUS_MM, abs=1e-3)
    assert profile[3] == pytest.approx(BASELINE_RADIUS_MM)


# --------------------------------------------------------------------------
# 7. Center minimum.
# --------------------------------------------------------------------------


def test_center_of_lesion_has_the_smallest_radius():
    node_s_fracs = _linspace(41)
    profile = stenosis_radius_profile(BASELINE_RADIUS_MM, 70.0, 0.3, 0.7, node_s_fracs)
    min_idx = min(range(len(node_s_fracs)), key=lambda i: profile[i])
    assert node_s_fracs[min_idx] == pytest.approx(0.5, abs=0.05)
    assert profile[min_idx] == pytest.approx(min(profile))


# --------------------------------------------------------------------------
# 8. Symmetry.
# --------------------------------------------------------------------------


def test_symmetric_lesion_produces_a_symmetric_profile():
    node_s_fracs = _linspace(21)
    profile = stenosis_radius_profile(BASELINE_RADIUS_MM, 70.0, 0.3, 0.7, node_s_fracs)
    reversed_profile = tuple(reversed(profile))
    for a, b in zip(profile, reversed_profile):
        assert a == pytest.approx(b)


# --------------------------------------------------------------------------
# 9. Invalid severity.
# --------------------------------------------------------------------------


def test_rejects_negative_severity():
    with pytest.raises(ValueError, match="severity_pct must satisfy"):
        stenosis_radius_profile(BASELINE_RADIUS_MM, -1.0, 0.3, 0.7, [0.5])


def test_rejects_severity_of_100_or_more():
    with pytest.raises(ValueError, match="severity_pct must satisfy"):
        stenosis_radius_profile(BASELINE_RADIUS_MM, 100.0, 0.3, 0.7, [0.5])


# --------------------------------------------------------------------------
# 10. Invalid location.
# --------------------------------------------------------------------------


def test_rejects_s_start_frac_below_zero():
    with pytest.raises(ValueError, match="s_start_frac must satisfy"):
        stenosis_radius_profile(BASELINE_RADIUS_MM, 50.0, -0.1, 0.7, [0.5])


def test_rejects_s_end_frac_above_one():
    with pytest.raises(ValueError, match="s_end_frac must satisfy"):
        stenosis_radius_profile(BASELINE_RADIUS_MM, 50.0, 0.3, 1.1, [0.5])


# --------------------------------------------------------------------------
# 11. Invalid interval.
# --------------------------------------------------------------------------


def test_rejects_s_start_frac_equal_to_s_end_frac():
    with pytest.raises(ValueError, match="s_start_frac must be < s_end_frac"):
        stenosis_radius_profile(BASELINE_RADIUS_MM, 50.0, 0.5, 0.5, [0.5])


def test_rejects_s_start_frac_greater_than_s_end_frac():
    with pytest.raises(ValueError, match="s_start_frac must be < s_end_frac"):
        stenosis_radius_profile(BASELINE_RADIUS_MM, 50.0, 0.7, 0.3, [0.5])


# --------------------------------------------------------------------------
# 12. Invalid node s_frac.
# --------------------------------------------------------------------------


def test_rejects_a_node_s_frac_below_zero():
    with pytest.raises(ValueError, match="node_s_fracs value must satisfy"):
        stenosis_radius_profile(BASELINE_RADIUS_MM, 50.0, 0.3, 0.7, [0.0, -0.01, 1.0])


def test_rejects_a_node_s_frac_above_one():
    with pytest.raises(ValueError, match="node_s_fracs value must satisfy"):
        stenosis_radius_profile(BASELINE_RADIUS_MM, 50.0, 0.3, 0.7, [0.0, 1.01, 1.0])


def test_rejects_non_positive_baseline_radius():
    with pytest.raises(ValueError, match="baseline_radius_mm must be > 0"):
        stenosis_radius_profile(0.0, 50.0, 0.3, 0.7, [0.5])


# --------------------------------------------------------------------------
# 13. Geometry integration.
# --------------------------------------------------------------------------


def test_geometry_boundary_separation_is_smallest_at_the_stenosis_center():
    centerline = generate_default_centerline(41, vessel_length_mm=40.0, baseline_radius_mm=BASELINE_RADIUS_MM)
    node_s_fracs = [node.s_frac for node in centerline]
    radii = stenosis_radius_profile(BASELINE_RADIUS_MM, 70.0, 0.3, 0.7, node_s_fracs)
    narrowed = with_radius_profile(centerline, radii)
    geometry = build_vessel_geometry(narrowed)

    def _width(i: int) -> float:
        u, l = geometry.upper_boundary[i], geometry.lower_boundary[i]
        return ((u.x_mm - l.x_mm) ** 2 + (u.y_mm - l.y_mm) ** 2) ** 0.5

    widths = [_width(i) for i in range(len(narrowed))]
    min_idx = min(range(len(widths)), key=lambda i: widths[i])
    assert node_s_fracs[min_idx] == pytest.approx(0.5, abs=0.05)
    assert widths[min_idx] == min(widths)
    assert widths[min_idx] < widths[0]
    assert widths[min_idx] < widths[-1]


# --------------------------------------------------------------------------
# 14. Zero-stenosis geometry.
# --------------------------------------------------------------------------


def test_zero_stenosis_geometry_is_identical_to_baseline_geometry():
    centerline = generate_default_centerline(15, vessel_length_mm=40.0, baseline_radius_mm=BASELINE_RADIUS_MM)
    node_s_fracs = [node.s_frac for node in centerline]

    baseline_geometry = build_vessel_geometry(centerline)

    radii = stenosis_radius_profile(BASELINE_RADIUS_MM, 0.0, 0.3, 0.7, node_s_fracs)
    narrowed = with_radius_profile(centerline, radii)
    zero_stenosis_geometry = build_vessel_geometry(narrowed)

    assert zero_stenosis_geometry.upper_boundary == baseline_geometry.upper_boundary
    assert zero_stenosis_geometry.lower_boundary == baseline_geometry.lower_boundary
