"""Deterministic spatial stenosis radius profile (Core Phase 2C).

ARCHITECTURAL ROLE: turns a ``StenosisRegion``'s severity/location
fields plus a set of centerline ``s_frac`` positions into a real,
spatially-varying radius at each of those positions -- closing the gap
``vessel_state.py`` explicitly left open ("Phase 2C: real lesion/stent
*location* modeling"). This is pure GEOMETRY, not physics: no
resistance, pressure, flow, or velocity is computed anywhere in this
module, and it never imports ``physics/`` or ``solver.py``. It does
not decide *whether* a stenosis is present or *how severe* it is
(``StenosisRegion.severity_pct``, already computed by the real 0D
engine, is the only severity input accepted); it only decides the
radius at each spatial sample along the lesion, given that severity --
GEOMETRY COUPLING ONLY, per the Phase 2C brief's own scope limit. It
is NOT a spatial resistance/pressure/flow solver.

Deliberately a plain function over ``float``/``Sequence[float]``, not
a new dataclass -- ``vessel_state.StenosisRegion`` already carries
every input this needs (``severity_pct``, ``s_start_frac``,
``s_end_frac``); this module adds no competing stenosis-state type,
per the brief's own "do NOT create another competing stenosis state
class" rule.

COMPOSITION (Core Phase 2B seam, ``vessel_geometry.py``): the intended
call chain is

    StenosisRegion + node s_fracs
        -> stenosis_radius_profile()      (this module)
        -> vessel_geometry.with_radius_profile()
        -> vessel_geometry.build_vessel_geometry()
        -> VesselGeometry

This module returns a plain ``tuple[float, ...]`` (one radius per
input ``s_frac``, same order) specifically so it drops straight into
``with_radius_profile``'s existing ``radius_profile: Sequence[float]``
parameter -- no new SpatialNode-construction or boundary-generation
math is duplicated here (that stays exclusively in
``vessel_geometry.py``, Core Phase 2B).

TAPER SHAPE: a smooth cosine weighting. This deliberately matches the
shape already implemented independently, for the same schematic
purpose, by ``frontend/src/components/VesselCanvas.tsx``
(``localRadiusMm``/``stenosisSegmentFrac``) -- not imported from
there (this module has zero frontend dependency; per the Phase 2C
brief, "Python becomes the authoritative geometry definition," so the
shared shape is re-derived here, not copied blindly):

    r_min = baseline_radius_mm * (1 - severity_pct / 100)

    for a sample at position s (0 <= s <= 1):
        if s <= s_start_frac or s >= s_end_frac:
            radius(s) = baseline_radius_mm                 # outside the lesion: untouched

        else:
            local  = (s - s_start_frac) / (s_end_frac - s_start_frac)   # 0..1 across the lesion
            weight = (1 - cos(2*pi*local)) / 2                           # 0 at both edges, 1 at the center
            radius(s) = baseline_radius_mm - weight * (baseline_radius_mm - r_min)

``r_min`` uses the exact same ``baseline * (1 - severity_pct / 100)``
relationship as ``physics/geometry.effective_radius`` -- restated here
in mm rather than re-imported in SI metres, because this module must
not depend on ``physics/`` (Phase 2C Architectural Rule 3/4: no
physics-engine coupling from a pure geometry module). The two
formulas expressing the same severity->radius relationship in two unit
systems is intentional, not drift: neither module imports the other,
and each is independently tested against its own inputs.

``weight`` is a raised cosine, not a piecewise-linear ramp, so:
  - it is exactly 0 at ``s_start_frac``/``s_end_frac`` -- radius
    equals ``baseline_radius_mm`` at both boundaries with zero jump,
    and its derivative there is also 0 (a linear ramp would have a
    slope kink instead), giving a genuinely smooth, not just
    continuous, join to the unnarrowed radius outside the lesion;
  - it reaches exactly 1 only at ``local == 0.5`` (the lesion's own
    arithmetic center), so the minimum radius provably occurs there
    and nowhere else for any ``severity_pct > 0``;
  - it never exceeds 1 or drops below 0 (a raised cosine's range is
    exactly ``[0, 1]``), so ``radius(s)`` never overshoots below
    ``r_min`` or above ``baseline_radius_mm``;
  - a centered lesion (``s_start_frac``/``s_end_frac`` symmetric about
    0.5) produces a symmetric profile, since ``weight`` is itself
    symmetric about ``local == 0.5``.

At ``severity_pct == 0``, ``r_min == baseline_radius_mm``, so
``weight``'s value never changes the result -- every sample already
equals ``baseline_radius_mm`` identically. This satisfies "return
baseline radius when severity_pct == 0" as a natural consequence of
the formula, not a special-cased branch.

``radius(s)`` stays strictly positive for any valid ``severity_pct``
(``0 <= severity_pct < 100``, the same bound
``StenosisRegion``/``ScenarioParams`` already enforce elsewhere in
this project): ``r_min > 0`` whenever ``severity_pct < 100``, and
``radius(s)`` is always a convex combination of ``baseline_radius_mm``
and ``r_min`` (``weight`` in ``[0, 1]``), so it can never fall below
the smaller of the two, which is ``r_min > 0``.
"""
from __future__ import annotations

import math
from typing import Sequence


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def stenosis_radius_profile(
    baseline_radius_mm: float,
    severity_pct: float,
    s_start_frac: float,
    s_end_frac: float,
    node_s_fracs: Sequence[float],
) -> tuple[float, ...]:
    """Deterministic per-sample radius (mm) across a lesion spanning
    ``[s_start_frac, s_end_frac]`` of the vessel, with a smooth cosine
    taper from ``baseline_radius_mm`` down to
    ``baseline_radius_mm * (1 - severity_pct / 100)`` at the lesion
    center and back -- see this module's own docstring for the exact
    mathematical definition. Returns one radius per entry of
    ``node_s_fracs``, in the same order (so its length always equals
    ``len(node_s_fracs)``, matching
    ``vessel_geometry.with_radius_profile``'s own length contract).

    Every input is validated up front; this function never silently
    clamps or coerces an out-of-range argument.
    """
    _require(baseline_radius_mm > 0.0, "baseline_radius_mm must be > 0")
    _require(
        0.0 <= severity_pct < 100.0,
        "severity_pct must satisfy 0 <= severity_pct < 100 "
        "(100% complete occlusion is not representable by this reduced-order model)",
    )
    _require(0.0 <= s_start_frac <= 1.0, "s_start_frac must satisfy 0 <= s_start_frac <= 1")
    _require(0.0 <= s_end_frac <= 1.0, "s_end_frac must satisfy 0 <= s_end_frac <= 1")
    _require(s_start_frac < s_end_frac, "s_start_frac must be < s_end_frac")
    for s in node_s_fracs:
        _require(0.0 <= s <= 1.0, "every node_s_fracs value must satisfy 0 <= s_frac <= 1")

    r_min = baseline_radius_mm * (1.0 - severity_pct / 100.0)
    lesion_span = s_end_frac - s_start_frac

    radii = []
    for s in node_s_fracs:
        if s <= s_start_frac or s >= s_end_frac:
            radii.append(baseline_radius_mm)
            continue
        local = (s - s_start_frac) / lesion_span
        weight = (1.0 - math.cos(2.0 * math.pi * local)) / 2.0
        radii.append(baseline_radius_mm - weight * (baseline_radius_mm - r_min))
    return tuple(radii)
