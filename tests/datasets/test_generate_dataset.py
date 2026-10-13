"""Tests for scripts/generate_dataset.py (the Phase 3 orchestrator/CLI).

Most tests here stay in memory. The persistence tests (write_dataset()/
--write) use pytest's `tmp_path` fixture exclusively for both
--output-root and the sibling experiments/ directory it implies, so no
test ever touches the real repository's data/ or experiments/
directories.
"""
import json
from pathlib import Path

import pytest

from datasets.stentguard_datasets.sampling import DATASET_SIZES
from datasets.stentguard_datasets.schema import LEAKAGE_COLUMNS
from datasets.stentguard_datasets.splitting import (
    SPLIT_NAMES,
    STENT_STATE_POST,
    STENT_STATE_PRE,
    run_id_to_split_map,
)
from datasets.stentguard_datasets.validation import check_finite, check_parameter_ranges, check_severity_labels
from scripts.generate_dataset import (
    GeneratedDataset,
    _build_arg_parser,
    _resample_stent_effectiveness_until_classifiable,
    generate_dataset,
    main,
    write_dataset,
)
from simulation.stentguard_sim.physics.stent import apply_stent
from simulation.stentguard_sim.scenarios import classify_severity

# Full 10s/0.01s duration is only needed to resolve >=1 window at the
# slowest sampled heart rate (60bpm: 2-cycle warm-up + 2-cycle window =
# 4s minimum -- see windowing.py). 5s/0.05s keeps every test well
# inside that margin while running ~7x faster; real generation should
# never pass scenario_overrides.
_FAST_OVERRIDES = {"duration_s": 5.0, "timestep_s": 0.05}


def _fast_dataset(size="small", seed=1, **kwargs):
    return generate_dataset(size=size, seed=seed, scenario_overrides=_FAST_OVERRIDES, **kwargs)


# --------------------------------------------------------------------------
# 1/2. Size configuration resolution -- no simulation for medium/large.
# --------------------------------------------------------------------------


def test_small_size_resolves_to_40_standalone_and_8_pairs():
    spec = DATASET_SIZES["small"]
    assert spec.standalone_runs == 40
    assert spec.stent_pairs == 8


def test_medium_size_resolves_to_200_standalone_and_40_pairs():
    spec = DATASET_SIZES["medium"]
    assert spec.standalone_runs == 200
    assert spec.stent_pairs == 40


def test_large_size_resolves_to_1000_standalone_and_150_pairs():
    spec = DATASET_SIZES["large"]
    assert spec.standalone_runs == 1000
    assert spec.stent_pairs == 150


def test_unknown_size_raises_value_error():
    with pytest.raises(ValueError, match="unknown size"):
        generate_dataset(size="huge", seed=1)


# --------------------------------------------------------------------------
# End-to-end small generation (fast: well under a second even at full
# duration; ~50ms with the shrunk-duration testing override).
# --------------------------------------------------------------------------


def test_small_end_to_end_generation_produces_expected_run_count():
    dataset = _fast_dataset(size="small", seed=7)
    spec = DATASET_SIZES["small"]
    assert len(dataset.metadata) == spec.standalone_runs + 2 * spec.stent_pairs


def test_small_end_to_end_generation_returns_populated_dataset():
    # generate_dataset(validate=True, the default) already raises if
    # the generated dataset is invalid -- reaching this line at all
    # documents that the full small-size pipeline validates cleanly.
    dataset = _fast_dataset(size="small", seed=7)
    assert isinstance(dataset, GeneratedDataset)
    assert dataset.metadata and dataset.raw and dataset.features


def test_no_metadata_stenosis_percentage_lands_in_unclassified_gap():
    dataset = _fast_dataset(size="small", seed=1)
    for record in dataset.metadata:
        stenosis = record["stenosis_percentage"]
        assert not (9.0 < stenosis < 10.0)


# --------------------------------------------------------------------------
# 3/4. Determinism
# --------------------------------------------------------------------------


def test_same_seed_gives_same_run_ids_case_ids_metadata_and_severity():
    a = _fast_dataset(size="small", seed=42)
    b = _fast_dataset(size="small", seed=42)

    assert [r["run_id"] for r in a.metadata] == [r["run_id"] for r in b.metadata]
    assert [r["case_id"] for r in a.metadata] == [r["case_id"] for r in b.metadata]
    assert [r["severity_class"] for r in a.metadata] == [r["severity_class"] for r in b.metadata]

    # generated_at legitimately differs (wall-clock) -- everything else
    # in each metadata record must match exactly.
    for ra, rb in zip(a.metadata, b.metadata):
        ra_cmp = {k: v for k, v in ra.items() if k != "generated_at"}
        rb_cmp = {k: v for k, v in rb.items() if k != "generated_at"}
        assert ra_cmp == rb_cmp

    assert a.case_splits == b.case_splits


def test_different_seed_changes_sampled_identities():
    a = _fast_dataset(size="small", seed=1)
    b = _fast_dataset(size="small", seed=2)
    assert {r["run_id"] for r in a.metadata} != {r["run_id"] for r in b.metadata}
    assert {r["case_id"] for r in a.metadata} != {r["case_id"] for r in b.metadata}


# --------------------------------------------------------------------------
# 5/6/7. Metadata / raw / feature validity and referential integrity
# --------------------------------------------------------------------------


def test_every_run_has_valid_metadata():
    dataset = _fast_dataset(size="small", seed=3)
    check_finite(dataset.metadata, "metadata")
    check_severity_labels(dataset.metadata)
    check_parameter_ranges(dataset.metadata)


def test_every_raw_row_references_a_valid_run_id():
    dataset = _fast_dataset(size="small", seed=4)
    metadata_run_ids = {r["run_id"] for r in dataset.metadata}
    raw_run_ids = {r["run_id"] for r in dataset.raw}
    assert raw_run_ids  # non-empty
    assert raw_run_ids <= metadata_run_ids


def test_every_feature_row_references_a_valid_run_id():
    dataset = _fast_dataset(size="small", seed=5)
    metadata_run_ids = {r["run_id"] for r in dataset.metadata}
    feature_run_ids = {r["run_id"] for r in dataset.features}
    assert feature_run_ids  # non-empty
    assert feature_run_ids <= metadata_run_ids


# --------------------------------------------------------------------------
# 8/9. Split propagation
# --------------------------------------------------------------------------


def test_split_propagates_from_metadata_to_raw_and_feature_run_ids():
    dataset = _fast_dataset(size="small", seed=6)
    run_splits = run_id_to_split_map(dataset.metadata, dataset.case_splits)

    for record in dataset.metadata:
        assert record["split"] in SPLIT_NAMES
        assert record["split"] == run_splits[record["run_id"]]

    # schema.RAW_COLUMNS/FEATURE_COLUMNS have no 'split' field (see
    # scripts/generate_dataset.py comment at the with_split_column call
    # site) -- but every raw/feature row's run_id must still resolve to
    # exactly the split its metadata record carries.
    for row in dataset.raw:
        assert row["run_id"] in run_splits
        assert "split" not in row
    for row in dataset.features:
        assert row["run_id"] in run_splits
        assert "split" not in row


def test_pre_post_pairs_remain_in_one_split():
    dataset = _fast_dataset(size="small", seed=9)
    by_case: dict[str, list[dict]] = {}
    for record in dataset.metadata:
        by_case.setdefault(record["case_id"], []).append(record)

    pairs = [records for records in by_case.values() if len(records) == 2]
    assert len(pairs) == DATASET_SIZES["small"].stent_pairs
    for records in pairs:
        states = {r["stent_state"] for r in records}
        assert states == {STENT_STATE_PRE, STENT_STATE_POST}
        splits = {r["split"] for r in records}
        assert len(splits) == 1


# --------------------------------------------------------------------------
# 10/11. Leakage + severity source of truth
# --------------------------------------------------------------------------


def test_leakage_columns_never_appear_in_feature_records():
    dataset = _fast_dataset(size="small", seed=11)
    assert dataset.features
    for record in dataset.features:
        for column in LEAKAGE_COLUMNS:
            assert column not in record


def test_severity_labels_come_from_real_classify_severity():
    dataset = _fast_dataset(size="small", seed=13)
    for record in dataset.metadata:
        assert record["severity_class"] == classify_severity(record["stenosis_percentage"])


# --------------------------------------------------------------------------
# 12. Post-stent (9, 10) gap rejection/resampling
# --------------------------------------------------------------------------


def test_naive_stent_residual_can_land_in_the_unclassified_gap():
    # Confirms the premise this whole mechanism exists for: a plain
    # apply_stent() draw really can be unclassifiable.
    residual = apply_stent(50.0, 0.81)
    assert residual == pytest.approx(9.5)
    with pytest.raises(ValueError):
        classify_severity(residual)


def test_stent_residual_in_unclassified_gap_is_rejected_and_resampled():
    pre_stenosis_percentage = 50.0
    initial_stent_effectiveness = 0.81  # apply_stent(50.0, 0.81) == 9.5, inside the (9, 10) gap

    accepted_effectiveness, accepted_residual, attempts = _resample_stent_effectiveness_until_classifiable(
        pre_stenosis_percentage,
        seed=999,
        sampling_index=0,
        initial_stent_effectiveness=initial_stent_effectiveness,
    )

    assert attempts >= 1  # at least one rejection occurred
    assert accepted_effectiveness != initial_stent_effectiveness  # the rejected draw was discarded
    assert not (9.0 < accepted_residual < 10.0)
    classify_severity(accepted_residual)  # must not raise
    # pre-stent stenosis itself is never touched by resampling.
    assert accepted_residual == apply_stent(pre_stenosis_percentage, accepted_effectiveness)


def test_stent_residual_outside_gap_is_accepted_immediately():
    pre_stenosis_percentage = 55.0
    initial_stent_effectiveness = 0.7  # residual = 16.5, squarely inside "mild"

    effectiveness, residual, attempts = _resample_stent_effectiveness_until_classifiable(
        pre_stenosis_percentage,
        seed=1,
        sampling_index=0,
        initial_stent_effectiveness=initial_stent_effectiveness,
    )

    assert attempts == 0
    assert effectiveness == initial_stent_effectiveness
    assert residual == pytest.approx(55.0 * (1 - 0.7))


def test_gap_resampling_is_deterministic_for_same_seed_and_index():
    args = (50.0,)
    kwargs = dict(seed=999, sampling_index=0, initial_stent_effectiveness=0.81)
    a = _resample_stent_effectiveness_until_classifiable(*args, **kwargs)
    b = _resample_stent_effectiveness_until_classifiable(*args, **kwargs)
    assert a == b


# --------------------------------------------------------------------------
# Failure safety
# --------------------------------------------------------------------------


def test_simulation_failure_raises_runtime_error_with_context(monkeypatch):
    import scripts.generate_dataset as gd

    def _boom(*args, **kwargs):
        raise ValueError("synthetic simulator failure")

    monkeypatch.setattr(gd, "simulate", _boom)
    with pytest.raises(RuntimeError, match="sampling_index=0"):
        _fast_dataset(size="small", seed=1)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def test_cli_default_size_is_small():
    args = _build_arg_parser().parse_args(["--seed", "1"])
    assert args.size == "small"
    assert args.write is False


def test_cli_rejects_unknown_size():
    with pytest.raises(SystemExit):
        _build_arg_parser().parse_args(["--size", "huge", "--seed", "1"])


def test_cli_without_write_flag_creates_no_files_and_prints_summary(tmp_path, capsys):
    output_root = tmp_path / "data"
    exit_code = main(["--size", "small", "--seed", "1", "--output-root", str(output_root)])
    assert exit_code == 0
    assert not output_root.exists()
    assert not (tmp_path / "experiments").exists()
    captured = capsys.readouterr()
    assert "Generated size='small'" in captured.out
    assert "Case split counts" in captured.out


# --------------------------------------------------------------------------
# Persistence (write_dataset() / --write) -- entirely under tmp_path, never
# touches the real repository's data/ or experiments/ directories.
# --------------------------------------------------------------------------


def test_write_dataset_writes_expected_files_under_tmp_path(tmp_path):
    pytest.importorskip("pyarrow")
    dataset = _fast_dataset(size="small", seed=1)
    output_root = tmp_path / "data"

    paths = write_dataset(dataset, output_root)

    assert paths["raw"] == output_root / "generated" / dataset.dataset_version / "small_seed1" / "raw.parquet"
    assert (
        paths["features"]
        == output_root / "processed" / dataset.dataset_version / "small_seed1" / "features.parquet"
    )
    assert (
        paths["metadata"]
        == output_root / "processed" / dataset.dataset_version / "small_seed1" / "metadata.json"
    )
    assert (
        paths["manifest"]
        == tmp_path / "experiments" / f"exp_{dataset.dataset_version}_small_seed1" / "manifest.json"
    )
    for path in paths.values():
        assert path.exists()

    # Never writes to data/raw/.
    assert not (output_root / "raw").exists()


def test_write_dataset_output_matches_in_memory_dataset(tmp_path):
    pq = pytest.importorskip("pyarrow.parquet")
    dataset = _fast_dataset(size="small", seed=2)
    paths = write_dataset(dataset, tmp_path / "data")

    raw_table = pq.read_table(paths["raw"])
    assert raw_table.num_rows == len(dataset.raw)
    assert set(raw_table.column_names) == {row_key for row_key in dataset.raw[0]}

    feature_table = pq.read_table(paths["features"])
    assert feature_table.num_rows == len(dataset.features)
    assert set(feature_table.column_names) == {row_key for row_key in dataset.features[0]}

    metadata = json.loads(paths["metadata"].read_text())
    assert len(metadata) == len(dataset.metadata)
    assert [r["run_id"] for r in metadata] == [r["run_id"] for r in dataset.metadata]

    manifest = json.loads(paths["manifest"].read_text())
    assert manifest["seed"] == dataset.seed
    assert manifest["size"] == dataset.size
    assert manifest["dataset_version"] == dataset.dataset_version
    assert manifest["counts"]["total_runs"] == len(dataset.metadata)
    assert manifest["counts"]["raw_rows"] == len(dataset.raw)
    assert manifest["counts"]["feature_rows"] == len(dataset.features)

    # Path strings must be reproducible byte-for-byte across platforms --
    # a backslash here would mean the same generation run produces a
    # different committed manifest depending on whether it ran on
    # Windows or Linux/macOS.
    for value in manifest["artifacts"].values():
        assert "\\" not in value, f"artifact path contains a backslash: {value!r}"


def test_write_dataset_never_writes_to_data_raw(tmp_path):
    pytest.importorskip("pyarrow")
    dataset = _fast_dataset(size="small", seed=3)
    output_root = tmp_path / "data"
    write_dataset(dataset, output_root)
    assert not (output_root / "raw").exists()


def test_cli_write_flag_persists_and_output_root_isolated_to_tmp_path(tmp_path, capsys):
    pytest.importorskip("pyarrow")
    output_root = tmp_path / "data"
    exit_code = main(
        ["--size", "small", "--seed", "1", "--write", "--output-root", str(output_root)]
    )
    assert exit_code == 0
    assert (output_root / "generated").exists()
    assert (output_root / "processed").exists()
    assert (tmp_path / "experiments").exists()
    captured = capsys.readouterr()
    assert "Wrote raw:" in captured.out
    assert "Wrote manifest:" in captured.out


def test_write_dataset_without_experiment_record_leaves_experiments_untouched(tmp_path):
    pytest.importorskip("pyarrow")
    dataset = _fast_dataset(size="small", seed=2)
    output_root = tmp_path / "data"

    paths = write_dataset(dataset, output_root, record_experiment=False)

    assert "manifest" not in paths
    assert paths["features"].exists()
    assert not (tmp_path / "experiments").exists()
