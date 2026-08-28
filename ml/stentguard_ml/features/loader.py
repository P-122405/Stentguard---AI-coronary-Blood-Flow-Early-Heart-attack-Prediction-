"""ML-side dataset loading/preprocessing (Phase 4 Step 2).

Joins Phase 3's persisted feature/metadata layers by ``run_id``,
selects the approved 17 physical/operating model-input columns, and
buckets rows into the train/val/test split Phase 3 already assigned
at the case level. This module never re-splits, re-samples, re-derives
severity labels, or reimplements windowing/feature extraction -- it is
a thin join + column-selection layer over Phase 3's own output.

Both ``simulation/`` and ``datasets/stentguard_datasets/`` are treated
as read-only library dependencies here, exactly as Phase 3 treated
Phase 2: this module only imports from them and reads their persisted
output files, never writes to either package or to ``data/``.

Every correctness check below is reused directly from
``datasets.stentguard_datasets.validation`` (never reimplemented):
leakage/schema checks, referential integrity (missing/duplicate
run_id), severity-label validity, and split/case-grouping integrity.
The one check this module adds on top is that every row's split is a
concrete, usable train/val/test label -- Phase 3's own
``check_split_integrity`` intentionally tolerates ``split=None`` (a
dataset validated before split assignment), which an ML loader can
never bucket.

Environment note: ``pandas``/``numpy`` are not assumed to be
installed (see ``docs/dataset_methodology.md`` Section 15 -- the same
constraint Phase 3 operated under). This module uses only ``pyarrow``
(Phase 3's own approved, lazily-imported persistence dependency) and
the standard library; feature rows are plain ``list[float]``, not a
DataFrame/ndarray.
"""
from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from datasets.stentguard_datasets.schema import FEATURE_COLUMNS, LEAKAGE_COLUMNS
from datasets.stentguard_datasets.splitting import SPLIT_NAMES, SPLIT_TEST, SPLIT_TRAIN, SPLIT_VAL
from datasets.stentguard_datasets.validation import (
    check_leakage_columns,
    check_referential_integrity,
    check_required_feature_columns,
    check_severity_labels,
    check_split_integrity,
)

# Bookkeeping / non-signal columns dropped from the model matrix: row
# identity (run_id, window_index) and window bounds (window_start_s,
# window_end_s, n_cycles_in_window) are not physical/operating
# measurements. They are not LEAKAGE_COLUMNS either -- a separate,
# ML-loader-specific exclusion.
BOOKKEEPING_COLUMNS: tuple[str, ...] = (
    "run_id",
    "window_index",
    "window_start_s",
    "window_end_s",
    "n_cycles_in_window",
)
assert set(BOOKKEEPING_COLUMNS) <= set(FEATURE_COLUMNS), (
    "BOOKKEEPING_COLUMNS drifted out of sync with schema.FEATURE_COLUMNS"
)

# The approved model-input feature columns: schema.FEATURE_COLUMNS, in
# its declared order, with BOOKKEEPING_COLUMNS removed. Derived
# programmatically from the canonical schema -- never hand-duplicated
# -- so this can only drift from schema.py by way of the assertions
# above/below failing loudly, not silently.
MODEL_FEATURE_COLUMNS: tuple[str, ...] = tuple(
    column for column in FEATURE_COLUMNS if column not in BOOKKEEPING_COLUMNS
)
assert not (set(MODEL_FEATURE_COLUMNS) & set(LEAKAGE_COLUMNS)), (
    "MODEL_FEATURE_COLUMNS unexpectedly overlaps schema.LEAKAGE_COLUMNS"
)

_REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_FEATURES_PARQUET = (
    _REPO_ROOT / "data" / "processed" / "0.1.0" / "medium_seed20260823" / "features.parquet"
)
DEFAULT_METADATA_JSON = (
    _REPO_ROOT / "data" / "processed" / "0.1.0" / "medium_seed20260823" / "metadata.json"
)


@dataclass(frozen=True)
class SplitMatrix:
    """One split's (train/val/test) rows. Each index across X/y/run_ids/
    case_ids/window_indices describes the same source feature row --
    multiple rows may share a run_id (multiple windows per run) or a
    case_id (a pre/post-stent pair sharing one case), by design. Rows
    are never collapsed, deduplicated, or reordered."""

    X: list[list[float]]
    y: list[str]
    run_ids: list[str]
    case_ids: list[str]
    window_indices: list[int]

    def __len__(self) -> int:
        return len(self.X)


@dataclass(frozen=True)
class LoadedMLDataset:
    """Result of joining Phase 3 features to Phase 3 metadata and
    bucketing by Phase 3's own, already-assigned, case-level split.
    No row is ever shuffled, resplit, or dropped silently."""

    feature_names: tuple[str, ...]
    train: SplitMatrix
    val: SplitMatrix
    test: SplitMatrix

    @property
    def X_train(self) -> list[list[float]]:
        return self.train.X

    @property
    def y_train(self) -> list[str]:
        return self.train.y

    @property
    def X_val(self) -> list[list[float]]:
        return self.val.X

    @property
    def y_val(self) -> list[str]:
        return self.val.y

    @property
    def X_test(self) -> list[list[float]]:
        return self.test.X

    @property
    def y_test(self) -> list[str]:
        return self.test.y


def build_ml_dataset(
    feature_records: Sequence[Mapping[str, Any]],
    metadata_records: Sequence[Mapping[str, Any]],
) -> LoadedMLDataset:
    """Join `feature_records` (Layer 2, one row per window) to
    `metadata_records` (Layer 3, one row per run) by `run_id`, and
    bucket the result into train/val/test using Phase 3's own `split`
    field -- never a new random split.

    Rows are appended to their bucket in `feature_records` iteration
    order (no shuffling, no sorting by any other key), so repeated
    calls with the same inputs produce identical output.

    Raises ValueError -- via the reused Phase 3 checks below, or the
    one loader-local split-completeness check -- on: empty input,
    missing/duplicate metadata run_id, a feature run_id with no
    metadata match, a leakage or unexpected/missing feature column, an
    invalid or stenosis-mismatched severity_class, a case_id spanning
    more than one split, or a row whose split is not a concrete
    train/val/test label. Never silently drops or repairs a bad row.
    """
    if not feature_records:
        raise ValueError("cannot build an ML dataset: feature_records is empty")
    if not metadata_records:
        raise ValueError("cannot build an ML dataset: metadata_records is empty")

    # Every check below is Phase 3's own (datasets.stentguard_datasets.validation),
    # reused as-is -- never reimplemented. Leakage/schema checks run
    # first so an injected leakage or unexpected column is diagnosed
    # specifically, before any join is attempted.
    check_leakage_columns(feature_records)
    check_required_feature_columns(feature_records)
    check_referential_integrity(metadata_records, feature_records=feature_records)
    check_severity_labels(metadata_records)
    check_split_integrity(metadata_records)

    metadata_by_run_id = {record["run_id"]: record for record in metadata_records}

    buckets: dict[str, SplitMatrix] = {
        name: SplitMatrix(X=[], y=[], run_ids=[], case_ids=[], window_indices=[])
        for name in SPLIT_NAMES
    }

    for row in feature_records:
        run_id = row["run_id"]
        # Presence in metadata_by_run_id is guaranteed by
        # check_referential_integrity above (it rejects any feature
        # run_id with no matching metadata record).
        meta = metadata_by_run_id[run_id]
        split = meta.get("split")
        if split not in SPLIT_NAMES:
            # check_split_integrity() (Phase 3) intentionally tolerates
            # split=None for a dataset validated before split
            # assignment. An ML loader cannot bucket such a row, so
            # this is the one completeness check this module adds
            # rather than reuses.
            raise ValueError(
                f"cannot bucket feature row run_id={run_id!r}: metadata split={split!r} "
                f"is not one of {SPLIT_NAMES}"
            )

        bucket = buckets[split]
        bucket.X.append([row[column] for column in MODEL_FEATURE_COLUMNS])
        bucket.y.append(meta["severity_class"])
        bucket.run_ids.append(run_id)
        bucket.case_ids.append(meta["case_id"])
        bucket.window_indices.append(row["window_index"])

    return LoadedMLDataset(
        feature_names=MODEL_FEATURE_COLUMNS,
        train=buckets[SPLIT_TRAIN],
        val=buckets[SPLIT_VAL],
        test=buckets[SPLIT_TEST],
    )


def read_feature_records(features_parquet_path: Path | str) -> list[dict[str, Any]]:
    """Read a Phase 3 `features.parquet` file into plain dict rows, in
    the file's own row order. `pyarrow` is Phase 3's own approved,
    lazily-imported persistence dependency -- imported here, not at
    module load time, so importing this module never requires it."""
    import pyarrow.parquet as pq

    table = pq.read_table(Path(features_parquet_path))
    return table.to_pylist()


def read_metadata_records(metadata_json_path: Path | str) -> list[dict[str, Any]]:
    """Read a Phase 3 `metadata.json` file (stdlib `json` only)."""
    with Path(metadata_json_path).open() as handle:
        return json.load(handle)


def load_ml_dataset(
    features_parquet_path: Path | str,
    metadata_json_path: Path | str,
) -> LoadedMLDataset:
    """Read a persisted Phase 3 `features.parquet` + `metadata.json`
    pair and build a `LoadedMLDataset` from them."""
    feature_records = read_feature_records(features_parquet_path)
    metadata_records = read_metadata_records(metadata_json_path)
    return build_ml_dataset(feature_records, metadata_records)


def load_medium_dataset(
    features_parquet_path: Path | str = DEFAULT_FEATURES_PARQUET,
    metadata_json_path: Path | str = DEFAULT_METADATA_JSON,
) -> LoadedMLDataset:
    """Convenience wrapper for the repository's persisted Medium
    dataset (`data/processed/0.1.0/medium_seed20260823/`)."""
    return load_ml_dataset(features_parquet_path, metadata_json_path)
