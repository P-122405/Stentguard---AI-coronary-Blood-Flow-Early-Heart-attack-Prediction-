"""Canonical spatial vessel state (Core Phase 2A).

ARCHITECTURAL ROLE (Phase 2 architecture review, Sections 3-4 and 18):
this module defines the ONE canonical representation of spatially
sampled vessel/hemodynamic state that visualization, metrics, the
WebSocket layer, and ML are all meant to eventually consume -- never a
second, competing representation. It lives in ``simulation/`` rather
than ``backend/`` because it is a pure output/data contract (like
``results.SimulationResult``), not physics logic and not an API
concern -- consistent with this repository's own directory-ownership
rule (Section 31 of docs/STENTGUARD_ARCHITECTURE_DRAFT.md: ``backend/``
must not contain physics equations, ``simulation/`` must not contain
API routes). No HTTP/Pydantic/FastAPI import exists anywhere in this
module.

NAMING: the Phase 2A brief calls this concept "CanonicalVesselState".
It is named ``VesselState`` here instead, to match this repository's
existing terse domain-noun convention (``SimulationResult``,
``ScenarioParams``, ``ResolvedPhysicsParameters`` -- none of them
prefixed "Canonical"); the "canonical" requirement is an architectural
property (there must be exactly one of these), not part of the class
name. ``backend/app/schemas/vessel.py`` already defines an unrelated
``VesselStateResponse`` (Phase 1's *static* Patient/Procedure/Vessel/
Lesion/Stent domain, read from SQLite) -- this module's ``VesselState``
is a different, *dynamic*, per-simulation-tick concept and deliberately
does not share that name to avoid the collision.

SCOPE (Core Phase 2A only -- see the Phase 2 architecture review,
Section 16, stage 2A): this module defines the DATA MODEL and one
TRANSITIONAL adapter that reshapes today's already-real, already-
computed 0D simulation output into the new N-node-capable shape. It
does not implement:
  - Phase 2B: real curved centerline geometry (nodes here lay out on a
    straight line, x_mm/y_mm are placeholders -- see
    ``vessel_state_from_result``'s own docstring)
  - Phase 2C: real lesion/stent *location* modeling (``s_start_frac``/
    ``s_end_frac`` stay ``None`` from this adapter)
  - Phase 2D: a real spatial hemodynamic solver (only 3 nodes exist,
    matching today's actual 2-segment baseline/stenosis physics
    resolution -- not a dense N-point sampling)
  - Phase 2E: real stent-effect wiring (the adapter accepts an already-
    known ``stent_effectiveness`` as a plain pass-through parameter; it
    computes nothing about stenting itself)
No new physics, formula, or numerical scheme is introduced anywhere in
this file -- every value ``vessel_state_from_result`` places into the
model is copied unmodified from an already-computed, already-tested
``SimulationResult`` field.

UNITS: mm / mmHg / mL/s / m/s (display/API units), matching
``results.SimulationResult`` and ``backend/app/schemas/simulation.py``
exactly -- never SI here (SI stays a ``physics/``-internal concern,
per ``units.py``'s own docstring).

RESEARCH-PROTOTYPE SAFETY NOTE (Section 6/38's non-clinical framing
extends here): every value on ``SpatialNode`` is a SIMULATED/MODELED
quantity from a reduced-order, non-clinically-validated model -- never
a real clinical measurement. Field names are prefixed/documented
accordingly; nothing here should ever be presented as patient data.
"""
from __future__ import annotations

from dataclasses import dataclass

from simulation.stentguard_sim.results import SimulationResult
from simulation.stentguard_sim.units import m_to_mm

MODEL_VERSION = "phase2a-canonical-vessel-state-0.1.0"
"""Distinct from ``results.MODEL_VERSION`` (``"phase2-physics-inspired-
0.1.0"``, the existing 0D engine's own version string) -- the two are
easy to confuse by name only; they identify different things (the 0D
engine vs. this schema), and this module's own review (Phase 2
architecture review, Section 2, finding 10) flagged exactly this
collision risk as something the next real name must avoid."""

PLACEHOLDER_STENOSIS_CENTER_S_FRAC = 0.5
"""Arc-length position used by ``vessel_state_from_result`` for the
single lumped stenosis/throat node. Reuses the exact same convention
``frontend/src/components/VesselCanvas.tsx`` already documents as "a
fixed layout convention for this schematic drawing, not a value
derived from any real position data" (``STENOSIS_CENTER_FRAC``) --
kept here explicitly as one named, documented placeholder rather than
silently re-inventing an equivalent constant a second time. Real lesion
location is Phase 2C scope."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


@dataclass(frozen=True)
class SpatialNode:
    """One spatial sample along the vessel centerline.

    ``pressure_mmhg``/``flow_ml_s``/``velocity_m_s`` are ``None`` when
    not yet resolved at this node by a real spatial solver (Phase 2D)
    -- never a fabricated placeholder number. ``x_mm``/``y_mm`` are
    centerline *layout* coordinates in an abstract 2D drawing space,
    not a claim of true 3D anatomical position (mirrors
    ``VesselCanvas``'s own existing "schematic, not anatomically
    accurate" framing).
    """

    s_frac: float
    x_mm: float
    y_mm: float
    radius_mm: float
    pressure_mmhg: float | None
    flow_ml_s: float | None
    velocity_m_s: float | None

    def __post_init__(self) -> None:
        _require(0.0 <= self.s_frac <= 1.0, "s_frac must satisfy 0 <= s_frac <= 1")
        _require(self.radius_mm > 0.0, "radius_mm must be > 0")


@dataclass(frozen=True)
class StenosisRegion:
    """Structured stenosis metadata. ``severity_pct`` reuses the exact
    field name/semantics already established by
    ``backend.app.schemas.scenario.StenosisConfig``/Phase 1's
    ``lesions.severity_pct`` column -- not a new vocabulary. Do not
    confuse ``present`` (a purely geometric fact: is there any
    narrowing at all) with the separate ML "healthy" severity-class
    bucket (``simulation.stentguard_sim.scenarios.presets
    .SEVERITY_CLASSES``), which allows up to 9% and still labels it
    "healthy" for classification purposes -- a different concept this
    field must not be conflated with.
    """

    present: bool
    severity_pct: float | None = None
    s_start_frac: float | None = None
    s_end_frac: float | None = None

    def __post_init__(self) -> None:
        if self.present:
            _require(self.severity_pct is not None, "severity_pct is required when present is True")
            _require(0.0 <= self.severity_pct < 100.0, "severity_pct must satisfy 0 <= severity_pct < 100")
        else:
            _require(self.severity_pct is None, "severity_pct must be None when present is False")


@dataclass(frozen=True)
class StentRegion:
    """Structured stent metadata. ``effectiveness`` reuses the exact
    field name/semantics already established by
    ``backend.app.schemas.scenario.StentConfig``/
    ``physics.stent.apply_stent``/Phase 1's ``stents.effectiveness``
    column. This remains a REDUCED-ORDER representation: no strut
    geometry, no deployment mechanics, no contact mechanics (see
    ``physics/stent.py``'s own docstring) -- ``effectiveness`` is the
    entire hemodynamic effect, exactly as today.
    """

    present: bool
    effectiveness: float | None = None
    s_start_frac: float | None = None
    s_end_frac: float | None = None

    def __post_init__(self) -> None:
        if self.present:
            _require(self.effectiveness is not None, "effectiveness is required when present is True")
            _require(0.0 <= self.effectiveness <= 1.0, "effectiveness must satisfy 0 <= effectiveness <= 1")
        else:
            _require(self.effectiveness is None, "effectiveness must be None when present is False")


@dataclass(frozen=True)
class VesselState:
    """The project's one canonical spatial vessel-state representation
    (Core Phase 2A). See this module's own docstring for the
    architectural role and naming rationale.

    ``nodes`` must be ordered by non-decreasing ``s_frac``, span the
    full vessel (first node at ``s_frac == 0.0``, last at
    ``s_frac == 1.0``), and contain at least the two endpoints.
    """

    scenario_id: str
    simulation_time_s: float
    nodes: tuple[SpatialNode, ...]
    stenosis: StenosisRegion
    stent: StentRegion
    model_version: str = MODEL_VERSION
    vessel_id: str | None = None
    """Optional link to a Phase 1 ``Vessel`` record (SQLite). ``None``
    for a scenario-only run with no associated patient/procedure --
    populating this for real is Phase 2E (backend simulation
    integration) scope, not this module's concern."""

    def __post_init__(self) -> None:
        _require(len(self.nodes) >= 2, "nodes must contain at least 2 spatial samples (proximal and distal)")
        s_fracs = [node.s_frac for node in self.nodes]
        _require(s_fracs == sorted(s_fracs), "nodes must be ordered by non-decreasing s_frac")
        _require(s_fracs[0] == 0.0, "the first node must be at s_frac == 0.0 (proximal end)")
        _require(s_fracs[-1] == 1.0, "the last node must be at s_frac == 1.0 (distal end)")
        _require(self.simulation_time_s >= 0.0, "simulation_time_s must be >= 0")


def vessel_state_from_result(
    result: SimulationResult,
    idx: int,
    *,
    vessel_id: str | None = None,
    stent_effectiveness: float | None = None,
) -> VesselState:
    """TRANSITIONAL adapter: reshape one already-computed timestep of
    today's real 0D ``SimulationResult`` into the new N-node-capable
    ``VesselState`` schema. This is the "clearly identified
    transitional/default behavior" the Phase 2A brief calls for --
    every field below is copied unmodified from ``result``; nothing is
    interpolated, fabricated, or newly derived.

    Produces exactly 3 nodes (proximal / stenosis-throat / distal),
    matching today's actual physics resolution (a baseline segment
    plus one lumped stenosis segment) -- NOT a real dense spatial
    sampling, which is Phase 2D scope. The throat node's
    ``pressure_mmhg`` is deliberately ``None``: today's model has no
    way to attribute a single "pressure at the throat" without
    inventing a per-segment attribution scheme this phase is not
    permitted to invent (``result.pressure_drop`` splits baseline vs.
    stenosis-extra resistance, not a spatial pressure profile). Its
    ``flow_ml_s``/``velocity_m_s`` ARE real: flow is conserved along
    the whole non-branching segment (``result.flow[idx]``), and
    ``result.velocity.stenosis[idx]`` already exists as a distinct,
    real, already-computed value.

    ``x_mm``/``y_mm`` place all three nodes on a straight line
    (``x = s_frac * vessel_length_mm``, ``y = 0``) -- a placeholder
    layout, not a curved centerline (Phase 2B scope).

    ``stent_effectiveness``: passed straight through into
    ``StentRegion.effectiveness`` with zero computation. Today's
    ``SimulationResult``/``ScenarioParams`` carry no stent field at all
    (stenting is applied as a scalar substitution *before*
    ``ScenarioParams`` is constructed -- see ``physics/stent.py``), so
    this adapter cannot discover on its own whether a given result came
    from a stented run; a caller that already knows (e.g. Phase 1's
    ``ScenarioConfig.stent``) must supply it. Wiring a real caller
    through is Phase 2E scope, not this function's.
    """
    _require(0 <= idx < len(result.time), f"idx {idx} out of range for a {len(result.time)}-sample trajectory")

    scenario = result.scenario
    params = result.parameters
    center = PLACEHOLDER_STENOSIS_CENTER_S_FRAC

    proximal = SpatialNode(
        s_frac=0.0,
        x_mm=0.0,
        y_mm=0.0,
        radius_mm=scenario.baseline_radius_mm,
        pressure_mmhg=result.pressure[idx],
        flow_ml_s=result.flow[idx],
        velocity_m_s=result.velocity.baseline[idx],
    )
    throat = SpatialNode(
        s_frac=center,
        x_mm=scenario.vessel_length_mm * center,
        y_mm=0.0,
        radius_mm=m_to_mm(params.effective_radius_m),
        pressure_mmhg=None,
        flow_ml_s=result.flow[idx],
        velocity_m_s=result.velocity.stenosis[idx],
    )
    distal = SpatialNode(
        s_frac=1.0,
        x_mm=scenario.vessel_length_mm,
        y_mm=0.0,
        radius_mm=scenario.baseline_radius_mm,
        pressure_mmhg=scenario.reference_pressure_mmhg,
        flow_ml_s=result.flow[idx],
        velocity_m_s=result.velocity.baseline[idx],
    )

    stenosis_present = scenario.stenosis_percentage > 0.0
    stenosis = StenosisRegion(
        present=stenosis_present,
        severity_pct=scenario.stenosis_percentage if stenosis_present else None,
    )

    stent_present = stent_effectiveness is not None
    stent = StentRegion(
        present=stent_present,
        effectiveness=stent_effectiveness if stent_present else None,
    )

    return VesselState(
        scenario_id=scenario.name,
        simulation_time_s=result.time[idx],
        nodes=(proximal, throat, distal),
        stenosis=stenosis,
        stent=stent,
        vessel_id=vessel_id,
    )
