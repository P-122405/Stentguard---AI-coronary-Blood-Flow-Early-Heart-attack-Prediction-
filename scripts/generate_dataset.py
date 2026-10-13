"""Phase 3 dataset-generation CLI/orchestrator.

Wires together the already-approved Step 2-4 dataset modules --
sampling.py, manifest.py, windowing.py, features.py, splitting.py,
validation.py, schema.py -- with the real Phase 2 simulator
(`simulation.stentguard_sim.scenarios`) to produce an in-memory Phase 3
dataset: metadata records, raw trajectory records, feature records,
and a case-level train/val/test split.

The simulator is called as a library (`simulate` / `simulate_after_stent`)
and is never reimplemented or modified -- every physical quantity in
this file comes straight out of a `SimulationResult`.

`generate_dataset()` is a pure, in-memory function (no filesystem
writes) so it is directly testable independent of persistence.
`write_dataset()` (Phase 3 Step 8) persists an already-generated
dataset to data/generated/ + data/processed/ + experiments/ (Parquet
for the raw/feature tables via pyarrow, JSON via stdlib for metadata
and the experiment manifest) -- see docs/STENTGUARD_ARCHITECTURE_DRAFT.md
Sections 14/30. pyarrow is imported lazily inside `write_dataset()`
only, so in-memory generation/validation/tests never require it to be
installed. The CLI only calls `write_dataset()` when `--write` is
passed; omitting it runs generation + validation entirely in memory.

Post-stent (9, 10) severity gap: Phase 2's `classify_severity()` has an
intentional unclassified gap between "healthy" (0-9) and "mild"
(10-49) -- see simulation/stentguard_sim/scenarios/presets.py. A
continuous post-stent residual (`apply_stent` output) can land in that
gap purely by chance, even though the pre-stent stenosis never can (it
is always sampled directly inside a class range). This module never
relabels, clamps, or invents a threshold to work around that: see
`_resample_stent_effectiveness_until_classifiable` below, which
deterministically rejects a proposed `stent_effectiveness` draw whose
residual is unclassifiable and resamples a new one from a seeded RNG
scoped to (seed, sampling_index, attempt), leaving the pre-stent draw
and every other parameter untouched.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    # Bare script invocation (`python scripts/generate_dataset.py`) puts
    # scripts/ -- not the repo root -- at sys.path[0], so the top-level
    # `datasets`/`simulation` packages aren't importable. `python -m
    # scripts.generate_dataset` doesn't hit this (repo root is already
    # sys.path[0] as the cwd running the -m invocation), so this is a
    # no-op there. Inserted before the local package imports below so it
    # takes effect for them.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from datasets.stentguard_datasets.features import (
    extract_features_from_result,
    simulation_result_to_signal_map,
)
from datasets.stentguard_datasets.manifest import (
    DATASET_SCHEMA_VERSION,
    GENERATOR_VERSION,
    SIM_ENGINE_VERSION,
    build_run_metadata,
    compute_case_id,
    compute_run_id,
    utc_now_iso,
)
from datasets.stentguard_datasets.sampling import (
    DATASET_SIZES,
    DEFAULT_SAMPLING_RANGES,
    ResolvedStentPairSpec,
    SamplingRanges,
    sample_standalone_run,
    sample_stent_pair,
)
from datasets.stentguard_datasets.splitting import (
    DEFAULT_TEST_FRACTION,
    DEFAULT_TRAIN_FRACTION,
    DEFAULT_VAL_FRACTION,
    STENT_STATE_POST,
    STENT_STATE_PRE,
    STENT_STATE_STANDALONE,
    assign_splits,
    run_id_to_split_map,
    with_split_column,
)
from datasets.stentguard_datasets.validation import validate_dataset
from simulation.stentguard_sim.physics.stent import apply_stent
from simulation.stentguard_sim.results import SimulationResult
from simulation.stentguard_sim.scenarios import classify_severity, simulate, simulate_after_stent

# Small/medium/large validated purely against sampling.DATASET_SIZES --
# never a second, hand-maintained list of sizes here.
DEFAULT_SIZE = "small"

# See module docstring. Gap-collision probability per draw is a few
# percent at worst (a 1-percentage-point-wide gap against a
# multi-percentage-point-wide residual range); the probability of
# hitting it on every one of MAX attempts in a row is astronomically
# small, so this is a safety bound, not an expected code path.
MAX_STENT_RESAMPLE_ATTEMPTS = 100

# validation.DEFAULT_CLASS_BALANCE_TOLERANCE (0.10) assumes a
# standalone-only population sampled uniformly across 4 classes. This
# generator's runs also include stent-pair pre/post rows, which are
# restricted to moderate/severe pre-stent and skew lower post-stent --
# a wider default tolerance avoids that expected, honest skew being
# reported as a validation failure.
DEFAULT_GENERATOR_CLASS_BALANCE_TOLERANCE = 0.20

# experiments/ is written as a SIBLING of --output-root (output_root.parent
# / EXPERIMENTS_DIRNAME), not nested under it -- matching the approved
# directory structure, where experiments/ sits next to data/, not inside
# it. With the default --output-root=Path("data"), that resolves to the
# real top-level experiments/ directory; passing a --output-root under a
# tmp_path (as tests do) keeps the whole persistence layer -- data/ and
# experiments/ alike -- fully isolated together.
EXPERIMENTS_DIRNAME = "experiments"


@dataclass
class GeneratedDataset:
    """In-memory result of `generate_dataset()`. Nothing here is
    written to disk -- see module docstring."""

    size: str
    seed: int
    dataset_version: str
    metadata: list[dict[str, Any]] = field(default_factory=list)
    raw: list[dict[str, Any]] = field(default_factory=list)
    features: list[dict[str, Any]] = field(default_factory=list)
    case_splits: dict[str, str] = field(default_factory=dict)


def generate_dataset(
    size: str,
    seed: int,
    ranges: SamplingRanges = DEFAULT_SAMPLING_RANGES,
    dataset_version: str = DATASET_SCHEMA_VERSION,
    train_fraction: float = DEFAULT_TRAIN_FRACTION,
    val_fraction: float = DEFAULT_VAL_FRACTION,
    test_fraction: float = DEFAULT_TEST_FRACTION,
    class_balance_tolerance: float = DEFAULT_GENERATOR_CLASS_BALANCE_TOLERANCE,
    validate: bool = True,
    scenario_overrides: Mapping[str, float] | None = None,
) -> GeneratedDataset:
    """Generate one Phase 3 dataset entirely in memory: sample every
    scenario (sampling.py), run the real Phase 2 simulator for each,
    build raw/feature records (windowing.py/features.py), attach
    metadata (manifest.py), assign a case-level split (splitting.py),
    and validate the result (validation.py) before returning it.

    `scenario_overrides` is a testing knob only (e.g. shrinking
    duration_s/timestep_s so tests don't need to simulate a full 10s
    run) -- real generation should leave it None so the approved Step 2
    fixed parameter values (sampling.py) are used unmodified.

    Raises ValueError for an unknown `size`, RuntimeError if any single
    simulation fails or the generated run count doesn't match what was
    requested, and DatasetValidationError if `validate=True` and the
    generated dataset fails validation. Never silently generates a
    partial or invalid dataset.
    """
    if size not in DATASET_SIZES:
        raise ValueError(f"unknown size {size!r}; expected one of {sorted(DATASET_SIZES)}")
    size_spec = DATASET_SIZES[size]
    overrides = dict(scenario_overrides or {})

    metadata: list[dict[str, Any]] = []
    raw: list[dict[str, Any]] = []
    features: list[dict[str, Any]] = []

    for sampling_index in range(size_spec.standalone_runs):
        run_metadata, run_raw, run_features = _generate_standalone_run(
            seed, sampling_index, ranges, dataset_version, overrides
        )
        metadata.append(run_metadata)
        raw.extend(run_raw)
        features.extend(run_features)

    for sampling_index in range(size_spec.stent_pairs):
        (
            pre_metadata,
            pre_raw,
            pre_features,
            post_metadata,
            post_raw,
            post_features,
        ) = _generate_stent_pair(seed, sampling_index, ranges, dataset_version, overrides)
        metadata.extend([pre_metadata, post_metadata])
        raw.extend(pre_raw)
        raw.extend(post_raw)
        features.extend(pre_features)
        features.extend(post_features)

    expected_run_count = size_spec.standalone_runs + 2 * size_spec.stent_pairs
    if len(metadata) != expected_run_count:
        raise RuntimeError(
            f"internal error: generated {len(metadata)} metadata records, expected "
            f"{expected_run_count} for size={size!r} (do not silently reduce dataset size)"
        )

    case_splits = assign_splits(
        metadata,
        seed,
        train_fraction=train_fraction,
        val_fraction=val_fraction,
        test_fraction=test_fraction,
    )
    metadata = with_split_column(metadata, case_splits, key="case_id")
    # raw/feature rows are deliberately NOT stamped with a 'split' key:
    # schema.RAW_COLUMNS / schema.FEATURE_COLUMNS have no such column,
    # and validation.check_required_raw_columns/check_required_feature_columns
    # do an EXACT column-set match that an extra 'split' key would fail.
    # Split membership for any raw/feature row is still fully and
    # unambiguously determined via its run_id -> metadata['split']
    # (run_id_to_split_map below) -- the same "propagate the split"
    # guarantee, without breaking the approved schema/leakage checks.
    run_splits = run_id_to_split_map(metadata, case_splits)
    assert set(run_splits) >= {r["run_id"] for r in raw} | {r["run_id"] for r in features}

    if validate:
        validate_dataset(
            metadata,
            raw_records=raw,
            feature_records=features,
            class_balance_tolerance=class_balance_tolerance,
            expected_run_count=expected_run_count,
        )

    return GeneratedDataset(
        size=size,
        seed=seed,
        dataset_version=dataset_version,
        metadata=metadata,
        raw=raw,
        features=features,
        case_splits=case_splits,
    )


def _generate_standalone_run(
    seed: int,
    sampling_index: int,
    ranges: SamplingRanges,
    dataset_version: str,
    overrides: Mapping[str, float],
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    spec = sample_standalone_run(seed, sampling_index, ranges)
    scenario_kwargs = dict(spec.as_scenario_kwargs())
    scenario_kwargs.update(overrides)

    run_id = compute_run_id(seed, sampling_index, scenario_kwargs)
    case_id = compute_case_id(run_id)

    result = _simulate_or_raise(
        lambda: simulate(name=f"standalone-{sampling_index}", **scenario_kwargs),
        context=f"standalone run sampling_index={sampling_index} (run_id={run_id})",
    )

    run_metadata = build_run_metadata(
        run_id=run_id,
        case_id=case_id,
        stent_state=STENT_STATE_STANDALONE,
        stenosis_percentage=spec.stenosis_percentage,
        severity_class=spec.severity_class,
        pre_stent_stenosis_percentage=None,
        stent_effectiveness=None,
        resistance_total_pa_s_m3=result.parameters.resistance_total_pa_s_m3,
        effective_radius_m=result.parameters.effective_radius_m,
        effective_area_m2=result.parameters.effective_area_m2,
        heart_rate_bpm=scenario_kwargs["heart_rate_bpm"],
        mean_flow_ml_s=scenario_kwargs["mean_flow_ml_s"],
        baseline_radius_mm=scenario_kwargs["baseline_radius_mm"],
        waveform_amplitude=scenario_kwargs["waveform_amplitude"],
        vessel_length_mm=scenario_kwargs["vessel_length_mm"],
        stenosis_length_mm=scenario_kwargs["stenosis_length_mm"],
        blood_viscosity_pa_s=scenario_kwargs["blood_viscosity_pa_s"],
        reference_pressure_mmhg=scenario_kwargs["reference_pressure_mmhg"],
        seed=seed,
        sampling_index=sampling_index,
        dataset_version=dataset_version,
        generated_at=utc_now_iso(),
    )
    return run_metadata, _build_raw_records(run_id, result), extract_features_from_result(result, run_id=run_id)


def _generate_stent_pair(
    seed: int,
    sampling_index: int,
    ranges: SamplingRanges,
    dataset_version: str,
    overrides: Mapping[str, float],
) -> tuple[
    dict[str, Any],
    list[dict[str, Any]],
    list[dict[str, Any]],
    dict[str, Any],
    list[dict[str, Any]],
    list[dict[str, Any]],
]:
    pair = sample_stent_pair(seed, sampling_index, ranges)
    accepted_effectiveness, accepted_post_stenosis, attempts = (
        _resample_stent_effectiveness_until_classifiable(
            pair.pre.stenosis_percentage,
            seed,
            sampling_index,
            pair.stent_effectiveness,
            ranges,
        )
    )
    if attempts > 0:
        pair = ResolvedStentPairSpec(
            pre=pair.pre,
            stent_effectiveness=accepted_effectiveness,
            post_stenosis_percentage=accepted_post_stenosis,
        )

    pre_kwargs = dict(pair.pre.as_scenario_kwargs())
    pre_kwargs.update(overrides)
    pre_run_id = compute_run_id(seed, sampling_index, pre_kwargs)
    case_id = compute_case_id(pre_run_id)

    pre_result = _simulate_or_raise(
        lambda: simulate(name=f"pre-stent-{sampling_index}", **pre_kwargs),
        context=f"pre-stent run sampling_index={sampling_index} (run_id={pre_run_id})",
    )

    pre_metadata = build_run_metadata(
        run_id=pre_run_id,
        case_id=case_id,
        stent_state=STENT_STATE_PRE,
        stenosis_percentage=pair.pre.stenosis_percentage,
        severity_class=pair.pre.severity_class,
        pre_stent_stenosis_percentage=None,
        stent_effectiveness=pair.stent_effectiveness,
        resistance_total_pa_s_m3=pre_result.parameters.resistance_total_pa_s_m3,
        effective_radius_m=pre_result.parameters.effective_radius_m,
        effective_area_m2=pre_result.parameters.effective_area_m2,
        heart_rate_bpm=pre_kwargs["heart_rate_bpm"],
        mean_flow_ml_s=pre_kwargs["mean_flow_ml_s"],
        baseline_radius_mm=pre_kwargs["baseline_radius_mm"],
        waveform_amplitude=pre_kwargs["waveform_amplitude"],
        vessel_length_mm=pre_kwargs["vessel_length_mm"],
        stenosis_length_mm=pre_kwargs["stenosis_length_mm"],
        blood_viscosity_pa_s=pre_kwargs["blood_viscosity_pa_s"],
        reference_pressure_mmhg=pre_kwargs["reference_pressure_mmhg"],
        seed=seed,
        sampling_index=sampling_index,
        dataset_version=dataset_version,
        generated_at=utc_now_iso(),
    )
    pre_raw = _build_raw_records(pre_run_id, pre_result)
    pre_features = extract_features_from_result(pre_result, run_id=pre_run_id)

    # Post-stent run: the real simulate_after_stent() -- takes the
    # PRE stenosis + the ACCEPTED stent_effectiveness and re-derives
    # the residual internally via the real apply_stent(), never a
    # duplicated formula.
    post_overrides = {k: v for k, v in pre_kwargs.items() if k != "stenosis_percentage"}
    post_kwargs = dict(post_overrides)
    post_kwargs["stenosis_percentage"] = pair.post_stenosis_percentage
    post_run_id = compute_run_id(seed, sampling_index, post_kwargs)

    post_result = _simulate_or_raise(
        lambda: simulate_after_stent(
            pair.pre.stenosis_percentage,
            stent_effectiveness=pair.stent_effectiveness,
            name=f"post-stent-{sampling_index}",
            **post_overrides,
        ),
        context=f"post-stent run sampling_index={sampling_index} (run_id={post_run_id})",
    )

    if post_result.scenario.stenosis_percentage != pair.post_stenosis_percentage:
        # Should be unreachable: simulate_after_stent() calls the same
        # apply_stent() we already used to accept this draw. Guards
        # against silently proceeding with mismatched identity/metadata
        # if that ever stops being true.
        raise RuntimeError(
            "internal error: simulate_after_stent() residual "
            f"{post_result.scenario.stenosis_percentage!r} does not match the accepted "
            f"post_stenosis_percentage {pair.post_stenosis_percentage!r} "
            f"(sampling_index={sampling_index})"
        )
    post_severity_class = classify_severity(post_result.scenario.stenosis_percentage)

    post_metadata = build_run_metadata(
        run_id=post_run_id,
        case_id=case_id,
        stent_state=STENT_STATE_POST,
        stenosis_percentage=post_result.scenario.stenosis_percentage,
        severity_class=post_severity_class,
        pre_stent_stenosis_percentage=pair.pre.stenosis_percentage,
        stent_effectiveness=pair.stent_effectiveness,
        resistance_total_pa_s_m3=post_result.parameters.resistance_total_pa_s_m3,
        effective_radius_m=post_result.parameters.effective_radius_m,
        effective_area_m2=post_result.parameters.effective_area_m2,
        heart_rate_bpm=pre_kwargs["heart_rate_bpm"],
        mean_flow_ml_s=pre_kwargs["mean_flow_ml_s"],
        baseline_radius_mm=pre_kwargs["baseline_radius_mm"],
        waveform_amplitude=pre_kwargs["waveform_amplitude"],
        vessel_length_mm=pre_kwargs["vessel_length_mm"],
        stenosis_length_mm=pre_kwargs["stenosis_length_mm"],
        blood_viscosity_pa_s=pre_kwargs["blood_viscosity_pa_s"],
        reference_pressure_mmhg=pre_kwargs["reference_pressure_mmhg"],
        seed=seed,
        sampling_index=sampling_index,
        dataset_version=dataset_version,
        generated_at=utc_now_iso(),
    )
    post_raw = _build_raw_records(post_run_id, post_result)
    post_features = extract_features_from_result(post_result, run_id=post_run_id)

    return pre_metadata, pre_raw, pre_features, post_metadata, post_raw, post_features


def _resample_stent_effectiveness_until_classifiable(
    pre_stenosis_percentage: float,
    seed: int,
    sampling_index: int,
    initial_stent_effectiveness: float,
    ranges: SamplingRanges = DEFAULT_SAMPLING_RANGES,
    max_attempts: int = MAX_STENT_RESAMPLE_ATTEMPTS,
) -> tuple[float, float, int]:
    """Given a FIXED pre-stent stenosis and a proposed stent_effectiveness
    draw, return (accepted_stent_effectiveness, accepted_post_stenosis_percentage,
    attempts_used) such that the residual is classifiable under the real
    Phase 2 `classify_severity()`.

    classify_severity() has an unclassified gap in (9, 10) between
    "healthy" and "mild" (simulation/stentguard_sim/scenarios/presets.py).
    A continuous residual can land there purely by chance. When it does,
    this deterministically REJECTS that stent_effectiveness draw --
    never relabels/clamps the residual -- and resamples a new
    stent_effectiveness from a seeded RNG scoped to
    (seed, sampling_index, attempt). pre_stenosis_percentage, and every
    other pair parameter, is never touched.
    """
    stent_effectiveness = initial_stent_effectiveness
    for attempt in range(max_attempts):
        # apply_stent() is the real Phase 2 stent-effect transform
        # (simulation.stentguard_sim.physics.stent), never reimplemented.
        post_stenosis_percentage = apply_stent(pre_stenosis_percentage, stent_effectiveness)
        try:
            classify_severity(post_stenosis_percentage)
        except ValueError:
            stent_effectiveness = _retry_rng(seed, sampling_index, attempt).uniform(
                *ranges.stent_effectiveness
            )
            continue
        return stent_effectiveness, post_stenosis_percentage, attempt

    raise RuntimeError(
        "could not sample a classifiable post-stent residual for "
        f"sampling_index={sampling_index} after {max_attempts} attempts "
        f"(pre_stenosis_percentage={pre_stenosis_percentage!r}); this should be "
        "astronomically unlikely -- investigate rather than raising max_attempts"
    )


def _retry_rng(seed: int, sampling_index: int, attempt: int) -> random.Random:
    """Deterministic local RNG for one stent-effectiveness resample
    attempt. Never touches the global `random` module state -- same
    convention as sampling.py's own `_seed_rng`."""
    payload = f"{seed}:{sampling_index}:stent_gap_retry:{attempt}".encode("utf-8")
    digest = hashlib.sha256(payload).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def _build_raw_records(run_id: str, result: SimulationResult) -> list[dict[str, Any]]:
    """Layer 1 raw trajectory rows (schema.RAW_COLUMNS), reusing
    features.py's own SimulationResult adapter -- never a second,
    duplicated field mapping."""
    signal_map = simulation_result_to_signal_map(result)
    return [
        {
            "run_id": run_id,
            "t": t,
            "flow_ml_s": signal_map["flow_ml_s"][i],
            "pressure_mmhg": signal_map["pressure_mmhg"][i],
            "pressure_drop_total_mmhg": signal_map["pressure_drop_total_mmhg"][i],
            "pressure_drop_baseline_mmhg": signal_map["pressure_drop_baseline_mmhg"][i],
            "pressure_drop_stenosis_extra_mmhg": signal_map["pressure_drop_stenosis_extra_mmhg"][i],
            "velocity_baseline_m_s": signal_map["velocity_baseline_m_s"][i],
            "velocity_stenosis_m_s": signal_map["velocity_stenosis_m_s"][i],
        }
        for i, t in enumerate(result.time)
    ]


def _simulate_or_raise(run: Callable[[], SimulationResult], context: str) -> SimulationResult:
    """Call the real Phase 2 simulator; on any failure, raise a
    RuntimeError that names the sampling_index/run context rather than
    silently continuing (or letting a requested run count be
    under-reported)."""
    try:
        return run()
    except Exception as exc:  # noqa: BLE001 -- deliberately broad: any simulator failure must abort generation
        raise RuntimeError(f"simulation failed for {context}: {exc}") from exc


def write_dataset(
    dataset: GeneratedDataset, output_root: Path, record_experiment: bool = True
) -> dict[str, Path]:
    """Persist an already-generated in-memory `dataset` to disk, per
    docs/STENTGUARD_ARCHITECTURE_DRAFT.md Sections 14/30/31 and the
    approved Phase 3 Step 8 layout:

        <output_root>/generated/<dataset_version>/<size>_seed<seed>/raw.parquet
        <output_root>/processed/<dataset_version>/<size>_seed<seed>/features.parquet
        <output_root>/processed/<dataset_version>/<size>_seed<seed>/metadata.json
        <output_root.parent>/experiments/exp_<dataset_version>_<size>_seed<seed>/manifest.json

    (with the default --output-root=Path("data"), experiments/ lands at
    the real top-level experiments/ directory, sibling to data/.)

    This function only serializes the already-generated `dataset` --
    it never resamples, re-simulates, re-windows, re-splits, or
    re-validates anything; call `generate_dataset()` first.

    Layer 1 (raw trajectory) and Layer 2 (features) are written as
    Parquet via pyarrow (imported lazily here so the rest of this
    module -- generation, validation, in-memory tests -- never
    requires pyarrow to be installed). Layer 3 (metadata) and the
    experiment manifest/generation-summary are plain JSON (stdlib
    only), per the existing dataset_version/generator_version
    mechanism -- no second versioning scheme is introduced.

    Never writes to data/raw/ (that directory is reserved for a future
    optional public-dataset ingestion path, per the architecture doc,
    and is untouched by synthetic generation).
    """
    import pyarrow as pa
    import pyarrow.parquet as pq

    generation_slug = f"{dataset.size}_seed{dataset.seed}"
    experiment_id = f"exp_{dataset.dataset_version}_{generation_slug}"

    generated_dir = output_root / "generated" / dataset.dataset_version / generation_slug
    processed_dir = output_root / "processed" / dataset.dataset_version / generation_slug
    experiment_dir = output_root.parent / EXPERIMENTS_DIRNAME / experiment_id

    generated_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)
    if record_experiment:
        experiment_dir.mkdir(parents=True, exist_ok=True)

    raw_path = generated_dir / "raw.parquet"
    features_path = processed_dir / "features.parquet"
    metadata_path = processed_dir / "metadata.json"
    manifest_path = experiment_dir / "manifest.json"

    pq.write_table(pa.Table.from_pylist(dataset.raw), raw_path)
    pq.write_table(pa.Table.from_pylist(dataset.features), features_path)

    with metadata_path.open("w") as f:
        json.dump(dataset.metadata, f, indent=2)

    counts_by_state = Counter(r["stent_state"] for r in dataset.metadata)
    manifest = {
        "experiment_id": experiment_id,
        "created_at": utc_now_iso(),
        "description": f"Phase 3 {dataset.size!r} dataset generation, seed={dataset.seed}",
        "sim_engine_version": SIM_ENGINE_VERSION,
        "generator_version": GENERATOR_VERSION,
        "dataset_version": dataset.dataset_version,
        "seed": dataset.seed,
        "size": dataset.size,
        "counts": {
            "total_runs": len(dataset.metadata),
            "standalone_runs": counts_by_state.get(STENT_STATE_STANDALONE, 0),
            "pre_stent_runs": counts_by_state.get(STENT_STATE_PRE, 0),
            "post_stent_runs": counts_by_state.get(STENT_STATE_POST, 0),
            "unique_cases": len(dataset.case_splits),
            "raw_rows": len(dataset.raw),
            "feature_rows": len(dataset.features),
        },
        "severity_distribution": dict(Counter(r["severity_class"] for r in dataset.metadata)),
        "split_case_counts": dict(Counter(dataset.case_splits.values())),
        "artifacts": {
            "raw_parquet": raw_path.as_posix(),
            "features_parquet": features_path.as_posix(),
            "metadata_json": metadata_path.as_posix(),
        },
    }
    paths = {
        "raw": raw_path,
        "features": features_path,
        "metadata": metadata_path,
    }
    if record_experiment:
        with manifest_path.open("w") as f:
            json.dump(manifest, f, indent=2)
        paths["manifest"] = manifest_path
    return paths


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="generate_dataset.py",
        description=(
            "Generate a Phase 3 StentGuard synthetic dataset (metadata + raw "
            "trajectory + features + train/val/test split) in memory."
        ),
    )
    parser.add_argument(
        "--size",
        choices=sorted(DATASET_SIZES),
        default=DEFAULT_SIZE,
        help=f"Dataset size preset (default: {DEFAULT_SIZE!r}).",
    )
    parser.add_argument("--seed", type=int, required=True, help="Deterministic sampling seed.")
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path("data"),
        help=(
            "The data/ root under which generated/ and processed/ are written "
            "(only used with --write). experiments/ is written as a sibling "
            "of this directory (output-root.parent/experiments/)."
        ),
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help=(
            "Persist the generated dataset to --output-root (Parquet for raw "
            "trajectory/features, JSON for metadata) plus one experiment "
            "manifest under experiments/. Omit for in-memory generation only."
        ),
    )
    parser.add_argument(
        "--no-experiment-record",
        action="store_true",
        help=(
            "With --write, do not write the experiment manifest under experiments/ "
            "(the tracked record). The launcher uses this so a first run leaves "
            "tracked files unchanged."
        ),
    )
    parser.add_argument(
        "--class-balance-tolerance",
        type=float,
        default=DEFAULT_GENERATOR_CLASS_BALANCE_TOLERANCE,
        help="Absolute class-balance tolerance passed to validation.validate_dataset.",
    )
    parser.add_argument(
        "--skip-validation",
        action="store_true",
        help="Skip the in-memory validate_dataset() pass (debugging only).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)

    dataset = generate_dataset(
        size=args.size,
        seed=args.seed,
        class_balance_tolerance=args.class_balance_tolerance,
        validate=not args.skip_validation,
    )

    size_spec = DATASET_SIZES[args.size]
    split_counts = Counter(dataset.case_splits.values())
    print(
        f"Generated size={args.size!r} seed={args.seed} "
        f"({size_spec.standalone_runs} standalone + {size_spec.stent_pairs} stent pairs "
        f"= {len(dataset.metadata)} runs, {len(dataset.raw)} raw rows, "
        f"{len(dataset.features)} feature rows)"
    )
    print(f"Case split counts: {dict(split_counts)}")

    if args.write:
        paths = write_dataset(
            dataset, args.output_root, record_experiment=not args.no_experiment_record
        )
        for label, path in paths.items():
            print(f"Wrote {label}: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
