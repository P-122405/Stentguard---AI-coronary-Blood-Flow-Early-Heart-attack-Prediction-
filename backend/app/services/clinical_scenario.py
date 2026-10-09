"""Core Phase 2I: clinical vessel/lesion/stent -> `ScenarioConfig` builder.

The one place that turns a patient's persisted `Vessel`/`Lesion`/`Stent`
SQLite records (`backend.app.services.vessel_repository`) into the same
`ScenarioConfig` the existing scenario-preset path
(`backend.app.services.scenario_registry`) already produces --
`SimulationSessionStore.start()` (`backend.app.services.simulation_session`)
cannot tell the difference between the two, so no second simulation
engine, no duplicated `SimulationSession` model, and no bypass of the
existing store is introduced by this module.

Deliberately kept out of `backend.app.api.monitoring` (the only
caller): this is a pure, deterministic, easily-unit-testable
transformation with no HTTP concerns of its own, and
`backend.app.api.vessels.create_lesion` also needs the length
validation below -- putting it in a router would duplicate it there.

MODELING BOUNDARY (do not remove this comment without re-reading
`docs/mathematical_model.md`'s own "Assumptions and simplifications"
section first): `lesions.location_frac` and `stents.location_frac` are
real, persisted clinical fields, but the reduced-order 0D physics
engine (`simulation.stentguard_sim`) has no spatially-resolved
stenosis/stent position concept anywhere -- confirmed directly by
reading `backend.app.schemas.scenario`'s own module docstring, which
documents this exact gap for the scenario-preset path already.
Neither field is read by this module. This is not an oversight: mapping
either into a physics parameter that does not exist would fabricate
spatial hemodynamics the solver cannot actually compute.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Literal

from backend.app.schemas.scenario import ScenarioConfig, StenosisConfig, StentConfig, VesselConfig
from backend.app.services.progression import ProgressionSpec
from backend.app.services.vessel_repository import VesselNotFoundError, VesselRepository
from simulation.stentguard_sim.parameters import ScenarioParams
from simulation.stentguard_sim.physics.stent import DEFAULT_STENT_EFFECTIVENESS

DEPLOYED_STATE = "deployed"
"""The only `stents.deployment_state` value treated as clinically
present for simulation purposes -- a "planned" or "retrieved" stent
must not affect a running simulation (Phase 2 brief, "non-deployed
stents")."""


class ClinicalOwnershipError(ValueError):
    """Raised when a `vessel_id` does not exist, or does not belong to
    the given `patient_id`/`procedure_id`. Maps to HTTP 404 at the API
    layer (matches this codebase's existing "unknown/mismatched
    relationship" convention in `backend.app.api.vessels.create_vessel`)."""


class ClinicalConfigurationError(ValueError):
    """Raised when the vessel's own recorded clinical data cannot
    produce a valid `ScenarioConfig` (currently: lesion length exceeds
    vessel length). Maps to HTTP 422 at the API layer -- a data problem
    the caller can fix, not a missing/mismatched resource."""


@dataclass(frozen=True)
class ClinicalScenarioResult:
    """`scenario_config` is the real, validated `ScenarioConfig` to
    hand to `SimulationSessionStore.start()`. The remaining fields
    record *which* clinical records fed it and *how* -- so a caller
    (or a test) can distinguish an explicitly-recorded value from a
    documented fallback, without that distinction needing its own
    database column."""

    scenario_config: ScenarioConfig
    lesion_id: str | None
    stent_id: str | None
    stent_effectiveness_source: Literal["clinical", "fallback"] | None
    """"clinical": `stents.effectiveness` was set on the selected stent
    row. "fallback": the selected stent was deployed but its
    `effectiveness` was NULL, so `DEFAULT_STENT_EFFECTIVENESS` (0.85)
    was used instead. `None`: no deployed stent was selected at all."""
    progression: ProgressionSpec | None = None
    """Simulated progression (time-compressed, synthetic) recorded on the
    selected stent, or `None` when it has none (or no stent is selected).
    Its start is the stent's own recorded effectiveness, which
    `StentCreateRequest` requires whenever a progression is recorded."""


def validate_lesion_length(length_mm: float, vessel_baseline_length_mm: float) -> None:
    """Shared by `build_clinical_scenario_config` (defense in depth, at
    simulation-start time) and `backend.app.api.vessels.create_lesion`
    (at record-creation time, when the vessel's length is already
    known) -- the one place this rule is expressed, per the Phase 2
    brief's "do not duplicate complicated business logic in multiple
    places." Mirrors `ScenarioParams.__post_init__`'s own
    `stenosis_length_mm <= vessel_length_mm` check exactly, so a lesion
    that passes this can never later fail that one."""
    if length_mm > vessel_baseline_length_mm:
        raise ClinicalConfigurationError(
            f"lesion length_mm ({length_mm}) exceeds the vessel's baseline_length_mm "
            f"({vessel_baseline_length_mm}); a lesion cannot be longer than its own vessel"
        )


def validate_vessel_ownership(vessel: sqlite3.Row, *, patient_id: str, procedure_id: str | None) -> None:
    """Shared by `create_monitoring_session` (at create time) and
    `build_clinical_scenario_config` (again at start time, defensively
    -- mirrors the existing scenario_id path's own "defensive, not
    reachable in normal operation" re-check in
    `backend.app.api.monitoring.start_monitoring_session`). Never relies
    on the frontend: both call sites are server-side."""
    if vessel["patient_id"] != patient_id:
        raise ClinicalOwnershipError(
            f"vessel {vessel['vessel_id']!r} does not belong to patient {patient_id!r}"
        )
    if procedure_id is not None and vessel["procedure_id"] != procedure_id:
        raise ClinicalOwnershipError(
            f"vessel {vessel['vessel_id']!r} does not belong to procedure {procedure_id!r}"
        )


def _select_latest_lesion(lesions: list[sqlite3.Row]) -> sqlite3.Row | None:
    """"Most recently created lesion" (Phase 2 brief, decision 1):
    `VesselRepository.list_lesions` already returns rows
    `ORDER BY created_at, rowid` (ascending, `rowid`-tiebroken -- see
    that method's own docstring), so the latest lesion is simply the
    last element -- no second query, no new ordering mechanism, and no
    ambiguity on a `created_at` tie (plain `max(key=created_at)` would
    silently pick the *first* of two tied rows, the wrong one here).
    Multiple lesions are never combined; this is a selection, not an
    aggregation (multi-lesion aggregation is explicitly out of scope
    for this milestone)."""
    if not lesions:
        return None
    return lesions[-1]


def _select_latest_deployed_stent(stents: list[sqlite3.Row]) -> sqlite3.Row | None:
    """"Most recently created *deployed* stent" (Phase 2 brief,
    decision 4): a "planned" or "retrieved" stent is filtered out of
    `VesselRepository.list_stents`'s own `ORDER BY created_at, rowid`
    result, then the same "last element" selection
    `_select_latest_lesion` uses applies -- filtering preserves order,
    so the last remaining row is still the latest deployed one."""
    deployed = [row for row in stents if row["deployment_state"] == DEPLOYED_STATE]
    if not deployed:
        return None
    return deployed[-1]


def build_clinical_scenario_config(
    *,
    vessel_id: str,
    patient_id: str,
    procedure_id: str | None,
    vessels: VesselRepository,
) -> ClinicalScenarioResult:
    """The one transformation this module exists for:

        clinical vessel + lesion + stent  ->  ScenarioConfig

    Steps (Phase 2 brief order): load vessel, validate ownership, load
    lesions, select latest, load stents, select the latest deployed
    one, construct `ScenarioConfig`, enforce the length constraint,
    return a valid config. Raises `ClinicalOwnershipError` /
    `ClinicalConfigurationError` rather than ever fabricating a value
    or silently falling back to a preset scenario.
    """
    try:
        vessel = vessels.get_vessel(vessel_id)
    except VesselNotFoundError:
        raise ClinicalOwnershipError(f"unknown vessel id: {vessel_id!r}") from None

    validate_vessel_ownership(vessel, patient_id=patient_id, procedure_id=procedure_id)

    latest_lesion = _select_latest_lesion(vessels.list_lesions(vessel_id))
    latest_stent = _select_latest_deployed_stent(vessels.list_stents(vessel_id))

    if latest_lesion is not None:
        severity_pct = float(latest_lesion["severity_pct"])
        stenosis_length_mm = float(latest_lesion["length_mm"])
        validate_lesion_length(stenosis_length_mm, vessel["baseline_length_mm"])
    else:
        # Decision 2 (Phase 2 brief): no recorded lesion is a valid,
        # honest "healthy" clinical state -- zero stenosis effect,
        # never a fabricated lesion. `severity_pct=0` alone already
        # guarantees the stenosis has no effect on the simulation
        # (0% narrowing at any length); `length_mm` still has to
        # satisfy ScenarioConfig/ScenarioParams's own `> 0` and
        # `<= vessel_length_mm` bounds, so the smallest
        # architecture-consistent choice is the engine's own existing
        # default stenosis length, capped at the vessel's own length.
        severity_pct = 0.0
        stenosis_length_mm = min(ScenarioParams.stenosis_length_mm, float(vessel["baseline_length_mm"]))

    if latest_stent is not None:
        stent_present = True
        if latest_stent["effectiveness"] is not None:
            stent_effectiveness = float(latest_stent["effectiveness"])
            stent_effectiveness_source: Literal["clinical", "fallback"] | None = "clinical"
        else:
            # Decision 3: a deployed stent with no recorded
            # effectiveness uses the existing named fallback constant
            # (physics.stent.DEFAULT_STENT_EFFECTIVENESS = 0.85) --
            # never a newly-invented number -- and the source is
            # reported as "fallback", not "clinical", so a caller can
            # always tell the two apart.
            stent_effectiveness = DEFAULT_STENT_EFFECTIVENESS
            stent_effectiveness_source = "fallback"
    else:
        stent_present = False
        stent_effectiveness = None
        stent_effectiveness_source = None

    scenario_config = ScenarioConfig(
        id=f"clinical-vessel-{vessel_id}",
        label=f"Clinical: {vessel['name']}",
        vessel=VesselConfig(
            radius_mm=float(vessel["baseline_radius_mm"]),
            length_mm=float(vessel["baseline_length_mm"]),
        ),
        stenosis=StenosisConfig(severity_pct=severity_pct, length_mm=stenosis_length_mm),
        stent=StentConfig(present=stent_present, effectiveness=stent_effectiveness),
        # No clinical field captures heart rate or run duration; these
        # use the same simulator defaults the existing YAML presets are
        # themselves derived from (see backend.app.schemas.scenario's
        # module docstring) -- never a silently invented number.
        heart_rate_bpm=ScenarioParams.heart_rate_bpm,
        duration_s=ScenarioParams.duration_s,
        tags=["clinical"],
    )

    return ClinicalScenarioResult(
        scenario_config=scenario_config,
        lesion_id=latest_lesion["lesion_id"] if latest_lesion is not None else None,
        stent_id=latest_stent["stent_id"] if latest_stent is not None else None,
        stent_effectiveness_source=stent_effectiveness_source,
        progression=progression_spec_for_stent(latest_stent) if stent_present else None,
    )


def progression_spec_for_stent(stent: sqlite3.Row | None) -> ProgressionSpec | None:
    """The stent row's simulated progression, or `None` when it has none.
    Rows written before the progression columns existed read as NULL."""
    if stent is None:
        return None
    keys = stent.keys()
    if "progression_final_effectiveness" not in keys:
        return None
    final = stent["progression_final_effectiveness"]
    duration = stent["progression_duration_s"]
    start = stent["effectiveness"]
    if final is None or duration is None or start is None or not final < start:
        return None
    return ProgressionSpec(
        start_effectiveness=float(start),
        final_effectiveness=float(final),
        duration_s=float(duration),
        shape=stent["progression_shape"] or "linear",
    )
