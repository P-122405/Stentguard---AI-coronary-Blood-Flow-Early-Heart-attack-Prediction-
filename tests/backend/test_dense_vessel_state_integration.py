"""Tests for backend/app/services/simulation_session.py's Core Phase 2E
integration seam: ``dense_vessel_state_for_session``.

Deliberately targets ``simulation_session.py`` directly, never
``simulation_stream.py`` -- the latter unconditionally imports
``backend.app.services.inference``, which requires ``sklearn`` and is
not installed in every environment this suite runs in (the same
pre-existing gap already documented in the Phase 2C/2D checkpoint
reports). Using a real ``SimulationSessionStore``/``ScenarioConfig``
(via the real Step 6A scenario registry) proves the seam works against
an actual backend session, not just a bare ``SimulationResult`` from
``simulate_scenario()``.

Checklist:
  1. A real SimulationResult (via a real backend session) can produce
     a dense VesselState through the Phase 2E integration seam.
  2. The result is the canonical VesselState type.
  3. Dense node count / default sampling is correct.
  4. Existing stenosis geometry is preserved.
  5. Existing healthy-vessel behavior is preserved.
  6. No fabricated interior pressure/velocity values appear.
  7-9. StreamFrame/GeometrySummary/stream behavior remain unchanged
     -- verified by inspection (no import of either symbol from this
     seam), not re-tested here (that's simulation_stream.py's own
     test file's job, subject to the sklearn environment gap above).
  10. Repeated conversion is deterministic.
  11. Existing Phase 2A/2B/2C/2D tests continue passing -- verified by
      the full existing suite, not a test in this file.
"""
from __future__ import annotations

import pytest

from backend.app.services.scenario_registry import get_scenario_registry, reset_scenario_registry_cache
from backend.app.services.simulation_session import (
    SimulationSessionStore,
    dense_vessel_state_for_session,
    reset_session_store,
)
from simulation.stentguard_sim.dense_vessel_state import DEFAULT_DENSE_NODE_COUNT, dense_vessel_state_from_result
from simulation.stentguard_sim.vessel_state import VesselState


@pytest.fixture(autouse=True)
def _clear_caches():
    reset_scenario_registry_cache()
    reset_session_store()
    yield
    reset_scenario_registry_cache()
    reset_session_store()


@pytest.fixture()
def store() -> SimulationSessionStore:
    return SimulationSessionStore()


@pytest.fixture()
def severe_session(store):
    return store.start(get_scenario_registry()["severe"])


@pytest.fixture()
def healthy_session(store):
    return store.start(get_scenario_registry()["healthy"])


# --------------------------------------------------------------------------
# 1-2. Real backend session -> dense VesselState, canonical type.
# --------------------------------------------------------------------------


def test_dense_vessel_state_for_session_returns_a_vessel_state(severe_session):
    state = dense_vessel_state_for_session(severe_session, idx=0)
    assert isinstance(state, VesselState)


def test_dense_vessel_state_for_session_matches_calling_the_2d_adapter_directly(severe_session):
    """The seam must be a pure delegate -- zero new logic, zero drift
    from the already-tested Core Phase 2D function."""
    via_seam = dense_vessel_state_for_session(severe_session, idx=0)
    via_direct = dense_vessel_state_from_result(severe_session.result, idx=0)
    assert via_seam == via_direct


# --------------------------------------------------------------------------
# 3. Dense node count / default sampling.
# --------------------------------------------------------------------------


def test_default_node_count_matches_the_documented_constant(severe_session):
    state = dense_vessel_state_for_session(severe_session, idx=0)
    assert len(state.nodes) == DEFAULT_DENSE_NODE_COUNT == 21


def test_custom_n_samples_is_respected(severe_session):
    state = dense_vessel_state_for_session(severe_session, idx=0, n_samples=41)
    assert len(state.nodes) == 41


# --------------------------------------------------------------------------
# 4. Existing stenosis geometry preserved.
# --------------------------------------------------------------------------


def test_severe_session_stenosis_region_is_present_with_real_severity(severe_session):
    state = dense_vessel_state_for_session(severe_session, idx=0)
    scenario = severe_session.result.scenario
    assert state.stenosis.present is True
    assert state.stenosis.severity_pct == scenario.stenosis_percentage
    assert state.stenosis.s_start_frac is not None
    assert state.stenosis.s_end_frac is not None


def test_severe_session_minimum_radius_occurs_at_the_lesion_center(severe_session):
    state = dense_vessel_state_for_session(severe_session, idx=0)
    scenario = severe_session.result.scenario

    radii = [node.radius_mm for node in state.nodes]
    min_idx = min(range(len(radii)), key=lambda i: radii[i])
    center_idx = [n.s_frac for n in state.nodes].index(0.5)
    assert min_idx == center_idx

    expected_min = scenario.baseline_radius_mm * (1 - scenario.stenosis_percentage / 100)
    assert radii[center_idx] == pytest.approx(expected_min)


# --------------------------------------------------------------------------
# 5. Existing healthy-vessel behavior preserved.
# --------------------------------------------------------------------------


def test_healthy_session_has_no_stenosis_present(healthy_session):
    state = dense_vessel_state_for_session(healthy_session, idx=0)
    assert state.stenosis.present is False
    assert state.stenosis.severity_pct is None
    assert state.stenosis.s_start_frac is None
    assert state.stenosis.s_end_frac is None


def test_healthy_session_radius_is_constant_baseline_at_every_node(healthy_session):
    state = dense_vessel_state_for_session(healthy_session, idx=0)
    baseline = healthy_session.result.scenario.baseline_radius_mm
    assert all(node.radius_mm == pytest.approx(baseline) for node in state.nodes)


# --------------------------------------------------------------------------
# 6. No fabricated interior pressure/velocity values.
# --------------------------------------------------------------------------


def test_interior_nodes_carry_no_pressure_or_velocity(severe_session):
    state = dense_vessel_state_for_session(severe_session, idx=0)
    for node in state.nodes[1:-1]:
        assert node.pressure_mmhg is None
        assert node.velocity_m_s is None


def test_endpoints_carry_real_pressure_and_velocity(severe_session):
    idx = 20
    state = dense_vessel_state_for_session(severe_session, idx=idx)
    result = severe_session.result
    proximal, distal = state.nodes[0], state.nodes[-1]

    assert proximal.pressure_mmhg == result.pressure[idx]
    assert proximal.velocity_m_s == result.velocity.baseline[idx]
    assert distal.pressure_mmhg == result.scenario.reference_pressure_mmhg
    assert distal.velocity_m_s == result.velocity.baseline[idx]


def test_flow_is_real_and_conserved_across_every_node(severe_session):
    idx = 15
    state = dense_vessel_state_for_session(severe_session, idx=idx)
    flows = {node.flow_ml_s for node in state.nodes}
    assert flows == {severe_session.result.flow[idx]}


# --------------------------------------------------------------------------
# 7-9. StreamFrame/GeometrySummary/stream contract left untouched
#      (verified by inspection: this seam neither imports nor
#      constructs either symbol).
# --------------------------------------------------------------------------


def test_seam_module_does_not_import_stream_wire_schemas():
    import backend.app.services.simulation_session as session_module

    assert not hasattr(session_module, "StreamFrame")
    assert not hasattr(session_module, "GeometrySummary")


# --------------------------------------------------------------------------
# 10. Deterministic.
# --------------------------------------------------------------------------


def test_dense_vessel_state_for_session_is_deterministic(severe_session):
    first = dense_vessel_state_for_session(severe_session, idx=0)
    second = dense_vessel_state_for_session(severe_session, idx=0)
    assert first == second


# --------------------------------------------------------------------------
# vessel_id / stent_effectiveness pass-through and honest defaults.
# --------------------------------------------------------------------------


def test_vessel_id_and_stent_effectiveness_default_to_none(severe_session):
    state = dense_vessel_state_for_session(severe_session, idx=0)
    assert state.vessel_id is None
    assert state.stent.present is False
    assert state.stent.effectiveness is None


def test_vessel_id_and_stent_effectiveness_are_passed_through_when_supplied(severe_session):
    state = dense_vessel_state_for_session(
        severe_session, idx=0, vessel_id="v-99", stent_effectiveness=0.6
    )
    assert state.vessel_id == "v-99"
    assert state.stent.present is True
    assert state.stent.effectiveness == 0.6


def test_stented_session_stenosis_percentage_is_the_real_residual_value():
    """A stented session's SimulationResult already carries the real,
    reduced residual stenosis_percentage (Step 6B's own existing
    stent-transform behavior) -- the seam must reflect that faithfully,
    not the pre-stent severity."""
    store = SimulationSessionStore()
    scenario = get_scenario_registry()["stented"]
    session = store.start(scenario)

    state = dense_vessel_state_for_session(session, idx=0)
    assert state.stenosis.severity_pct == pytest.approx(session.result.scenario.stenosis_percentage)
    assert state.stenosis.severity_pct < scenario.stenosis.severity_pct
