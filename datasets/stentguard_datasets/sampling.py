"""Deterministic scenario sampling for Phase 3 dataset generation.

This module only produces fully-resolved, ready-to-simulate parameter
specifications -- it never calls the simulator, writes any files, or
generates a dataset (that is later Phase 3 steps). Given the same
``seed`` and ``sampling_index``, sampling is exactly reproducible.

Severity-class ranges and classification are never duplicated here:
they are imported from the actual Phase 2 implementation
(``simulation.stentguard_sim.scenarios``) so this module cannot drift
out of sync with the simulator's own labeling convention.
"""
from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass, fields

from simulation.stentguard_sim.parameters import ScenarioParams
from simulation.stentguard_sim.physics.stent import apply_stent
from simulation.stentguard_sim.scenarios import SEVERITY_CLASSES, classify_severity

# Only Moderate/Severe cases are eligible to seed a pre/post-stent pair.
STENT_ELIGIBLE_SEVERITY_CLASSES: tuple[str, ...] = ("moderate", "severe")

# --- Fixed (non-sampled) scenario parameters -------------------------------
FIXED_BLOOD_VISCOSITY_PA_S = 3.5e-3
FIXED_VESSEL_LENGTH_MM = 40.0
FIXED_STENOSIS_LENGTH_MM = 6.0
FIXED_DURATION_S = 10.0
FIXED_TIMESTEP_S = 0.01

# Preserve the actual Phase 2 ScenarioParams default rather than
# duplicating the literal, so this stays in sync if it ever changes.
FIXED_REFERENCE_PRESSURE_MMHG: float = ScenarioParams.__dataclass_fields__[
    "reference_pressure_mmhg"
].default


@dataclass(frozen=True)
class SamplingRanges:
    """Continuous-uniform sampling ranges for secondary scenario parameters."""

    heart_rate_bpm: tuple[float, float] = (60.0, 100.0)
    mean_flow_ml_s: tuple[float, float] = (1.5, 2.5)
    waveform_amplitude: tuple[float, float] = (0.3, 0.5)
    baseline_radius_mm: tuple[float, float] = (1.8, 2.2)
    stent_effectiveness: tuple[float, float] = (0.6, 0.95)


DEFAULT_SAMPLING_RANGES = SamplingRanges()


@dataclass(frozen=True)
class DatasetSizeSpec:
    standalone_runs: int
    stent_pairs: int


DATASET_SIZES: dict[str, DatasetSizeSpec] = {
    "small": DatasetSizeSpec(standalone_runs=40, stent_pairs=8),
    "medium": DatasetSizeSpec(standalone_runs=200, stent_pairs=40),
    "large": DatasetSizeSpec(standalone_runs=1000, stent_pairs=150),
}


@dataclass(frozen=True)
class ResolvedRunSpec:
    """A fully-resolved, ready-to-simulate scenario -- every field maps
    directly onto a ``ScenarioParams`` field (via ``as_scenario_kwargs``),
    plus the ``severity_class`` label for bookkeeping."""

    stenosis_percentage: float
    severity_class: str
    heart_rate_bpm: float
    mean_flow_ml_s: float
    waveform_amplitude: float
    baseline_radius_mm: float
    vessel_length_mm: float = FIXED_VESSEL_LENGTH_MM
    stenosis_length_mm: float = FIXED_STENOSIS_LENGTH_MM
    duration_s: float = FIXED_DURATION_S
    timestep_s: float = FIXED_TIMESTEP_S
    reference_pressure_mmhg: float = FIXED_REFERENCE_PRESSURE_MMHG
    blood_viscosity_pa_s: float = FIXED_BLOOD_VISCOSITY_PA_S

    def as_scenario_kwargs(self) -> dict[str, float]:
        """Every field except ``severity_class``, ready to pass straight
        into ``ScenarioParams(name=..., **as_scenario_kwargs())``."""
        return {f.name: getattr(self, f.name) for f in fields(self) if f.name != "severity_class"}


@dataclass(frozen=True)
class ResolvedStentPairSpec:
    """A pre/post-stent pair: the pre-stent run plus enough information
    to resolve the post-stent run via the actual Phase 2 stent-effect
    model (never a duplicated/reimplemented formula)."""

    pre: ResolvedRunSpec
    stent_effectiveness: float
    post_stenosis_percentage: float

    def post_as_scenario_kwargs(self) -> dict[str, float]:
        kwargs = self.pre.as_scenario_kwargs()
        kwargs["stenosis_percentage"] = self.post_stenosis_percentage
        return kwargs


def _seed_rng(seed: int, sampling_index: int, kind: str) -> random.Random:
    """Derive a fresh, deterministic local RNG from (seed, sampling_index,
    kind). Never touches the global `random` module state."""
    payload = f"{seed}:{sampling_index}:{kind}".encode("utf-8")
    digest = hashlib.sha256(payload).digest()
    integer_seed = int.from_bytes(digest[:8], "big")
    return random.Random(integer_seed)


def _sample_stenosis_in_class(rng: random.Random, severity_class: str) -> float:
    low, high = SEVERITY_CLASSES[severity_class]
    stenosis_percentage = rng.uniform(low, high)
    assert classify_severity(stenosis_percentage) == severity_class
    return stenosis_percentage


def _sample_secondary_params(rng: random.Random, ranges: SamplingRanges) -> dict[str, float]:
    return {
        "heart_rate_bpm": rng.uniform(*ranges.heart_rate_bpm),
        "mean_flow_ml_s": rng.uniform(*ranges.mean_flow_ml_s),
        "waveform_amplitude": rng.uniform(*ranges.waveform_amplitude),
        "baseline_radius_mm": rng.uniform(*ranges.baseline_radius_mm),
    }


def sample_standalone_run(
    seed: int,
    sampling_index: int,
    ranges: SamplingRanges = DEFAULT_SAMPLING_RANGES,
) -> ResolvedRunSpec:
    """Sample one standalone run, uniform over the four severity classes
    with equal target probability, secondary parameters independent of
    severity."""
    rng = _seed_rng(seed, sampling_index, kind="standalone")
    severity_class = rng.choice(tuple(SEVERITY_CLASSES.keys()))
    stenosis_percentage = _sample_stenosis_in_class(rng, severity_class)
    secondary = _sample_secondary_params(rng, ranges)
    return ResolvedRunSpec(
        stenosis_percentage=stenosis_percentage,
        severity_class=severity_class,
        **secondary,
    )


def sample_stent_pair(
    seed: int,
    sampling_index: int,
    ranges: SamplingRanges = DEFAULT_SAMPLING_RANGES,
) -> ResolvedStentPairSpec:
    """Sample one pre/post-stent pair. The pre-stent severity class is
    restricted to Moderate/Severe; the post-stent stenosis is resolved via
    the real Phase 2 ``apply_stent`` transform, never reimplemented."""
    rng = _seed_rng(seed, sampling_index, kind="stent_pair")
    severity_class = rng.choice(STENT_ELIGIBLE_SEVERITY_CLASSES)
    stenosis_percentage = _sample_stenosis_in_class(rng, severity_class)
    secondary = _sample_secondary_params(rng, ranges)
    stent_effectiveness = rng.uniform(*ranges.stent_effectiveness)
    pre = ResolvedRunSpec(
        stenosis_percentage=stenosis_percentage,
        severity_class=severity_class,
        **secondary,
    )
    post_stenosis_percentage = apply_stent(stenosis_percentage, stent_effectiveness)
    return ResolvedStentPairSpec(
        pre=pre,
        stent_effectiveness=stent_effectiveness,
        post_stenosis_percentage=post_stenosis_percentage,
    )


def sample_standalone_batch(
    seed: int,
    count: int,
    start_index: int = 0,
    ranges: SamplingRanges = DEFAULT_SAMPLING_RANGES,
) -> list[ResolvedRunSpec]:
    return [sample_standalone_run(seed, start_index + i, ranges) for i in range(count)]


def sample_stent_pair_batch(
    seed: int,
    count: int,
    start_index: int = 0,
    ranges: SamplingRanges = DEFAULT_SAMPLING_RANGES,
) -> list[ResolvedStentPairSpec]:
    return [sample_stent_pair(seed, start_index + i, ranges) for i in range(count)]


def sample_dataset_specs(
    seed: int,
    size: str,
    ranges: SamplingRanges = DEFAULT_SAMPLING_RANGES,
) -> tuple[list[ResolvedRunSpec], list[ResolvedStentPairSpec]]:
    """Sample the (standalone_runs, stent_pairs) scenario specs for one of
    the supported dataset sizes ("small" | "medium" | "large"). Produces
    scenario specifications only -- does not run the simulator or write
    any dataset."""
    spec = DATASET_SIZES[size]
    standalone = sample_standalone_batch(seed, spec.standalone_runs, ranges=ranges)
    pairs = sample_stent_pair_batch(seed, spec.stent_pairs, ranges=ranges)
    return standalone, pairs
