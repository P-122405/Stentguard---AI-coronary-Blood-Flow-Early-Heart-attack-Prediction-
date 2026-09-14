"""Tests for backend/app/services/vessel_geometry_payload.py's Core
Phase 2F adapter: ``build_vessel_geometry_payload``.

Deliberately targets this module directly, never
``simulation_stream.py`` -- the latter unconditionally imports
``backend.app.services.inference``, which requires ``sklearn`` and is
not installed in every environment this suite runs in (the same
pre-existing gap already documented in the Phase 2C/2D/2E checkpoint
reports). Using a real ``SimulationSessionStore``/``ScenarioConfig``
(via the real scenario registry) proves the adapter works against an
actual backend session, not just a bare ``SimulationResult``.

Checklist (Phase 2F test requirements 1-6, 10):
  1. Canonical VesselGeometry can be produced from a real SimulationResult.
  2/3. The DTO is deterministic and contains the expected geometry points.
  4. Physical coordinates are preserved correctly (match the Phase 2B/2D
     functions computed directly).
  5. No fabricated hemodynamic fields are introduced (the payload has
     no pressure/flow/velocity field at all).
  6. Healthy vessel geometry is correct (no stenosis interval).
  7. Stenosed vessel geometry reflects the canonical stenosis profile.
  10. Serialization (model_dump / JSON) round-trips.
"""
from __future__ import annotations

import pytest

from backend.app.schemas.simulation import VesselGeometryPayload, VesselGeometryPoint
from backend.app.services.scenario_registry import get_scenario_registry, reset_scenario_registry_cache
from backend.app.services.simulation_session import SimulationSessionStore, reset_session_store
from backend.app.services.vessel_geometry_payload import (
    GEOMETRY_TRAJECTORY_INDEX,
    build_vessel_geometry_payload,
)
from simulation.stentguard_sim.dense_vessel_state import DEFAULT_DENSE_NODE_COUNT, dense_vessel_state_from_result
from simulation.stentguard_sim.vessel_geometry import build_vessel_geometry_from_state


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


@pytest.fixture()
def stented_session(store):
    return store.start(get_scenario_registry()["stented"])


# --------------------------------------------------------------------------
# 1. Real backend session -> VesselGeometryPayload.
# --------------------------------------------------------------------------


def test_returns_a_vessel_geometry_payload(severe_session):
    payload = build_vessel_geometry_payload(severe_session)
    assert isinstance(payload, VesselGeometryPayload)
    assert all(isinstance(p, VesselGeometryPoint) for p in payload.points)


def test_point_count_matches_the_dense_default_node_count(severe_session):
    payload = build_vessel_geometry_payload(severe_session)
    assert len(payload.points) == DEFAULT_DENSE_NODE_COUNT == 21


# --------------------------------------------------------------------------
# 2/3/4. Deterministic, matches direct computation, real coordinates.
# --------------------------------------------------------------------------


def test_matches_calling_the_phase_2b_2d_functions_directly(severe_session):
    """The adapter must be a pure delegate -- zero new geometry math,
    zero drift from the already-tested Phase 2B/2D functions."""
    state = dense_vessel_state_from_result(severe_session.result, idx=GEOMETRY_TRAJECTORY_INDEX)
    geometry = build_vessel_geometry_from_state(state)

    payload = build_vessel_geometry_payload(severe_session)

    assert len(payload.points) == len(geometry.nodes)
    for point, node, upper, lower in zip(
        payload.points, geometry.nodes, geometry.upper_boundary, geometry.lower_boundary
    ):
        assert point.s_frac == node.s_frac
        assert point.upper_x_mm == upper.x_mm
        assert point.upper_y_mm == upper.y_mm
        assert point.lower_x_mm == lower.x_mm
        assert point.lower_y_mm == lower.y_mm
    assert payload.stenosis_s_start_frac == state.stenosis.s_start_frac
    assert payload.stenosis_s_end_frac == state.stenosis.s_end_frac


def test_is_deterministic(severe_session):
    first = build_vessel_geometry_payload(severe_session)
    second = build_vessel_geometry_payload(severe_session)
    assert first == second


def test_is_idx_invariant():
    """Shape must not depend on which trajectory sample is used to
    derive it -- see the module's own docstring on
    ``GEOMETRY_TRAJECTORY_INDEX``."""
    store = SimulationSessionStore()
    session = store.start(get_scenario_registry()["severe"])

    at_idx_0 = dense_vessel_state_from_result(session.result, idx=0)
    at_idx_last = dense_vessel_state_from_result(session.result, idx=len(session.result.time) - 1)

    geometry_0 = build_vessel_geometry_from_state(at_idx_0)
    geometry_last = build_vessel_geometry_from_state(at_idx_last)

    assert geometry_0.upper_boundary == geometry_last.upper_boundary
    assert geometry_0.lower_boundary == geometry_last.lower_boundary


# --------------------------------------------------------------------------
# 5. No fabricated hemodynamic fields.
# --------------------------------------------------------------------------


def test_payload_carries_no_hemodynamic_fields(severe_session):
    payload = build_vessel_geometry_payload(severe_session)
    dumped = payload.model_dump()
    assert set(dumped.keys()) == {
        "points",
        "stenosis_s_start_frac",
        "stenosis_s_end_frac",
        "stent_present",
        "stent_effectiveness",
    }
    for point in dumped["points"]:
        assert set(point.keys()) == {"s_frac", "upper_x_mm", "upper_y_mm", "lower_x_mm", "lower_y_mm"}


# --------------------------------------------------------------------------
# Stent signal (sprint fix): the canonical payload's stent_present/
# stent_effectiveness must reflect the real running session -- this is
# the regression test the prior gap analysis flagged as missing (no test
# exercised the real stented-session -> WS-geometry-payload path).
# --------------------------------------------------------------------------


def test_stented_session_reports_stent_present_and_effectiveness(stented_session):
    payload = build_vessel_geometry_payload(stented_session)
    assert payload.stent_present is True
    assert payload.stent_effectiveness == stented_session.stent_effectiveness
    assert payload.stent_effectiveness is not None


def test_non_stented_session_reports_stent_not_present(severe_session):
    payload = build_vessel_geometry_payload(severe_session)
    assert payload.stent_present is False
    assert payload.stent_effectiveness is None


# --------------------------------------------------------------------------
# 6. Healthy vessel geometry.
# --------------------------------------------------------------------------


def test_healthy_session_has_no_stenosis_interval(healthy_session):
    payload = build_vessel_geometry_payload(healthy_session)
    assert payload.stenosis_s_start_frac is None
    assert payload.stenosis_s_end_frac is None


def test_healthy_session_boundary_offset_is_constant_baseline_radius(healthy_session):
    baseline = healthy_session.result.scenario.baseline_radius_mm
    payload = build_vessel_geometry_payload(healthy_session)
    for point in payload.points:
        dx = point.upper_x_mm - point.lower_x_mm
        dy = point.upper_y_mm - point.lower_y_mm
        offset = (dx * dx + dy * dy) ** 0.5
        assert offset == pytest.approx(2 * baseline, rel=1e-6)


# --------------------------------------------------------------------------
# 7. Stenosed vessel geometry reflects the canonical stenosis profile.
# --------------------------------------------------------------------------


def test_stenosed_session_narrows_at_the_lesion_center(severe_session):
    scenario = severe_session.result.scenario
    payload = build_vessel_geometry_payload(severe_session)
    assert payload.stenosis_s_start_frac is not None
    assert payload.stenosis_s_end_frac is not None

    def half_offset(point) -> float:
        dx = point.upper_x_mm - point.lower_x_mm
        dy = point.upper_y_mm - point.lower_y_mm
        return ((dx * dx + dy * dy) ** 0.5) / 2

    offsets = [half_offset(p) for p in payload.points]
    min_idx = min(range(len(offsets)), key=lambda i: offsets[i])
    center_idx = [p.s_frac for p in payload.points].index(0.5)
    assert min_idx == center_idx

    expected_min_radius = scenario.baseline_radius_mm * (1 - scenario.stenosis_percentage / 100)
    assert offsets[center_idx] == pytest.approx(expected_min_radius)
    assert offsets[0] == pytest.approx(scenario.baseline_radius_mm)
    assert offsets[-1] == pytest.approx(scenario.baseline_radius_mm)


# --------------------------------------------------------------------------
# 10. Serialization round-trip.
# --------------------------------------------------------------------------


def test_model_dump_round_trips_through_the_pydantic_model(severe_session):
    payload = build_vessel_geometry_payload(severe_session)
    dumped = payload.model_dump()
    rebuilt = VesselGeometryPayload.model_validate(dumped)
    assert rebuilt == payload


def test_json_round_trips(severe_session):
    payload = build_vessel_geometry_payload(severe_session)
    json_str = payload.model_dump_json()
    rebuilt = VesselGeometryPayload.model_validate_json(json_str)
    assert rebuilt == payload
