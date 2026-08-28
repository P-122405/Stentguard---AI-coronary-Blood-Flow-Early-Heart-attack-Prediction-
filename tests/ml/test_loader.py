"""Tests for ml/stentguard_ml/features/loader.py (Phase 4 Step 2: the
ML-side dataset loader/preprocessing layer).

Split into two groups:
- Happy-path / shape / integrity tests against the real persisted
  Medium dataset (data/processed/0.1.0/medium_seed20260823/), loaded
  once via a module-scoped fixture and reused.
- Failure-mode tests against small, hand-built in-memory fixtures
  (via `_make_feature_record` / `_make_metadata_record`), so they
  don't repeatedly re-parse the full Medium dataset.

No test ever writes to datasets/stentguard_datasets/, simulation/, or
data/ -- this module (like the loader itself) only reads Phase 3's
output.
"""
from __future__ import annotations

import copy
import hashlib
import inspect
import subprocess
from pathlib import Path

import pytest

from datasets.stentguard_datasets.schema import FEATURE_COLUMNS, LEAKAGE_COLUMNS
from datasets.stentguard_datasets.splitting import SPLIT_NAMES
from ml.stentguard_ml.features.loader import (
    BOOKKEEPING_COLUMNS,
    DEFAULT_FEATURES_PARQUET,
    DEFAULT_METADATA_JSON,
    MODEL_FEATURE_COLUMNS,
    LoadedMLDataset,
    build_ml_dataset,
    load_medium_dataset,
    read_feature_records,
    read_metadata_records,
)

_REPO_ROOT = Path(__file__).resolve().parents[2]

_EXPECTED_MODEL_FEATURE_COLUMNS = (
    "flow_mean",
    "flow_std",
    "flow_pulsatility_index",
    "pressure_mean",
    "pressure_std",
    "pressure_pulsatility_index",
    "pressure_drop_total_mean",
    "pressure_drop_total_std",
    "pressure_drop_total_max",
    "velocity_baseline_mean",
    "velocity_stenosis_mean",
    "velocity_stenosis_max",
    "velocity_stenosis_std",
    "heart_rate_bpm",
    "baseline_radius_mm",
    "mean_flow_ml_s",
    "waveform_amplitude",
)


# --------------------------------------------------------------------------
# In-memory fixture builders (failure-mode tests use these, not the
# full Medium dataset).
# --------------------------------------------------------------------------


def _make_feature_record(run_id: str, window_index: int = 0, **overrides) -> dict:
    record = {column: 0.0 for column in FEATURE_COLUMNS}
    record["run_id"] = run_id
    record["window_index"] = window_index
    record.update(overrides)
    return record


def _make_metadata_record(
    run_id: str,
    case_id: str | None = None,
    severity_class: str = "healthy",
    stenosis_percentage: float = 5.0,
    split: str = "train",
    **overrides,
) -> dict:
    record = {
        "run_id": run_id,
        "case_id": case_id or run_id,
        "severity_class": severity_class,
        "stenosis_percentage": stenosis_percentage,
        "split": split,
    }
    record.update(overrides)
    return record


def _minimal_valid_dataset(n_runs: int = 2):
    """One valid feature row + metadata record per run_id -- the
    smallest input build_ml_dataset() accepts."""
    feature_records = [_make_feature_record(f"run{i}") for i in range(n_runs)]
    metadata_records = [_make_metadata_record(f"run{i}") for i in range(n_runs)]
    return feature_records, metadata_records


# --------------------------------------------------------------------------
# Module-scoped fixtures over the real persisted Medium dataset.
# --------------------------------------------------------------------------


@pytest.fixture(scope="module")
def medium_dataset() -> LoadedMLDataset:
    return load_medium_dataset()


@pytest.fixture(scope="module")
def medium_metadata_records() -> list[dict]:
    return read_metadata_records(DEFAULT_METADATA_JSON)


def _all_rows(dataset: LoadedMLDataset):
    return (
        list(zip(dataset.train.run_ids, dataset.train.case_ids, dataset.train.window_indices, dataset.train.y))
        + list(zip(dataset.val.run_ids, dataset.val.case_ids, dataset.val.window_indices, dataset.val.y))
        + list(zip(dataset.test.run_ids, dataset.test.case_ids, dataset.test.window_indices, dataset.test.y))
    )


# --------------------------------------------------------------------------
# 1. Medium persisted dataset loads successfully.
# --------------------------------------------------------------------------


def test_medium_persisted_dataset_loads_successfully(medium_dataset):
    assert isinstance(medium_dataset, LoadedMLDataset)


# --------------------------------------------------------------------------
# 2. Expected shape: 2758 rows, 280 runs, 17 features.
# --------------------------------------------------------------------------


def test_medium_dataset_expected_shape(medium_dataset):
    total_rows = len(medium_dataset.train) + len(medium_dataset.val) + len(medium_dataset.test)
    assert total_rows == 2758

    all_run_ids = set(medium_dataset.train.run_ids) | set(medium_dataset.val.run_ids) | set(
        medium_dataset.test.run_ids
    )
    assert len(all_run_ids) == 280

    assert len(medium_dataset.feature_names) == 17
    for split_matrix in (medium_dataset.train, medium_dataset.val, medium_dataset.test):
        for row in split_matrix.X:
            assert len(row) == 17


# --------------------------------------------------------------------------
# 3. Train/val/test rows separated according to existing metadata split.
# --------------------------------------------------------------------------


def test_rows_are_bucketed_according_to_metadata_split(medium_dataset, medium_metadata_records):
    metadata_by_run_id = {r["run_id"]: r for r in medium_metadata_records}
    for split_name, split_matrix in (
        ("train", medium_dataset.train),
        ("val", medium_dataset.val),
        ("test", medium_dataset.test),
    ):
        for run_id in split_matrix.run_ids:
            assert metadata_by_run_id[run_id]["split"] == split_name


# --------------------------------------------------------------------------
# 4. No case_id appears across multiple splits.
# --------------------------------------------------------------------------


def test_no_case_id_spans_multiple_splits(medium_dataset):
    case_id_to_splits: dict[str, set[str]] = {}
    for split_name, split_matrix in (
        ("train", medium_dataset.train),
        ("val", medium_dataset.val),
        ("test", medium_dataset.test),
    ):
        for case_id in split_matrix.case_ids:
            case_id_to_splits.setdefault(case_id, set()).add(split_name)

    offenders = {cid: splits for cid, splits in case_id_to_splits.items() if len(splits) > 1}
    assert offenders == {}


# --------------------------------------------------------------------------
# 5. No run_id appears across multiple splits.
# --------------------------------------------------------------------------


def test_no_run_id_spans_multiple_splits(medium_dataset):
    run_id_to_splits: dict[str, set[str]] = {}
    for split_name, split_matrix in (
        ("train", medium_dataset.train),
        ("val", medium_dataset.val),
        ("test", medium_dataset.test),
    ):
        for run_id in split_matrix.run_ids:
            run_id_to_splits.setdefault(run_id, set()).add(split_name)

    offenders = {rid: splits for rid, splits in run_id_to_splits.items() if len(splits) > 1}
    assert offenders == {}


# --------------------------------------------------------------------------
# 6. Pre/post pairs remain together.
# --------------------------------------------------------------------------


def test_pre_post_pairs_remain_in_the_same_split(medium_dataset, medium_metadata_records):
    case_to_run_ids: dict[str, set[str]] = {}
    for record in medium_metadata_records:
        if record["stent_state"] in ("pre", "post"):
            case_to_run_ids.setdefault(record["case_id"], set()).add(record["run_id"])

    pairs = {cid: run_ids for cid, run_ids in case_to_run_ids.items() if len(run_ids) == 2}
    assert len(pairs) == 40  # medium dataset has 40 stent pairs (see manifest.json)

    run_id_to_split: dict[str, str] = {}
    for split_name, split_matrix in (
        ("train", medium_dataset.train),
        ("val", medium_dataset.val),
        ("test", medium_dataset.test),
    ):
        for run_id in split_matrix.run_ids:
            run_id_to_split[run_id] = split_name

    for case_id, run_ids in pairs.items():
        splits = {run_id_to_split[run_id] for run_id in run_ids}
        assert len(splits) == 1, f"case_id {case_id!r} pre/post pair split across {splits}"


# --------------------------------------------------------------------------
# 7. severity_class labels align exactly with metadata.
# --------------------------------------------------------------------------


def test_severity_labels_align_with_metadata(medium_dataset, medium_metadata_records):
    metadata_by_run_id = {r["run_id"]: r for r in medium_metadata_records}
    for run_id, _case_id, _window_index, label in _all_rows(medium_dataset):
        assert label == metadata_by_run_id[run_id]["severity_class"]


# --------------------------------------------------------------------------
# 8. All seven leakage columns are absent from the model matrix.
# --------------------------------------------------------------------------


def test_leakage_columns_absent_from_model_matrix():
    assert len(LEAKAGE_COLUMNS) == 7
    assert not (set(MODEL_FEATURE_COLUMNS) & set(LEAKAGE_COLUMNS))


# --------------------------------------------------------------------------
# 9. All bookkeeping columns are absent from the model matrix.
# --------------------------------------------------------------------------


def test_bookkeeping_columns_absent_from_model_matrix():
    assert BOOKKEEPING_COLUMNS == (
        "run_id",
        "window_index",
        "window_start_s",
        "window_end_s",
        "n_cycles_in_window",
    )
    assert not (set(MODEL_FEATURE_COLUMNS) & set(BOOKKEEPING_COLUMNS))


# --------------------------------------------------------------------------
# 10. Feature names are exactly the approved 17, in the approved order.
# --------------------------------------------------------------------------


def test_feature_names_are_exact_and_ordered(medium_dataset):
    assert MODEL_FEATURE_COLUMNS == _EXPECTED_MODEL_FEATURE_COLUMNS
    assert medium_dataset.feature_names == _EXPECTED_MODEL_FEATURE_COLUMNS


def test_feature_values_align_positionally_with_feature_names(medium_dataset):
    # Cross-check one real row's X vector against the raw persisted
    # feature record for the same (run_id, window_index), by name.
    raw_records = read_feature_records(DEFAULT_FEATURES_PARQUET)
    run_id = medium_dataset.train.run_ids[0]
    window_index = medium_dataset.train.window_indices[0]
    raw_row = next(
        r for r in raw_records if r["run_id"] == run_id and r["window_index"] == window_index
    )
    x_row = medium_dataset.train.X[0]
    for column_name, value in zip(medium_dataset.feature_names, x_row):
        assert value == raw_row[column_name]


# --------------------------------------------------------------------------
# Windows are not collapsed: a multi-window run keeps every window row.
# --------------------------------------------------------------------------


def test_multiple_windows_per_run_are_all_kept_not_collapsed(medium_dataset):
    from collections import Counter

    all_run_ids = medium_dataset.train.run_ids + medium_dataset.val.run_ids + medium_dataset.test.run_ids
    counts = Counter(all_run_ids)
    multi_window_run_ids = [run_id for run_id, count in counts.items() if count > 1]
    assert multi_window_run_ids, "expected at least one run with more than one window in the Medium dataset"

    run_id = multi_window_run_ids[0]
    window_indices = [
        w
        for r, w in zip(medium_dataset.train.run_ids, medium_dataset.train.window_indices)
        if r == run_id
    ] + [
        w for r, w in zip(medium_dataset.val.run_ids, medium_dataset.val.window_indices) if r == run_id
    ] + [
        w for r, w in zip(medium_dataset.test.run_ids, medium_dataset.test.window_indices) if r == run_id
    ]
    assert len(window_indices) == len(set(window_indices)) > 1


# --------------------------------------------------------------------------
# 11. Missing metadata run_id fails (malformed metadata row).
# --------------------------------------------------------------------------


def test_metadata_record_missing_run_id_fails():
    feature_records = [_make_feature_record("run0")]
    metadata_records = [_make_metadata_record("run0")]
    del metadata_records[0]["run_id"]
    with pytest.raises(ValueError, match="missing run_id"):
        build_ml_dataset(feature_records, metadata_records)


# --------------------------------------------------------------------------
# 12. Duplicate metadata run_id fails.
# --------------------------------------------------------------------------


def test_duplicate_metadata_run_id_fails():
    feature_records = [_make_feature_record("run0")]
    metadata_records = [_make_metadata_record("run0"), _make_metadata_record("run0")]
    with pytest.raises(ValueError, match="duplicate run_id"):
        build_ml_dataset(feature_records, metadata_records)


# --------------------------------------------------------------------------
# 13. Unknown severity label fails.
# --------------------------------------------------------------------------


def test_unknown_severity_label_fails():
    feature_records = [_make_feature_record("run0")]
    metadata_records = [_make_metadata_record("run0", severity_class="critical")]
    with pytest.raises(ValueError, match="severity_class"):
        build_ml_dataset(feature_records, metadata_records)


# --------------------------------------------------------------------------
# 14. Unknown split label fails.
# --------------------------------------------------------------------------


def test_unknown_split_label_fails():
    feature_records = [_make_feature_record("run0")]
    metadata_records = [_make_metadata_record("run0", split="holdout")]
    with pytest.raises(ValueError, match="split"):
        build_ml_dataset(feature_records, metadata_records)


def test_null_split_fails():
    # check_split_integrity() (reused, Phase 3) tolerates split=None
    # for a not-yet-split dataset; the loader must not, since it can't
    # bucket such a row into train/val/test.
    feature_records = [_make_feature_record("run0")]
    metadata_records = [_make_metadata_record("run0", split=None)]
    with pytest.raises(ValueError, match="split"):
        build_ml_dataset(feature_records, metadata_records)


# --------------------------------------------------------------------------
# 15. Feature run_id without metadata fails.
# --------------------------------------------------------------------------


def test_feature_run_id_without_metadata_fails():
    feature_records = [_make_feature_record("orphan_run")]
    metadata_records = [_make_metadata_record("some_other_run")]
    with pytest.raises(ValueError, match="no matching metadata record"):
        build_ml_dataset(feature_records, metadata_records)


# --------------------------------------------------------------------------
# 16. A deliberately injected leakage column fails.
# --------------------------------------------------------------------------


@pytest.mark.parametrize("leakage_column", sorted(LEAKAGE_COLUMNS))
def test_injected_leakage_column_fails(leakage_column):
    feature_records = [_make_feature_record("run0", **{leakage_column: 1.0})]
    metadata_records = [_make_metadata_record("run0")]
    with pytest.raises(ValueError, match="leakage"):
        build_ml_dataset(feature_records, metadata_records)


# --------------------------------------------------------------------------
# 17. A deliberately injected unexpected feature column fails.
# --------------------------------------------------------------------------


def test_injected_unexpected_feature_column_fails():
    feature_records = [_make_feature_record("run0", totally_unexpected_column=1.0)]
    metadata_records = [_make_metadata_record("run0")]
    with pytest.raises(ValueError, match="schema mismatch"):
        build_ml_dataset(feature_records, metadata_records)


# --------------------------------------------------------------------------
# 18. Deterministic repeated loading produces identical ordering/values.
# --------------------------------------------------------------------------


def test_repeated_loading_is_deterministic():
    first = load_medium_dataset()
    second = load_medium_dataset()
    assert first.train.X == second.train.X
    assert first.train.y == second.train.y
    assert first.train.run_ids == second.train.run_ids
    assert first.val.X == second.val.X
    assert first.test.X == second.test.X
    assert first.feature_names == second.feature_names


def test_repeated_build_from_same_in_memory_records_is_deterministic():
    feature_records, metadata_records = _minimal_valid_dataset(n_runs=5)
    first = build_ml_dataset(feature_records, metadata_records)
    second = build_ml_dataset(copy.deepcopy(feature_records), copy.deepcopy(metadata_records))
    assert first.train.run_ids == second.train.run_ids
    assert first.train.X == second.train.X


# --------------------------------------------------------------------------
# 19. No row-level random splitting occurs.
# --------------------------------------------------------------------------


def test_build_ml_dataset_has_no_randomness_related_parameters():
    signature = inspect.signature(build_ml_dataset)
    forbidden = {"seed", "random_state", "shuffle", "rng"}
    assert forbidden.isdisjoint(signature.parameters)


def test_output_row_order_matches_input_feature_record_order():
    # All fixture rows belong to the "train" split by construction
    # (_make_metadata_record's default); iteration order into that
    # bucket must match feature_records order exactly.
    feature_records = [_make_feature_record(f"run{i}", window_index=i) for i in range(5)]
    metadata_records = [_make_metadata_record(f"run{i}") for i in range(5)]
    dataset = build_ml_dataset(feature_records, metadata_records)
    assert dataset.train.run_ids == [f"run{i}" for i in range(5)]
    assert dataset.train.window_indices == [0, 1, 2, 3, 4]


# --------------------------------------------------------------------------
# 20. The loader is read-only with respect to Phase 3 data/code.
# --------------------------------------------------------------------------


def _sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_loading_does_not_modify_persisted_medium_artifacts():
    features_before = _sha256_of(DEFAULT_FEATURES_PARQUET)
    metadata_before = _sha256_of(DEFAULT_METADATA_JSON)

    load_medium_dataset()

    assert _sha256_of(DEFAULT_FEATURES_PARQUET) == features_before
    assert _sha256_of(DEFAULT_METADATA_JSON) == metadata_before


def test_phase2_and_phase3_source_are_untouched_by_the_loader():
    result = subprocess.run(
        ["git", "diff", "--quiet", "--", "simulation/", "datasets/stentguard_datasets/"],
        cwd=_REPO_ROOT,
    )
    assert result.returncode == 0, "simulation/ or datasets/stentguard_datasets/ has uncommitted changes"


# --------------------------------------------------------------------------
# Empty-input guards.
# --------------------------------------------------------------------------


def test_empty_feature_records_fails():
    with pytest.raises(ValueError, match="feature_records"):
        build_ml_dataset([], [_make_metadata_record("run0")])


def test_empty_metadata_records_fails():
    with pytest.raises(ValueError, match="metadata_records"):
        build_ml_dataset([_make_feature_record("run0")], [])
