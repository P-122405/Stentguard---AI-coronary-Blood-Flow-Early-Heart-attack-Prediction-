"""StentGuard synthetic dataset package (Phase 3).

Phase 3 Step 2 only: column schema (schema.py), deterministic scenario
sampling (sampling.py), and deterministic run/case identity + metadata
helpers (manifest.py). No dataset generation, windowing, feature
extraction, or ML happens here -- those are later Phase 3 steps.
"""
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
    STENT_ELIGIBLE_SEVERITY_CLASSES,
    DatasetSizeSpec,
    ResolvedRunSpec,
    ResolvedStentPairSpec,
    SamplingRanges,
    sample_dataset_specs,
    sample_standalone_batch,
    sample_standalone_run,
    sample_stent_pair,
    sample_stent_pair_batch,
)
from datasets.stentguard_datasets.schema import (
    FEATURE_COLUMNS,
    FEATURE_DTYPES,
    LEAKAGE_COLUMNS,
    METADATA_COLUMNS,
    METADATA_DTYPES,
    RAW_COLUMNS,
    RAW_DTYPES,
)

__all__ = [
    "RAW_COLUMNS",
    "RAW_DTYPES",
    "FEATURE_COLUMNS",
    "FEATURE_DTYPES",
    "METADATA_COLUMNS",
    "METADATA_DTYPES",
    "LEAKAGE_COLUMNS",
    "SamplingRanges",
    "DEFAULT_SAMPLING_RANGES",
    "DatasetSizeSpec",
    "DATASET_SIZES",
    "STENT_ELIGIBLE_SEVERITY_CLASSES",
    "ResolvedRunSpec",
    "ResolvedStentPairSpec",
    "sample_standalone_run",
    "sample_stent_pair",
    "sample_standalone_batch",
    "sample_stent_pair_batch",
    "sample_dataset_specs",
    "SIM_ENGINE_VERSION",
    "GENERATOR_VERSION",
    "DATASET_SCHEMA_VERSION",
    "compute_run_id",
    "compute_case_id",
    "build_run_metadata",
    "utc_now_iso",
]
