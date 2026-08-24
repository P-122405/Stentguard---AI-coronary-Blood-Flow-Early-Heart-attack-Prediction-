"""Tests for datasets/stentguard_datasets/splitting.py."""
import itertools

import pytest

from datasets.stentguard_datasets.manifest import build_run_metadata, compute_case_id, compute_run_id
from datasets.stentguard_datasets.sampling import sample_standalone_run, sample_stent_pair
from datasets.stentguard_datasets.splitting import (
    SPLIT_NAMES,
    STENT_STATE_POST,
    STENT_STATE_PRE,
    STENT_STATE_STANDALONE,
    assign_splits,
    run_id_to_split_map,
    with_split_column,
)
from simulation.stentguard_sim.scenarios import SEVERITY_CLASSES, classify_severity


def _standalone_metadata_records(seed, count):
    records = []
    for i in range(count):
        spec = sample_standalone_run(seed, i)
        run_id = compute_run_id(seed, i, spec.as_scenario_kwargs())
        case_id = compute_case_id(run_id)
        records.append(
            build_run_metadata(
                run_id=run_id,
                case_id=case_id,
                stent_state=STENT_STATE_STANDALONE,
                stenosis_percentage=spec.stenosis_percentage,
                severity_class=spec.severity_class,
                pre_stent_stenosis_percentage=None,
                stent_effectiveness=None,
                resistance_total_pa_s_m3=None,
                effective_radius_m=None,
                effective_area_m2=None,
                heart_rate_bpm=spec.heart_rate_bpm,
                mean_flow_ml_s=spec.mean_flow_ml_s,
                baseline_radius_mm=spec.baseline_radius_mm,
                waveform_amplitude=spec.waveform_amplitude,
                vessel_length_mm=spec.vessel_length_mm,
                stenosis_length_mm=spec.stenosis_length_mm,
                blood_viscosity_pa_s=spec.blood_viscosity_pa_s,
                reference_pressure_mmhg=spec.reference_pressure_mmhg,
                seed=seed,
                sampling_index=i,
            )
        )
    return records


def _pair_metadata_records(seed, count):
    # classify_severity() has an intentional unclassified gap between
    # "healthy" (0-9) and "mild" (10-49) (simulation/.../presets.py). A
    # continuous post-stent residual (apply_stent output) can land in
    # that gap purely by chance -- when it does, skip and resample the
    # next sampling_index rather than working around real Phase 2
    # behavior. Pre-stent stenosis never hits this since it's sampled
    # directly within a class range (sampling.py).
    records = []
    i = 0
    produced = 0
    while produced < count:
        sampling_index = i
        i += 1
        pair = sample_stent_pair(seed, sampling_index)
        try:
            post_severity_class = classify_severity(pair.post_stenosis_percentage)
        except ValueError:
            continue
        produced += 1

        pre_run_id = compute_run_id(seed, sampling_index, pair.pre.as_scenario_kwargs())
        case_id = compute_case_id(pre_run_id)
        post_run_id = compute_run_id(seed, sampling_index, pair.post_as_scenario_kwargs())

        common = dict(
            case_id=case_id,
            resistance_total_pa_s_m3=None,
            effective_radius_m=None,
            effective_area_m2=None,
            heart_rate_bpm=pair.pre.heart_rate_bpm,
            mean_flow_ml_s=pair.pre.mean_flow_ml_s,
            baseline_radius_mm=pair.pre.baseline_radius_mm,
            waveform_amplitude=pair.pre.waveform_amplitude,
            vessel_length_mm=pair.pre.vessel_length_mm,
            stenosis_length_mm=pair.pre.stenosis_length_mm,
            blood_viscosity_pa_s=pair.pre.blood_viscosity_pa_s,
            reference_pressure_mmhg=pair.pre.reference_pressure_mmhg,
            seed=seed,
            sampling_index=sampling_index,
        )
        records.append(
            build_run_metadata(
                run_id=pre_run_id,
                stent_state=STENT_STATE_PRE,
                stenosis_percentage=pair.pre.stenosis_percentage,
                severity_class=pair.pre.severity_class,
                pre_stent_stenosis_percentage=None,
                stent_effectiveness=pair.stent_effectiveness,
                **common,
            )
        )
        records.append(
            build_run_metadata(
                run_id=post_run_id,
                stent_state=STENT_STATE_POST,
                stenosis_percentage=pair.post_stenosis_percentage,
                severity_class=post_severity_class,
                pre_stent_stenosis_percentage=pair.pre.stenosis_percentage,
                stent_effectiveness=pair.stent_effectiveness,
                **common,
            )
        )
    return records


def test_deterministic_same_seed_result():
    records = _standalone_metadata_records(seed=1, count=60)
    a = assign_splits(records, seed=42)
    b = assign_splits(records, seed=42)
    assert a == b


def test_different_seed_can_produce_different_assignment():
    records = _standalone_metadata_records(seed=1, count=200)
    a = assign_splits(records, seed=42)
    b = assign_splits(records, seed=43)
    assert a != b


def test_exactly_one_split_per_case():
    records = _standalone_metadata_records(seed=2, count=40) + _pair_metadata_records(seed=2, count=10)
    case_splits = assign_splits(records, seed=7)
    case_ids = {r["case_id"] for r in records}
    assert set(case_splits.keys()) == case_ids
    for split in case_splits.values():
        assert split in SPLIT_NAMES


def test_no_case_or_run_overlap_across_splits():
    records = _standalone_metadata_records(seed=11, count=60) + _pair_metadata_records(seed=11, count=15)
    case_splits = assign_splits(records, seed=3)
    run_splits = run_id_to_split_map(records, case_splits)

    buckets = {name: set() for name in SPLIT_NAMES}
    for run_id, split in run_splits.items():
        buckets[split].add(run_id)

    total_bucketed = sum(len(b) for b in buckets.values())
    assert total_bucketed == len(run_splits)
    for a, b in itertools.combinations(buckets.values(), 2):
        assert a.isdisjoint(b)


def test_pre_post_pair_stays_together():
    records = _pair_metadata_records(seed=5, count=20)
    case_splits = assign_splits(records, seed=9)
    run_splits = run_id_to_split_map(records, case_splits)

    by_case = {}
    for record in records:
        by_case.setdefault(record["case_id"], []).append(record["run_id"])

    for case_id, run_ids in by_case.items():
        assert len(run_ids) == 2
        splits = {run_splits[run_id] for run_id in run_ids}
        assert len(splits) == 1


def test_approximately_70_15_15_case_allocation():
    records = _standalone_metadata_records(seed=21, count=400)
    case_splits = assign_splits(records, seed=99)
    total = len(case_splits)
    counts = {name: 0 for name in SPLIT_NAMES}
    for split in case_splits.values():
        counts[split] += 1

    assert counts["train"] / total == pytest.approx(0.70, abs=0.05)
    assert counts["val"] / total == pytest.approx(0.15, abs=0.05)
    assert counts["test"] / total == pytest.approx(0.15, abs=0.05)


def test_severity_balance_preserved_within_each_split():
    records = _standalone_metadata_records(seed=31, count=400)
    case_splits = assign_splits(records, seed=17)
    case_severity = {r["case_id"]: r["severity_class"] for r in records}

    per_split_counts = {name: {c: 0 for c in SEVERITY_CLASSES} for name in SPLIT_NAMES}
    for case_id, split in case_splits.items():
        per_split_counts[split][case_severity[case_id]] += 1

    for split in SPLIT_NAMES:
        total = sum(per_split_counts[split].values())
        for severity_class in SEVERITY_CLASSES:
            proportion = per_split_counts[split][severity_class] / total
            assert proportion == pytest.approx(0.25, abs=0.10)


@pytest.mark.parametrize(
    "fractions",
    [
        (0.5, 0.25, 0.25 + 1e-3),  # doesn't sum to 1
        (0.0, 0.5, 0.5),  # zero fraction
        (-0.1, 0.6, 0.5),  # negative fraction
        (0.7, 0.15, float("nan")),  # non-finite
    ],
)
def test_invalid_fractions_raise(fractions):
    records = _standalone_metadata_records(seed=1, count=10)
    with pytest.raises(ValueError):
        assign_splits(records, seed=1, train_fraction=fractions[0], val_fraction=fractions[1], test_fraction=fractions[2])


def test_missing_severity_class_raises():
    records = _standalone_metadata_records(seed=1, count=5)
    del records[0]["severity_class"]
    with pytest.raises(ValueError, match="severity_class"):
        assign_splits(records, seed=1)


def test_missing_case_id_raises():
    records = _standalone_metadata_records(seed=1, count=5)
    records[0]["case_id"] = ""
    with pytest.raises(ValueError, match="case_id"):
        assign_splits(records, seed=1)


def test_case_with_no_pre_or_standalone_run_raises():
    records = _pair_metadata_records(seed=1, count=1)
    # Drop the 'pre' record, leaving only 'post' -- ambiguous/insufficient.
    orphan_post = [r for r in records if r["stent_state"] == STENT_STATE_POST]
    with pytest.raises(ValueError, match="no 'pre' or 'standalone' run"):
        assign_splits(orphan_post, seed=1)


def test_empty_metadata_records_raises():
    with pytest.raises(ValueError):
        assign_splits([], seed=1)


def test_non_int_seed_raises_type_error():
    records = _standalone_metadata_records(seed=1, count=5)
    with pytest.raises(TypeError):
        assign_splits(records, seed="not-an-int")


def test_repeated_calls_produce_equivalent_assignments():
    records = _standalone_metadata_records(seed=4, count=50) + _pair_metadata_records(seed=4, count=5)
    results = [assign_splits(records, seed=123) for _ in range(3)]
    assert results[0] == results[1] == results[2]


def test_standalone_case_id_differs_from_run_id_but_case_still_resolves():
    # Step 2's manifest.compute_case_id always hashes the anchor run_id
    # into a *different* id -- case_id is never literally equal to
    # run_id, even for a standalone (single-run) case. What matters is
    # the 1:1 case<->run relationship, which this test exercises.
    records = _standalone_metadata_records(seed=1, count=1)
    (record,) = records
    assert record["case_id"] != record["run_id"]

    case_splits = assign_splits(records, seed=1)
    assert set(case_splits) == {record["case_id"]}
    assert case_splits[record["case_id"]] in SPLIT_NAMES
    # n=1: largest-remainder apportionment deterministically favors the
    # largest requested fraction (train=0.70 by default).
    assert case_splits[record["case_id"]] == "train"


def test_with_split_column_attaches_split_without_mutating_input():
    records = _standalone_metadata_records(seed=1, count=10)
    original = [dict(r) for r in records]
    case_splits = assign_splits(records, seed=1)

    stamped = with_split_column(records, case_splits, key="case_id")

    assert records == original  # input untouched
    assert all(r["split"] is None for r in records)  # build_run_metadata defaults split=None
    assert all(r["split"] == case_splits[r["case_id"]] for r in stamped)


def test_run_id_to_split_map_unknown_case_raises_key_error():
    records = _standalone_metadata_records(seed=1, count=3)
    with pytest.raises(KeyError):
        run_id_to_split_map(records, {})


def test_assign_splits_does_not_mutate_input_records():
    records = _standalone_metadata_records(seed=1, count=10)
    original = [dict(r) for r in records]
    assign_splits(records, seed=1)
    assert records == original
