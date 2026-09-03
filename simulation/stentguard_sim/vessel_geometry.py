"""Vessel geometry engine (Core Phase 2B).

ARCHITECTURAL ROLE: turns a canonical, spatially-sampled vessel state
(``vessel_state.VesselState``/``SpatialNode``, Core Phase 2A) into an
actual 2D vessel *shape* -- an upper and lower boundary polyline a
future renderer (Phase 2F) can draw -- instead of the MVP's two
independent parallel lines. This module is a GEOMETRY engine, not a
physics engine: it contains no hemodynamic equations, no resistance/
pressure/flow/velocity calculation, and reads only the geometric
fields already on ``SpatialNode`` (``s_frac``, ``x_mm``, ``y_mm``,
``radius_mm``) -- ``pressure_mmhg``/``flow_ml_s``/``velocity_m_s`` are
never read here. It does not decide *why* a radius is what it is
(that is Phase 2C's stenosis-coupling job); it only turns an already-
given radius profile into a shape.

Lives in ``simulation/stentguard_sim/`` (sibling to ``vessel_state.py``,
not inside ``physics/``) for two reasons: (1) it is a pure output/data-
transform module, like ``results.py``'s own summary-metric helpers, not
API/HTTP code, matching this repo's directory-ownership rule (Section
31: ``backend/`` must not contain physics equations); (2) keeping it
OUT of the ``physics/`` subpackage is a deliberate structural signal --
``physics/`` is reserved for the real hemodynamic equations
(``physics/resistance.py``, ``physics/waveform.py``, ...), and this
module must never be mistaken for one of them.

REUSES, NEVER DUPLICATES: ``vessel_state.SpatialNode`` is the one
canonical per-point representation (Phase 2A's own architectural rule:
"there must be ONE canonical representation of spatial vessel
simulation state"). This module defines no second, competing node/
centerline type -- every function here takes and returns
``SpatialNode`` tuples. The only new types are ``Point2D`` (a plain 2D
coordinate, for boundary OUTPUT points, which are not vessel state at
all) and ``VesselGeometry`` (the derived shape, computed FROM a
``VesselState``'s nodes, never stored back onto ``VesselState`` itself
-- see ``build_vessel_geometry_from_state``'s own docstring for why
``vessel_state.py`` is left completely unmodified by this phase).

COORDINATE SYSTEM (Step 3): a plain 2D Cartesian model/layout space, in
millimetres (matching ``SpatialNode.x_mm``/``y_mm``/``radius_mm``
exactly) -- explicitly NOT screen pixels. No DPI, zoom, pan, y-axis
flip, or canvas transform of any kind belongs here; that is entirely a
future renderer's (Phase 2F, ``frontend/src/components/VesselCanvas
.tsx``) concern, exactly as it already keeps its own pixel-space
`marginX`/`pxPerMm`/`centerY` bookkeeping separate from the physics it
receives. This module is not imported by, and does not import, any
frontend code.

ARC-LENGTH NOTE (Step 5): ``s_frac`` is the vessel's own longitudinal
position, 0..1 -- never silently reinterpreted as an x-coordinate here.
``generate_default_centerline``'s ``x_mm`` happens to be proportional
to its own curve parameter for the gentle default curve it produces,
but a general, externally-supplied curved centerline is not required
to have that property, and no function in this module assumes it.

RESEARCH-PROTOTYPE SAFETY NOTE (Section 6/38's non-clinical framing
extends here): every geometry this module can produce is SIMULATED
vessel geometry, from a reduced-order, non-clinically-validated model
-- never real, measured, or clinically reconstructed anatomy. Nothing
here should ever be presented as patient imaging data.
"""
from __future__ import annotations

import bisect
import math
from dataclasses import dataclass
from typing import Sequence

from simulation.stentguard_sim.vessel_state import SpatialNode, VesselState

# Step 4's own worked example is a gentle organic undulation, not a
# straight line or an extreme wiggle -- these two defaults produce
# that shape. Both are MODEL ASSUMPTION values (drawing-convenience
# only, never a physiological claim) -- documented, not silently
# invented, per this project's existing provenance-tagging convention
# (see simulation/stentguard_sim/parameters.py).
DEFAULT_LATERAL_AMPLITUDE_MM = 3.0
DEFAULT_UNDULATION_CYCLES = 0.75


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


@dataclass(frozen=True)
class Point2D:
    """A plain 2D model/layout coordinate, millimetres. Used only for
    the derived boundary OUTPUT points below -- never vessel state
    (that stays exclusively on ``SpatialNode``)."""

    x_mm: float
    y_mm: float


@dataclass(frozen=True)
class VesselGeometry:
    """The vessel's derived 2D shape: the same canonical ``nodes`` it
    was built from (never duplicated -- re-exposed by reference so a
    caller has both the shape and the state it came from in one
    object), plus one upper and one lower boundary point per node.

    ``upper_boundary[i]``/``lower_boundary[i]`` always correspond to
    ``nodes[i]`` -- boundary points are never reordered or resampled
    relative to the nodes they were derived from.
    """

    nodes: tuple[SpatialNode, ...]
    upper_boundary: tuple[Point2D, ...]
    lower_boundary: tuple[Point2D, ...]

    def __post_init__(self) -> None:
        _require(len(self.upper_boundary) == len(self.nodes), "upper_boundary must have one point per node")
        _require(len(self.lower_boundary) == len(self.nodes), "lower_boundary must have one point per node")


# --------------------------------------------------------------------------
# Validation (Step 9).
# --------------------------------------------------------------------------


def _validate_nodes_for_geometry(nodes: Sequence[SpatialNode]) -> None:
    """Geometry-specific validation, independent of (and in addition
    to) whatever a caller-supplied ``VesselState`` already enforced --
    this module is usable standalone, directly on a raw node tuple, so
    it re-checks everything it actually depends on rather than trusting
    a caller. Individual node validity (``radius_mm > 0``,
    ``0 <= s_frac <= 1``) is already guaranteed by
    ``SpatialNode.__post_init__`` itself and is not re-checked here.
    """
    _require(len(nodes) >= 2, "at least 2 nodes are required to derive a vessel shape")

    s_fracs = [node.s_frac for node in nodes]
    _require(s_fracs == sorted(s_fracs), "nodes must be ordered by non-decreasing s_frac")

    for a, b in zip(nodes, nodes[1:]):
        _require(
            (a.x_mm, a.y_mm) != (b.x_mm, b.y_mm),
            "adjacent centerline points must not be coincident (zero-length segment; "
            "the local tangent/normal direction would be undefined)",
        )


# --------------------------------------------------------------------------
# Centerline (Steps 4-5).
# --------------------------------------------------------------------------


def generate_default_centerline(
    n_samples: int,
    vessel_length_mm: float,
    baseline_radius_mm: float,
    *,
    lateral_amplitude_mm: float = DEFAULT_LATERAL_AMPLITUDE_MM,
    undulation_cycles: float = DEFAULT_UNDULATION_CYCLES,
) -> tuple[SpatialNode, ...]:
    """One deterministic, organic example centerline (Step 4) -- NOT
    the only way to obtain a centerline. Any externally-supplied
    ``tuple[SpatialNode, ...]`` (e.g. a future patient-specific
    centerline) is equally valid input to every other function in this
    module; this generator exists only because Phase 2B needs at least
    one concrete, deterministic, curved example to build and test
    against.

    ``x_mm = s_frac * vessel_length_mm`` (proportional to the curve's
    own parameter); ``y_mm = lateral_amplitude_mm *
    sin(2*pi*undulation_cycles*s_frac)`` -- a single smooth sinusoidal
    lateral offset, chosen as the simplest closed-form curve that is
    manifestly non-straight (satisfying Step 4's "not two parallel
    lines"), fully deterministic, and needs no new dependency.
    ``lateral_amplitude_mm=0`` degenerates to an exactly straight
    centerline (used by this module's own "straight vessel" tests) --
    a natural special case of the same formula, not a second code path.

    Radius is constant at ``baseline_radius_mm`` across every returned
    node -- Step 6 is explicit that *this* function does not decide
    where or why a vessel narrows; compose the result with
    ``with_radius_profile`` for that. ``pressure_mmhg``/``flow_ml_s``/
    ``velocity_m_s`` are ``None`` on every returned node: this is pure
    geometry, carrying no hemodynamic claim whatsoever.

    Arc-length note: ``s_frac`` here is this curve's own even
    parameterization, not exact cumulative arc-length distance (which
    is marginally longer than the straight-line projection for any
    non-zero amplitude). Computing true arc-length reparameterization
    needs numerical integration this phase does not need -- the
    boundary math below uses local tangent direction, not cumulative
    length, so the distinction does not affect correctness here; a
    later phase can reparameterize if a genuine need for exact
    arc-length spacing ever arises.
    """
    _require(n_samples >= 2, "n_samples must be >= 2")
    _require(vessel_length_mm > 0.0, "vessel_length_mm must be > 0")
    _require(baseline_radius_mm > 0.0, "baseline_radius_mm must be > 0")

    nodes = []
    for i in range(n_samples):
        s_frac = i / (n_samples - 1)
        nodes.append(
            SpatialNode(
                s_frac=s_frac,
                x_mm=s_frac * vessel_length_mm,
                y_mm=lateral_amplitude_mm * math.sin(2.0 * math.pi * undulation_cycles * s_frac),
                radius_mm=baseline_radius_mm,
                pressure_mmhg=None,
                flow_ml_s=None,
                velocity_m_s=None,
            )
        )
    return tuple(nodes)


def with_radius_profile(nodes: tuple[SpatialNode, ...], radius_profile: Sequence[float]) -> tuple[SpatialNode, ...]:
    """Returns a new node tuple with each node's ``radius_mm`` replaced
    from ``radius_profile`` (same index, 1:1) -- every other field
    (``s_frac``, ``x_mm``, ``y_mm``, and the always-``None`` physics
    fields from the generator) is carried over unchanged. This is how
    Step 12's explicit test profiles (e.g.
    ``[2.0, 2.0, 1.8, 1.5, 1.8, 2.0, 2.0]``) get applied to a
    centerline without this module ever deciding *why* the radius
    takes those values -- that reasoning is Phase 2C's job."""
    _require(
        len(radius_profile) == len(nodes),
        f"radius_profile length ({len(radius_profile)}) must match nodes length ({len(nodes)})",
    )
    return tuple(
        SpatialNode(
            s_frac=node.s_frac,
            x_mm=node.x_mm,
            y_mm=node.y_mm,
            radius_mm=radius,
            pressure_mmhg=node.pressure_mmhg,
            flow_ml_s=node.flow_ml_s,
            velocity_m_s=node.velocity_m_s,
        )
        for node, radius in zip(nodes, radius_profile)
    )


def radius_at(nodes: tuple[SpatialNode, ...], s_frac: float) -> float:
    """Piecewise-LINEAR interpolation (Step 7) of ``radius_mm`` at an
    arbitrary ``s_frac`` between sampled nodes -- the simplest method
    that satisfies "smooth interpolation" without risking the overshoot
    (including a spuriously negative radius) a higher-order spline can
    introduce between sparse, possibly-sharply-varying samples, and
    without a new dependency. A future phase may upgrade to a smoother
    curve once real sample density from Phase 2C/2D is known; nothing
    here forecloses that.

    Clamped to the first/last node outside the trajectory's own span
    -- mirrors ``backend.app.services.simulation_stream
    ._trajectory_index_at``'s own clamping convention for the same
    situation (an out-of-range query resolves to the nearest real
    endpoint, never an error, never extrapolation).
    """
    _require(len(nodes) >= 2, "at least 2 nodes are required to interpolate a radius")
    s_fracs = [node.s_frac for node in nodes]

    if s_frac <= s_fracs[0]:
        return nodes[0].radius_mm
    if s_frac >= s_fracs[-1]:
        return nodes[-1].radius_mm

    hi = bisect.bisect_right(s_fracs, s_frac)
    lo = hi - 1
    span = s_fracs[hi] - s_fracs[lo]
    if span <= 0.0:
        return nodes[lo].radius_mm
    t = (s_frac - s_fracs[lo]) / span
    return nodes[lo].radius_mm + t * (nodes[hi].radius_mm - nodes[lo].radius_mm)


# --------------------------------------------------------------------------
# Boundary generation (Step 8).
# --------------------------------------------------------------------------


def _unit_tangent(nodes: Sequence[SpatialNode], i: int) -> tuple[float, float]:
    """Local tangent direction at ``nodes[i]``, normalized to unit
    length. Central difference for interior points, forward/backward
    difference at the two ends -- the standard, deterministic,
    dependency-free way to estimate a curve's local direction from
    discrete samples."""
    if i == 0:
        a, b = nodes[0], nodes[1]
    elif i == len(nodes) - 1:
        a, b = nodes[-2], nodes[-1]
    else:
        a, b = nodes[i - 1], nodes[i + 1]

    dx = b.x_mm - a.x_mm
    dy = b.y_mm - a.y_mm
    length = math.hypot(dx, dy)
    # _validate_nodes_for_geometry already rejects any adjacent
    # coincident pair, so `length` is provably > 0 for every node this
    # is ever called on from build_vessel_geometry -- this is a defensive
    # re-check for any future direct caller, not a reachable path today.
    _require(length > 0.0, "cannot determine a tangent direction: adjacent centerline points coincide")
    return dx / length, dy / length


def build_vessel_geometry(nodes: tuple[SpatialNode, ...]) -> VesselGeometry:
    """The geometry engine's main entry point (Steps 8-9): validates
    ``nodes``, then derives one upper and one lower boundary point per
    node by offsetting the centerline along its local normal by that
    node's own radius --

        T = unit tangent at node i
        N = (-T.y, T.x)                  (T is already unit length, so N is too)
        upper[i] = (node.x + radius*N.x, node.y + radius*N.y)
        lower[i] = (node.x - radius*N.x, node.y - radius*N.y)

    exactly Step 8's own formula. Works identically for a straight or
    curved centerline -- curvature only changes the tangent direction
    per node, never the offset formula itself, which is why a curved
    centerline "just works" with no special-case code.
    """
    _validate_nodes_for_geometry(nodes)

    upper: list[Point2D] = []
    lower: list[Point2D] = []
    for i, node in enumerate(nodes):
        tx, ty = _unit_tangent(nodes, i)
        nx, ny = -ty, tx
        upper.append(Point2D(node.x_mm + node.radius_mm * nx, node.y_mm + node.radius_mm * ny))
        lower.append(Point2D(node.x_mm - node.radius_mm * nx, node.y_mm - node.radius_mm * ny))

    return VesselGeometry(nodes=nodes, upper_boundary=tuple(upper), lower_boundary=tuple(lower))


def build_vessel_geometry_from_state(state: VesselState) -> VesselGeometry:
    """Convenience wrapper: ``build_vessel_geometry(state.nodes)``.

    Deliberately the ONLY point of contact with
    ``vessel_state.VesselState`` in this entire module -- and
    deliberately one-directional (this module imports from
    ``vessel_state.py``; ``vessel_state.py`` does not import this
    module, and is not modified by Phase 2B at all).

    ARCHITECTURAL DECISION (Step 11): ``VesselGeometry`` is NOT stored
    as a field on ``VesselState`` itself. Geometry is a pure function
    OF a ``VesselState``'s nodes, recomputable on demand, not
    additional state that needs to be kept in sync -- storing it on
    ``VesselState`` would risk exactly the "duplicated vessel-state
    source of truth" Phase 2A's own architecture explicitly forbids
    (two representations of radius/position that could silently drift
    apart if one were ever updated without the other). Keeping
    ``vessel_state.py`` completely unmodified also means Phase 2A's
    existing 31 tests and its validation invariants carry zero risk
    from this phase.
    """
    return build_vessel_geometry(state.nodes)
