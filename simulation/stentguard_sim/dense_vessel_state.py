"""Dense spatial VesselState assembly (Core Phase 2D).

ARCHITECTURAL ROLE: composes three already-existing, already-tested
pure building blocks --

  - ``vessel_geometry.generate_default_centerline`` (Core Phase 2B): a
    dense, curved N-sample centerline
  - ``stenosis_profile.stenosis_radius_profile`` (Core Phase 2C): a
    real, stenosis-coupled radius at each of those N samples
  - ``vessel_geometry.with_radius_profile`` (Core Phase 2B): applies
    that radius profile onto the centerline

against a REAL ``SimulationResult``, producing a dense
``vessel_state.VesselState`` -- the one canonical Phase 2A type, never
a second, competing representation -- instead of
``vessel_state_from_result``'s existing exactly-3-node output. No new
physics, formula, or numerical scheme is introduced anywhere in this
file: every geometric value already comes from an already-tested pure
function (2B/2C), and every hemodynamic value copied onto a node is
copied unmodified from an already-computed ``SimulationResult`` field,
exactly like ``vessel_state_from_result`` already does.

WHY A SEPARATE FUNCTION, NOT AN EXTENSION OF
``vessel_state_from_result``: that adapter's exactly-3-node contract
is already tested, documented, and honestly tied to the real 0D
model's actual physics resolution (one baseline segment plus one
lumped stenosis segment == 3 boundary points, no more, no less -- see
its own docstring). Densifying it in place would either (a) silently
imply finer physics resolution than the model actually has, or
(b) force every existing caller/test of the 3-node contract to change
for a concern -- dense-mesh *rendering* geometry -- they never asked
for. A second, additive function keeps both contracts intact and
independently testable; neither one imports the other.

WHY A NEW MODULE, NOT ``vessel_state.py`` ITSELF: this module needs
``vessel_geometry.generate_default_centerline``/``with_radius_profile``.
``vessel_geometry.py`` already imports FROM ``vessel_state.py`` (Core
Phase 2B's own documented, deliberately one-directional dependency:
"this module imports from vessel_state.py; vessel_state.py does not
import this module"). Adding an import the other way, from inside
``vessel_state.py``, would create a circular import
(``vessel_geometry`` -> ``vessel_state`` -> ``vessel_geometry``). This
module sits strictly above both ``vessel_state.py`` and
``vessel_geometry.py`` in the dependency graph -- exactly like
``vessel_geometry.build_vessel_geometry_from_state`` already does for
``VesselGeometry`` -- so neither ``vessel_state.py`` nor
``vessel_geometry.py`` nor ``stenosis_profile.py`` needs any change for
Phase 2D; all three were already sufficient.

HONESTY BOUNDARY (the actual point of Phase 2D): a dense mesh has far
more spatial samples than the underlying 0D model actually resolves.
The 0D engine gives real per-timestep values at exactly two
boundaries -- proximal (``s_frac == 0.0``) and distal
(``s_frac == 1.0``) -- plus one lumped stenosis-segment velocity/flow
value that ``vessel_state_from_result`` already (and only) attributes
to a single representative throat node in its 3-node output. This
function deliberately does NOT extend that single-segment attribution
into the dense mesh: doing so would invite a future reader to assume
nearby dense nodes are *also* individually resolved (they are not) --
exactly the kind of invented spatial hemodynamics the Phase 2D brief
forbids. So, on every dense node:

  - ``s_frac``/``x_mm``/``y_mm``/``radius_mm``: REAL, honest geometry
    -- an actual point on an actual (schematic) curved shape, narrowed
    by the actual real ``severity_pct``/lesion location this scenario
    produced.
  - ``flow_ml_s``: REAL at every node. Flow conservation along a
    single non-branching segment is an existing modeling assumption
    this project already relies on (``vessel_state_from_result``
    already sets one identical flow value on all 3 of its nodes) --
    restating one already-true conserved scalar at more points is not
    a new claim.
  - ``pressure_mmhg``/``velocity_m_s``: REAL only at the two true
    endpoints (``s_frac == 0.0``/``1.0``), copied unmodified from
    ``result`` exactly as ``vessel_state_from_result`` already does.
    ``None`` at every interior node -- the 0D engine has no spatial
    pressure or velocity profile between those two points, and this
    module invents none.

This is GEOMETRY COUPLING against real data, still NOT a spatial
resistance/pressure/flow solver -- exactly the Phase 2C/2D scope
limit, now applied to a dense mesh instead of 3 points.
"""
from __future__ import annotations

from simulation.stentguard_sim.results import SimulationResult
from simulation.stentguard_sim.stenosis_profile import stenosis_radius_profile
from simulation.stentguard_sim.vessel_geometry import generate_default_centerline, with_radius_profile
from simulation.stentguard_sim.vessel_state import (
    SpatialNode,
    StenosisRegion,
    StentRegion,
    VesselState,
    centered_lesion_interval_frac,
)

DEFAULT_DENSE_NODE_COUNT = 21
"""Odd by construction so a centered lesion's own arithmetic center
(``s_frac == 0.5``) always lands exactly on a sampled node --
matching ``stenosis_radius_profile``'s own "minimum occurs exactly at
the lesion center" guarantee with an exact sample, not an interpolated
approximation. An arbitrary MODEL ASSUMPTION (mesh density for
schematic rendering), not a physical-resolution claim -- see this
module's own docstring."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def dense_vessel_state_from_result(
    result: SimulationResult,
    idx: int,
    *,
    n_samples: int = DEFAULT_DENSE_NODE_COUNT,
    vessel_id: str | None = None,
    stent_effectiveness: float | None = None,
) -> VesselState:
    """Reshape one already-computed timestep of a real 0D
    ``SimulationResult`` into a dense (``n_samples``-node) canonical
    ``VesselState``, using the real curved centerline
    (``vessel_geometry.generate_default_centerline``) and the real
    stenosis-coupled radius profile
    (``stenosis_profile.stenosis_radius_profile``) driven by this
    scenario's own actual ``stenosis_percentage`` and the same
    ``centered_lesion_interval_frac`` lesion interval
    ``vessel_state_from_result`` already derives -- never a second,
    independently-invented location or shape.

    See this module's own docstring for exactly which per-node fields
    are real vs. deliberately left ``None`` ("HONESTY BOUNDARY").

    ``n_samples`` defaults to ``DEFAULT_DENSE_NODE_COUNT`` (21); any
    value ``>= 2`` is accepted (validated by
    ``generate_default_centerline`` itself).

    ``vessel_id``/``stent_effectiveness``: identical pass-through
    semantics to ``vessel_state_from_result`` -- see that function's
    own docstring; not re-explained here to avoid drift between two
    copies of the same explanation.
    """
    _require(0 <= idx < len(result.time), f"idx {idx} out of range for a {len(result.time)}-sample trajectory")

    scenario = result.scenario
    centerline = generate_default_centerline(
        n_samples,
        vessel_length_mm=scenario.vessel_length_mm,
        baseline_radius_mm=scenario.baseline_radius_mm,
    )
    node_s_fracs = [node.s_frac for node in centerline]

    stenosis_present = scenario.stenosis_percentage > 0.0
    if stenosis_present:
        lesion_start_frac, lesion_end_frac = centered_lesion_interval_frac(
            scenario.vessel_length_mm, scenario.stenosis_length_mm
        )
        radii = stenosis_radius_profile(
            scenario.baseline_radius_mm,
            scenario.stenosis_percentage,
            lesion_start_frac,
            lesion_end_frac,
            node_s_fracs,
        )
    else:
        lesion_start_frac = lesion_end_frac = None
        radii = tuple(scenario.baseline_radius_mm for _ in node_s_fracs)

    shaped_centerline = with_radius_profile(centerline, radii)

    nodes = tuple(
        SpatialNode(
            s_frac=node.s_frac,
            x_mm=node.x_mm,
            y_mm=node.y_mm,
            radius_mm=node.radius_mm,
            pressure_mmhg=_endpoint_pressure_mmhg(node.s_frac, result, scenario, idx),
            flow_ml_s=result.flow[idx],
            velocity_m_s=_endpoint_velocity_m_s(node.s_frac, result, idx),
        )
        for node in shaped_centerline
    )

    stenosis = StenosisRegion(
        present=stenosis_present,
        severity_pct=scenario.stenosis_percentage if stenosis_present else None,
        s_start_frac=lesion_start_frac,
        s_end_frac=lesion_end_frac,
    )

    stent_present = stent_effectiveness is not None
    stent = StentRegion(
        present=stent_present,
        effectiveness=stent_effectiveness if stent_present else None,
    )

    return VesselState(
        scenario_id=scenario.name,
        simulation_time_s=result.time[idx],
        nodes=nodes,
        stenosis=stenosis,
        stent=stent,
        vessel_id=vessel_id,
    )


def _endpoint_pressure_mmhg(s_frac: float, result: SimulationResult, scenario, idx: int) -> float | None:
    """Real pressure only at the two true model boundaries -- see this
    module's own "HONESTY BOUNDARY" docstring section."""
    if s_frac == 0.0:
        return result.pressure[idx]
    if s_frac == 1.0:
        return scenario.reference_pressure_mmhg
    return None


def _endpoint_velocity_m_s(s_frac: float, result: SimulationResult, idx: int) -> float | None:
    """Real velocity only at the two true model boundaries (both use
    ``velocity.baseline``, matching ``vessel_state_from_result``'s own
    proximal/distal convention) -- see this module's own "HONESTY
    BOUNDARY" docstring section."""
    if s_frac in (0.0, 1.0):
        return result.velocity.baseline[idx]
    return None
