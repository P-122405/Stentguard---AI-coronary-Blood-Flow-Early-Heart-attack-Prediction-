"""Deterministic identity (run_id / case_id) and metadata-record helpers
for Phase 3 datasets.

No randomness: identity is a pure function of (seed, sampling_index,
resolved parameters). No dataset generation happens here -- this module
only builds identifiers and metadata dict records for rows that a later
Phase 3 step will produce.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

from simulation.stentguard_sim.results import MODEL_VERSION

# The Phase 2 simulation engine's own version -- never duplicated/guessed.
SIM_ENGINE_VERSION = MODEL_VERSION

# This dataset-sampling/manifest package's own version.
GENERATOR_VERSION = "stentguard-datasets-0.1.0"

# Schema/spec version for the three dataset layers defined in schema.py.
DATASET_SCHEMA_VERSION = "0.1.0"

_RUN_ID_LENGTH = 16
_CASE_ID_LENGTH = 16


def compute_run_id(seed: int, sampling_index: int, resolved_parameters: Mapping[str, Any]) -> str:
    """Deterministic, opaque run identity:
    sha256(seed, sampling_index, sorted resolved parameters)[:16].

    Never encodes severity or stenosis directly in the ID -- it is only
    recoverable by re-hashing the same inputs.
    """
    payload = {
        "seed": seed,
        "sampling_index": sampling_index,
        "parameters": {key: resolved_parameters[key] for key in sorted(resolved_parameters)},
    }
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    return digest[:_RUN_ID_LENGTH]


def compute_case_id(anchor_run_id: str) -> str:
    """Deterministic case identity, derived from a pre-stent (or
    standalone) run's own run_id. A pre/post-stent pair shares one
    case_id by both being derived from the *pre-stent* run_id; a
    standalone run is its own anchor."""
    digest = hashlib.sha256(f"case:{anchor_run_id}".encode("utf-8")).hexdigest()
    return digest[:_CASE_ID_LENGTH]


def utc_now_iso() -> str:
    """Current UTC timestamp for `generated_at`. Metadata only -- never
    an input to run_id/case_id, so it cannot make identity non-deterministic."""
    return datetime.now(timezone.utc).isoformat()


def build_run_metadata(
    *,
    run_id: str,
    case_id: str,
    stent_state: str,
    stenosis_percentage: float,
    severity_class: str,
    pre_stent_stenosis_percentage: float | None,
    stent_effectiveness: float | None,
    resistance_total_pa_s_m3: float | None,
    effective_radius_m: float | None,
    effective_area_m2: float | None,
    heart_rate_bpm: float,
    mean_flow_ml_s: float,
    baseline_radius_mm: float,
    waveform_amplitude: float,
    vessel_length_mm: float,
    stenosis_length_mm: float,
    blood_viscosity_pa_s: float,
    reference_pressure_mmhg: float,
    seed: int,
    sampling_index: int,
    dataset_version: str = DATASET_SCHEMA_VERSION,
    split: str | None = None,
    sim_engine_version: str = SIM_ENGINE_VERSION,
    generator_version: str = GENERATOR_VERSION,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Build one metadata record matching `schema.METADATA_COLUMNS`
    exactly. Preserves everything needed to reproduce the scenario
    (seed, sampling_index, and every resolved scenario parameter)."""
    return {
        "run_id": run_id,
        "case_id": case_id,
        "stent_state": stent_state,
        "stenosis_percentage": stenosis_percentage,
        "severity_class": severity_class,
        "pre_stent_stenosis_percentage": pre_stent_stenosis_percentage,
        "stent_effectiveness": stent_effectiveness,
        "resistance_total_pa_s_m3": resistance_total_pa_s_m3,
        "effective_radius_m": effective_radius_m,
        "effective_area_m2": effective_area_m2,
        "heart_rate_bpm": heart_rate_bpm,
        "mean_flow_ml_s": mean_flow_ml_s,
        "baseline_radius_mm": baseline_radius_mm,
        "waveform_amplitude": waveform_amplitude,
        "vessel_length_mm": vessel_length_mm,
        "stenosis_length_mm": stenosis_length_mm,
        "blood_viscosity_pa_s": blood_viscosity_pa_s,
        "reference_pressure_mmhg": reference_pressure_mmhg,
        "sim_engine_version": sim_engine_version,
        "generator_version": generator_version,
        "dataset_version": dataset_version,
        "seed": seed,
        "sampling_index": sampling_index,
        "generated_at": generated_at,
        "split": split,
    }
