"""Tests for simulation/stentguard_sim/vessel_state.py (Core Phase 2A).

Numbered per the Phase 2A brief's own Step 12 checklist:
  1. Healthy vessel state can be represented.
  2. Curved centerline can be represented.
  3. Spatially varying diameter can be represented.
  4. Stenosis metadata can be represented.
  5. Stent metadata can be represented.
  6. Pressure/flow/velocity remain spatially aligned.
  7. Timestamp/simulation time is preserved.
  8. Invalid/inconsistent spatial arrays are rejected where appropriate.
  9. Existing Phase 1 behavior remains unchanged -- verified by the full
     existing test suite passing unmodified, not a test in this file.

Uses the real simulator (``scenarios.simulate``/``simulate_scenario``) to
produce `SimulationResult` fixtures -- never a hand-built fake result.
"""
from __future__ import annotations

import pytest

from simulation.stentguard_sim.scenarios.presets import simulate, simulate_scenario
from simulation.stentguard_sim.vessel_state import (
    PLACEHOLDER_STENOSIS_CENTER_S_FRAC,
    SpatialNode,
    StenosisRegion,
    StentRegion,
    VesselState,
    centered_lesion_interval_frac,
    vessel_state_from_result,
)


@pytest.fixture()
def healthy_result():
    return simulate_scenario("healthy")


@pytest.fixture()
def severe_result():
    return simulate_scenario("severe")


def _node(**overrides):
    defaults = dict(
        s_frac=0.0, x_mm=0.0, y_mm=0.0, radius_mm=2.0,
        pressure_mmhg=90.0, flow_ml_s=3.0, velocity_m_s=0.5,
    )
    defaults.update(overrides)
    return SpatialNode(**defaults)


# --------------------------------------------------------------------------
# 1. Healthy vessel state can be represented.
# --------------------------------------------------------------------------


def test_healthy_vessel_state_from_real_simulation(healthy_result):
    state = vessel_state_from_result(healthy_result, idx=0)
    assert state.stenosis.present is False
    assert state.stenosis.severity_pct is None
    assert len(state.nodes) == 3
    # Healthy: throat radius equals baseline radius exactly (0% stenosis).
    assert state.nodes[1].radius_mm == state.nodes[0].radius_mm


def test_healthy_vessel_state_has_no_stent_by_default(healthy_result):
    state = vessel_state_from_result(healthy_result, idx=0)
    assert state.stent.present is False
    assert state.stent.effectiveness is None


# --------------------------------------------------------------------------
# 2. Curved centerline can be represented.
# --------------------------------------------------------------------------


def test_nodes_support_a_non_straight_curved_centerline():
    """The model imposes no straight-line constraint on x/y -- only
    s_frac ordering/bounds. A future Phase 2B curved centerline is
    representable today, even though nothing currently produces one."""
    nodes = (
        _node(s_frac=0.0, x_mm=0.0, y_mm=0.0),
        _node(s_frac=0.5, x_mm=20.0, y_mm=8.0),  # off the straight line
        _node(s_frac=1.0, x_mm=40.0, y_mm=-3.0),
    )
    state = VesselState(
        scenario_id="curved-demo",
        simulation_time_s=0.0,
        nodes=nodes,
        stenosis=StenosisRegion(present=False),
        stent=StentRegion(present=False),
    )
    ys = [n.y_mm for n in state.nodes]
    assert ys == [0.0, 8.0, -3.0]  # not collinear -- a real curve


def test_transitional_adapter_places_nodes_on_a_placeholder_straight_line(severe_result):
    """Documents today's actual (placeholder) behavior: the adapter
    itself only ever produces a straight line -- curvature is Phase 2B,
    not something this adapter fabricates."""
    state = vessel_state_from_result(severe_result, idx=0)
    assert all(node.y_mm == 0.0 for node in state.nodes)
    assert state.nodes[1].x_mm == pytest.approx(
        severe_result.scenario.vessel_length_mm * PLACEHOLDER_STENOSIS_CENTER_S_FRAC
    )


# --------------------------------------------------------------------------
# 3. Spatially varying diameter can be represented.
# --------------------------------------------------------------------------


def test_severe_stenosis_narrows_at_the_throat_node(severe_result):
    state = vessel_state_from_result(severe_result, idx=0)
    proximal, throat, distal = state.nodes
    assert throat.radius_mm < proximal.radius_mm
    assert throat.radius_mm < distal.radius_mm
    assert proximal.radius_mm == distal.radius_mm  # vessel returns to baseline distally


def test_diameter_profile_matches_the_healthy_to_stenosed_sketch_shape(severe_result):
    """large -> large -> SMALL -> large -> large, in the coarse 3-node
    resolution this transitional adapter actually produces."""
    state = vessel_state_from_result(severe_result, idx=0)
    radii = [node.radius_mm for node in state.nodes]
    assert radii[1] < radii[0] and radii[1] < radii[2]


# --------------------------------------------------------------------------
# 4. Stenosis metadata can be represented.
# --------------------------------------------------------------------------


def test_stenosis_region_present_with_severity(severe_result):
    state = vessel_state_from_result(severe_result, idx=0)
    assert state.stenosis.present is True
    assert state.stenosis.severity_pct == severe_result.scenario.stenosis_percentage


def test_stenosis_region_location_is_derived_from_length_fields_in_phase_2c(severe_result):
    """Core Phase 2C: location fields are now real, deterministic
    spatial bounds derived from the scenario's own vessel/stenosis
    length fields -- no longer left None, and not a clinically
    meaningful location invented out of thin air."""
    state = vessel_state_from_result(severe_result, idx=0)
    scenario = severe_result.scenario
    expected_start, expected_end = centered_lesion_interval_frac(
        scenario.vessel_length_mm, scenario.stenosis_length_mm
    )
    assert state.stenosis.s_start_frac == pytest.approx(expected_start)
    assert state.stenosis.s_end_frac == pytest.approx(expected_end)
    # The throat node still sits at the lesion's center, unchanged from Phase 2A.
    assert state.stenosis.s_start_frac < PLACEHOLDER_STENOSIS_CENTER_S_FRAC < state.stenosis.s_end_frac


def test_stenosis_region_location_stays_none_when_no_stenosis_present(healthy_result):
    state = vessel_state_from_result(healthy_result, idx=0)
    assert state.stenosis.present is False
    assert state.stenosis.s_start_frac is None
    assert state.stenosis.s_end_frac is None


def test_stenosis_region_location_widens_with_a_longer_stenosis_length():
    narrow = vessel_state_from_result(simulate(stenosis_percentage=40.0, stenosis_length_mm=4.0), idx=0)
    wide = vessel_state_from_result(simulate(stenosis_percentage=40.0, stenosis_length_mm=12.0), idx=0)
    narrow_width = narrow.stenosis.s_end_frac - narrow.stenosis.s_start_frac
    wide_width = wide.stenosis.s_end_frac - wide.stenosis.s_start_frac
    assert wide_width > narrow_width


def test_stenosis_region_rejects_severity_without_present():
    with pytest.raises(ValueError, match="severity_pct must be None"):
        StenosisRegion(present=False, severity_pct=50.0)


def test_stenosis_region_requires_severity_when_present():
    with pytest.raises(ValueError, match="severity_pct is required"):
        StenosisRegion(present=True)


# --------------------------------------------------------------------------
# 5. Stent metadata can be represented.
# --------------------------------------------------------------------------


def test_stent_region_present_with_effectiveness_via_adapter(severe_result):
    state = vessel_state_from_result(severe_result, idx=0, stent_effectiveness=0.85)
    assert state.stent.present is True
    assert state.stent.effectiveness == 0.85


def test_stent_region_is_reduced_order_only_no_geometry_fields_required():
    stent = StentRegion(present=True, effectiveness=0.6)
    assert stent.s_start_frac is None
    assert stent.s_end_frac is None


def test_stent_region_rejects_effectiveness_out_of_bounds():
    with pytest.raises(ValueError, match="effectiveness must satisfy"):
        StentRegion(present=True, effectiveness=1.5)


def test_stent_region_requires_effectiveness_when_present():
    with pytest.raises(ValueError, match="effectiveness is required"):
        StentRegion(present=True)


# --------------------------------------------------------------------------
# 6. Pressure/flow/velocity remain spatially aligned (per-node, not
#    parallel arrays -- alignment is structural, verified against the
#    real source values every node's data was copied from).
# --------------------------------------------------------------------------


def test_node_values_trace_back_to_the_real_simulation_result(severe_result):
    idx = 50
    state = vessel_state_from_result(severe_result, idx=idx)
    proximal, throat, distal = state.nodes

    assert proximal.pressure_mmhg == severe_result.pressure[idx]
    assert proximal.flow_ml_s == severe_result.flow[idx]
    assert proximal.velocity_m_s == severe_result.velocity.baseline[idx]

    assert throat.pressure_mmhg is None  # honestly unattributable in Phase 2A -- see module docstring
    assert throat.flow_ml_s == severe_result.flow[idx]
    assert throat.velocity_m_s == severe_result.velocity.stenosis[idx]

    assert distal.pressure_mmhg == severe_result.scenario.reference_pressure_mmhg
    assert distal.flow_ml_s == severe_result.flow[idx]
    assert distal.velocity_m_s == severe_result.velocity.baseline[idx]


def test_flow_is_conserved_across_all_nodes(severe_result):
    """Matches the existing 0D model's own conservation-of-flow
    guarantee (FlowReading.distal == proximal) -- not a new claim."""
    state = vessel_state_from_result(severe_result, idx=10)
    flows = {node.flow_ml_s for node in state.nodes}
    assert len(flows) == 1


# --------------------------------------------------------------------------
# 7. Timestamp / simulation time is preserved.
# --------------------------------------------------------------------------


def test_simulation_time_matches_the_source_trajectory_sample(severe_result):
    idx = 123
    state = vessel_state_from_result(severe_result, idx=idx)
    assert state.simulation_time_s == severe_result.time[idx]


def test_simulation_time_advances_across_different_indices(severe_result):
    early = vessel_state_from_result(severe_result, idx=0)
    later = vessel_state_from_result(severe_result, idx=200)
    assert later.simulation_time_s > early.simulation_time_s


# --------------------------------------------------------------------------
# 8. Invalid/inconsistent spatial data is rejected.
# --------------------------------------------------------------------------


def test_rejects_empty_node_list():
    with pytest.raises(ValueError, match="at least 2 spatial samples"):
        VesselState(
            scenario_id="bad", simulation_time_s=0.0, nodes=(),
            stenosis=StenosisRegion(present=False), stent=StentRegion(present=False),
        )


def test_rejects_a_single_node():
    with pytest.raises(ValueError, match="at least 2 spatial samples"):
        VesselState(
            scenario_id="bad", simulation_time_s=0.0, nodes=(_node(s_frac=0.0),),
            stenosis=StenosisRegion(present=False), stent=StentRegion(present=False),
        )


def test_rejects_nodes_not_starting_at_zero():
    nodes = (_node(s_frac=0.1), _node(s_frac=1.0))
    with pytest.raises(ValueError, match="first node must be at s_frac == 0.0"):
        VesselState(
            scenario_id="bad", simulation_time_s=0.0, nodes=nodes,
            stenosis=StenosisRegion(present=False), stent=StentRegion(present=False),
        )


def test_rejects_nodes_not_ending_at_one():
    nodes = (_node(s_frac=0.0), _node(s_frac=0.9))
    with pytest.raises(ValueError, match="last node must be at s_frac == 1.0"):
        VesselState(
            scenario_id="bad", simulation_time_s=0.0, nodes=nodes,
            stenosis=StenosisRegion(present=False), stent=StentRegion(present=False),
        )


def test_rejects_out_of_order_nodes():
    nodes = (_node(s_frac=0.0), _node(s_frac=0.8), _node(s_frac=0.3), _node(s_frac=1.0))
    with pytest.raises(ValueError, match="non-decreasing s_frac"):
        VesselState(
            scenario_id="bad", simulation_time_s=0.0, nodes=nodes,
            stenosis=StenosisRegion(present=False), stent=StentRegion(present=False),
        )


def test_rejects_negative_simulation_time():
    nodes = (_node(s_frac=0.0), _node(s_frac=1.0))
    with pytest.raises(ValueError, match="simulation_time_s must be >= 0"):
        VesselState(
            scenario_id="bad", simulation_time_s=-1.0, nodes=nodes,
            stenosis=StenosisRegion(present=False), stent=StentRegion(present=False),
        )


def test_spatial_node_rejects_s_frac_out_of_bounds():
    with pytest.raises(ValueError, match="s_frac must satisfy"):
        _node(s_frac=1.5)


def test_spatial_node_rejects_non_positive_radius():
    with pytest.raises(ValueError, match="radius_mm must be > 0"):
        _node(radius_mm=0.0)


def test_adapter_rejects_out_of_range_index(severe_result):
    with pytest.raises(ValueError, match="out of range"):
        vessel_state_from_result(severe_result, idx=len(severe_result.time))


def test_adapter_rejects_negative_index(severe_result):
    with pytest.raises(ValueError, match="out of range"):
        vessel_state_from_result(severe_result, idx=-1)


# --------------------------------------------------------------------------
# Cross-cutting: model_version, vessel_id, custom scenarios via simulate().
# --------------------------------------------------------------------------


def test_model_version_is_distinct_from_the_0d_engines_own_version(severe_result):
    from simulation.stentguard_sim.results import MODEL_VERSION as ENGINE_MODEL_VERSION
    from simulation.stentguard_sim.vessel_state import MODEL_VERSION as VESSEL_STATE_MODEL_VERSION

    state = vessel_state_from_result(severe_result, idx=0)
    assert state.model_version == VESSEL_STATE_MODEL_VERSION
    assert VESSEL_STATE_MODEL_VERSION != ENGINE_MODEL_VERSION


def test_vessel_id_defaults_to_none_and_is_passthrough_when_given(severe_result):
    assert vessel_state_from_result(severe_result, idx=0).vessel_id is None
    state = vessel_state_from_result(severe_result, idx=0, vessel_id="v-123")
    assert state.vessel_id == "v-123"


def test_works_against_a_custom_continuous_severity_scenario():
    result = simulate(stenosis_percentage=42.0)
    state = vessel_state_from_result(result, idx=0)
    assert state.stenosis.severity_pct == 42.0


# --------------------------------------------------------------------------
# centered_lesion_interval_frac (Core Phase 2C location derivation).
# --------------------------------------------------------------------------


def test_centered_lesion_interval_is_symmetric_around_the_default_center():
    start, end = centered_lesion_interval_frac(vessel_length_mm=40.0, stenosis_length_mm=8.0)
    assert start == pytest.approx(0.4)
    assert end == pytest.approx(0.6)
    assert (start + end) / 2 == pytest.approx(PLACEHOLDER_STENOSIS_CENTER_S_FRAC)


def test_centered_lesion_interval_clamps_to_the_full_vessel_span():
    start, end = centered_lesion_interval_frac(vessel_length_mm=40.0, stenosis_length_mm=40.0)
    assert start == pytest.approx(0.0)
    assert end == pytest.approx(1.0)


def test_centered_lesion_interval_rejects_non_positive_vessel_length():
    with pytest.raises(ValueError, match="vessel_length_mm must be > 0"):
        centered_lesion_interval_frac(vessel_length_mm=0.0, stenosis_length_mm=6.0)


def test_centered_lesion_interval_rejects_non_positive_stenosis_length():
    with pytest.raises(ValueError, match="stenosis_length_mm must be > 0"):
        centered_lesion_interval_frac(vessel_length_mm=40.0, stenosis_length_mm=0.0)
