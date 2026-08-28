"""Scenario configuration schema (Phase 5 Step 6A; Section 12:
"Scenario architecture").

Section 12's own worked example:

    scenario:
      id: severe-stenosis-stented
      label: "Severe stenosis, post-stent"
      vessel: { radius_mm: 3.0, length_mm: 40 }
      stenosis: { severity_pct: 80, location_frac: 0.5, length_mm: 6 }
      stent: { present: true, segment: stenosis,
               recovery_factor: 0.95, compliance_factor: 0.6 }
      heart_rate_bpm: 75
      duration_s: 10
      tags: [stenosis, stented, severe]

Two fields from that example have **no corresponding parameter
anywhere in the as-built Phase 2 physics model**, confirmed by direct
inspection (not assumed) before writing this schema -- see the Step 6A
report's "Scenario values" section for the full evidence trail:

- ``stenosis.location_frac``: the implemented model is an explicit
  "one lumped narrowed region... not a spatially resolved
  throat/entrance/exit geometry" (docs/mathematical_model.md, Section
  4 "Assumptions and simplifications") -- there is no
  position-along-vessel concept anywhere in
  ``simulation.stentguard_sim``. Omitted entirely, not fabricated.
- ``stent.recovery_factor`` / ``stent.compliance_factor``: Section
  11's original Equation 7 design (separate radius-recovery and
  wall-compliance factors) was never implemented. The actual Phase 2
  stent effect (``simulation.stentguard_sim.physics.stent.apply_stent``,
  documented explicitly in docs/mathematical_model.md as "a parameter
  substitution, not a separate model") is a single scalar,
  ``stent_effectiveness``, applied directly to the stenosis
  percentage: ``residual = pre_stent_pct * (1 - stent_effectiveness)``.
  This schema's ``StentConfig.effectiveness`` field reuses that actual
  parameter name/semantics instead of the two never-built factors --
  an adaptation, not an invented value, mirroring exactly how
  ``ml.stentguard_ml.experiment_record``'s own module docstring already
  documents an analogous "adapted here, documented rather than
  silently invented" substitution for a different architecture-vs-
  implementation gap.

Every numeric default actually used in ``config/scenarios/*.yaml`` is
sourced from ``simulation.stentguard_sim.parameters.ScenarioParams``'s
own field defaults and
``simulation.stentguard_sim.scenarios.presets.PRESET_STENOSIS_PERCENTAGE``/
``physics.stent.DEFAULT_STENT_EFFECTIVENESS`` -- see the YAML files'
own comments and the Step 6A report for the exact provenance of each
value. This module only defines the *shape*; it reads no file and
loads no scenario itself (that's ``backend.app.services.scenario_registry``).
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator


class VesselConfig(BaseModel):
    """Vessel geometry. Bounds mirror
    ``ScenarioParams.__post_init__``'s own checks (radius_mm > 0,
    length_mm > 0) -- reused, not reinvented."""

    model_config = ConfigDict(extra="forbid")

    radius_mm: float = Field(..., gt=0, description="Nominal (healthy) vessel radius, in mm.")
    length_mm: float = Field(..., gt=0, description="Vessel segment length, in mm.")


class StenosisConfig(BaseModel):
    """Stenosis geometry. ``severity_pct`` bound (``0 <= x < 100``)
    mirrors ``ScenarioParams.__post_init__``'s own
    ``stenosis_percentage`` check exactly -- 100% (complete occlusion)
    is explicitly out of scope for this reduced-order model."""

    model_config = ConfigDict(extra="forbid")

    severity_pct: float = Field(
        ..., ge=0, lt=100, description="Percent luminal diameter stenosis (synthetic labeling convention, not clinical)."
    )
    length_mm: float = Field(..., gt=0, description="Length of the lumped stenosis segment, in mm.")


class StentConfig(BaseModel):
    """Stent-effect configuration. ``effectiveness`` is the actual
    implemented ``physics.stent.apply_stent`` parameter (see this
    module's docstring for why it replaces Section 12's original
    ``recovery_factor``/``compliance_factor`` fields) -- required and
    bounded to ``[0, 1]`` (matching ``apply_stent``'s own validation)
    when ``present`` is true, and must be omitted when ``present`` is
    false."""

    model_config = ConfigDict(extra="forbid")

    present: bool = Field(..., description="Whether this scenario represents a post-stent configuration.")
    effectiveness: float | None = Field(
        None,
        ge=0,
        le=1,
        description=(
            "Fraction of pre-stent stenosis severity removed "
            "(physics.stent.apply_stent's stent_effectiveness). Required when "
            "present=true, must be omitted when present=false."
        ),
    )

    @model_validator(mode="after")
    def _effectiveness_matches_present(self) -> "StentConfig":
        if self.present and self.effectiveness is None:
            raise ValueError("stent.effectiveness is required when stent.present is true")
        if not self.present and self.effectiveness is not None:
            raise ValueError("stent.effectiveness must be omitted when stent.present is false")
        return self


class ScenarioConfig(BaseModel):
    """One complete, validated scenario configuration -- Section 12's
    schema, adapted per this module's docstring. ``id`` must match the
    YAML filename stem (enforced by the registry, not here, since this
    model has no notion of "which file it came from")."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., min_length=1, description="Stable scenario identifier (matches its YAML filename).")
    label: str = Field(..., min_length=1, description="Human-readable scenario name.")
    vessel: VesselConfig
    stenosis: StenosisConfig
    stent: StentConfig
    heart_rate_bpm: float = Field(..., gt=0, description="Heart rate driving the pulsatile waveform, in bpm.")
    duration_s: float = Field(..., gt=0, description="Simulation duration, in seconds.")
    tags: list[str] = Field(default_factory=list, description="Free-form categorization tags.")


class ScenarioSummary(BaseModel):
    """List-view summary for `GET /scenarios` -- `GET /scenarios/{id}`
    is where the full `ScenarioConfig` is returned; the list endpoint
    intentionally stays lean."""

    id: str
    label: str
    tags: list[str]

    @classmethod
    def from_config(cls, config: ScenarioConfig) -> "ScenarioSummary":
        return cls(id=config.id, label=config.label, tags=list(config.tags))


class ScenarioListResponse(BaseModel):
    scenarios: list[ScenarioSummary]
