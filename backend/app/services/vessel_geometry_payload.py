"""Vessel geometry -> wire DTO adapter (Core Phase 2F).

ARCHITECTURAL ROLE: the small, dedicated serialization/adapter layer
the Phase 2F brief calls for -- turns a `SimulationSession` into the
wire-facing `VesselGeometryPayload` (`backend.app.schemas.simulation`)
by composing two already-existing, already-tested pure building blocks,
and nothing else:

    SimulationSession
        -> dense_vessel_state_for_session()      (Core Phase 2E seam)
        -> build_vessel_geometry_from_state()     (Core Phase 2B)
        -> VesselGeometryPayload                  (this module)

No physics, geometry, or numerical logic is duplicated or reimplemented
here: every point on the returned payload is a straight field copy from
an already-computed `VesselGeometry`/`VesselState`. Kept separate from
`simulation_stream.py` so that module's own per-tick loop stays free of
geometry-construction code -- it only ever calls `build_vessel_geometry
_payload(session)` once per connection (see that module's docstring for
why once, not per tick).
"""
from __future__ import annotations

from backend.app.schemas.simulation import VesselGeometryPayload, VesselGeometryPoint
from backend.app.services.simulation_session import SimulationSession, dense_vessel_state_for_session
from simulation.stentguard_sim.dense_vessel_state import dense_vessel_state_from_result
from simulation.stentguard_sim.results import SimulationResult
from simulation.stentguard_sim.vessel_geometry import build_vessel_geometry_from_state

GEOMETRY_TRAJECTORY_INDEX = 0
"""Arbitrary but fixed trajectory sample used to derive vessel SHAPE.
Every field this payload reads -- node position (`x_mm`/`y_mm`),
radius-derived boundary points, and the stenosis lesion interval -- is
identical at every index of a given session's trajectory (the real 0D
engine's vessel shape does not vary over time; only the endpoint
pressure/velocity values `dense_vessel_state_for_session` also computes
do, and this module never reads those). `idx=0` is therefore just "any
valid index" -- required by `dense_vessel_state_for_session`'s
signature, never itself a meaningful choice -- not a claim that shape
is somehow special at t=0."""


def build_vessel_geometry_payload(session: SimulationSession) -> VesselGeometryPayload:
    """Derive this session's `VesselGeometryPayload` for the WS wire
    contract. Reuses the dense (21-node default) canonical
    `VesselState` (Core Phase 2D/2E) and its derived `VesselGeometry`
    boundary (Core Phase 2B) exactly as already tested; adds no new
    centerline, radius, or stenosis-location computation of its own --
    only the flattening/field-selection needed to fit
    `VesselGeometryPayload`'s minimal wire shape.

    Sprint fix: `stent_effectiveness=session.stent_effectiveness` is now
    threaded through for real (previously omitted, which made
    `VesselState.StentRegion.present` always `False` -- see
    `SimulationSession.stent_effectiveness`'s own docstring). This makes
    `state.stent` -- and therefore this payload's `stent_present`/
    `stent_effectiveness` fields -- the one real signal for whether the
    running session is stented, closing the second, independently-
    fetched signal the frontend previously relied on instead.
    """
    state = dense_vessel_state_for_session(
        session, idx=GEOMETRY_TRAJECTORY_INDEX, stent_effectiveness=session.stent_effectiveness
    )
    return _payload_from_state(state)


def build_reference_vessel_geometry_payload(reference_result: SimulationResult) -> VesselGeometryPayload:
    """Monitoring redesign: the same adapter for a session's healthy
    reference run (`SimulationSession.reference_result`), which is not a
    session of its own. Same Core Phase 2D/2B building blocks, called on
    the reference result directly; no stent (the reference has none)."""
    state = dense_vessel_state_from_result(reference_result, GEOMETRY_TRAJECTORY_INDEX)
    return _payload_from_state(state)


def _payload_from_state(state) -> VesselGeometryPayload:
    geometry = build_vessel_geometry_from_state(state)

    points = [
        VesselGeometryPoint(
            s_frac=node.s_frac,
            upper_x_mm=upper.x_mm,
            upper_y_mm=upper.y_mm,
            lower_x_mm=lower.x_mm,
            lower_y_mm=lower.y_mm,
        )
        for node, upper, lower in zip(geometry.nodes, geometry.upper_boundary, geometry.lower_boundary)
    ]

    return VesselGeometryPayload(
        points=points,
        stenosis_s_start_frac=state.stenosis.s_start_frac,
        stenosis_s_end_frac=state.stenosis.s_end_frac,
        stent_present=state.stent.present,
        stent_effectiveness=state.stent.effectiveness,
    )
