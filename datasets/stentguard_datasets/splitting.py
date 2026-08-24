"""Grouped, stratified train/val/test split assignment for Phase 3
datasets.

The split unit is the CASE (`case_id`), never a row/run/window: a
pre/post-stent pair always shares one `case_id` (see manifest.py), so
grouping by `case_id` is what keeps a pair from being separated across
splits. Stratification key is `severity_class`.

`sklearn` is a declared project dependency (pyproject.toml) but was
NOT actually importable in this environment when this module was
written, so it is not used here -- and even where available,
`sklearn.model_selection.StratifiedGroupKFold` only produces K-fold
partitions, not a direct three-way 70/15/15 split, so a from-scratch
approach is needed either way. This module implements a small,
dependency-free, deterministic grouped-stratified allocator instead
(stdlib `random`/`hashlib`/`math` only):

For each severity class, independently:
  1. collect that class's case_ids,
  2. deterministically shuffle them (seeded per (seed, severity_class)),
  3. allocate them to train/val/test using the largest-remainder
     (Hamilton) apportionment method against the requested fractions,
     which always assigns every case to exactly one split and always
     sums to the exact case count for that class -- no case is ever
     dropped or double-assigned, and no rounding error can silently
     leave a split over/under-full.

This keeps every class's split close to the requested 70/15/15
proportions even for small per-class counts, without ever violating
the one-case-one-split invariant, and without needing an error path
for "small" class sizes as a first-class case. The one situation this
module *does* refuse to guess through is a case whose severity cannot
be determined at all (see `_select_case_anchor_record`) -- that raises
ValueError rather than silently picking an arbitrary run's class.
"""
from __future__ import annotations

import hashlib
import math
import random
from collections.abc import Mapping, Sequence
from typing import Any

SPLIT_TRAIN = "train"
SPLIT_VAL = "val"
SPLIT_TEST = "test"
SPLIT_NAMES: tuple[str, ...] = (SPLIT_TRAIN, SPLIT_VAL, SPLIT_TEST)

# stent_state convention used by this dataset package (matches the
# pre-stent/post-stent naming already used in
# simulation.stentguard_sim.scenarios.presets: simulate_before_stent /
# simulate_after_stent). Not yet enumerated anywhere in schema.py, so
# this is the single source of truth other Step 4 modules import from.
STENT_STATE_STANDALONE = "standalone"
STENT_STATE_PRE = "pre"
STENT_STATE_POST = "post"
STENT_STATES: tuple[str, ...] = (STENT_STATE_STANDALONE, STENT_STATE_PRE, STENT_STATE_POST)

DEFAULT_TRAIN_FRACTION = 0.70
DEFAULT_VAL_FRACTION = 0.15
DEFAULT_TEST_FRACTION = 0.15

_FRACTION_SUM_TOLERANCE = 1e-6


def assign_splits(
    metadata_records: Sequence[Mapping[str, Any]],
    seed: int,
    train_fraction: float = DEFAULT_TRAIN_FRACTION,
    val_fraction: float = DEFAULT_VAL_FRACTION,
    test_fraction: float = DEFAULT_TEST_FRACTION,
) -> dict[str, str]:
    """Assign every unique `case_id` in `metadata_records` to exactly
    one of "train"/"val"/"test", grouped by case and stratified by each
    case's severity_class. Deterministic for a given seed. Returns
    {case_id: split_name} -- apply it to metadata/raw/feature rows with
    `run_id_to_split_map` + `with_split_column`.

    Raises TypeError/ValueError for invalid seed/fractions/records; see
    module docstring for the small-class-size allocation policy.
    """
    _validate_fractions(train_fraction, val_fraction, test_fraction)
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise TypeError(f"seed must be an int, got {type(seed).__name__}")
    if len(metadata_records) == 0:
        raise ValueError("metadata_records must not be empty")

    case_severity = _resolve_case_severity_classes(metadata_records)

    by_class: dict[str, list[str]] = {}
    for case_id, severity_class in case_severity.items():
        by_class.setdefault(severity_class, []).append(case_id)

    fractions = (train_fraction, val_fraction, test_fraction)
    assignment: dict[str, str] = {}
    for severity_class in sorted(by_class):
        case_ids = sorted(by_class[severity_class])
        rng = _seed_rng(seed, severity_class)
        rng.shuffle(case_ids)
        counts = _largest_remainder_counts(len(case_ids), fractions)
        offset = 0
        for split_name, count in zip(SPLIT_NAMES, counts):
            for case_id in case_ids[offset : offset + count]:
                assignment[case_id] = split_name
            offset += count

    return assignment


def run_id_to_split_map(
    metadata_records: Sequence[Mapping[str, Any]], case_splits: Mapping[str, str]
) -> dict[str, str]:
    """{run_id: split_name} for every metadata record, via each
    record's case_id membership in `case_splits`. This is how a
    pre/post pair's two distinct run_ids end up with the same split."""
    result: dict[str, str] = {}
    for record in metadata_records:
        run_id = record["run_id"]
        case_id = record["case_id"]
        if case_id not in case_splits:
            raise KeyError(f"case_id {case_id!r} (run_id={run_id!r}) not present in case_splits")
        result[run_id] = case_splits[case_id]
    return result


def with_split_column(
    records: Sequence[Mapping[str, Any]], split_map: Mapping[str, str], key: str = "run_id"
) -> list[dict[str, Any]]:
    """Return NEW records (shallow copies) with 'split' set from
    split_map[record[key]]. Never mutates the input records/list --
    used to stamp a split onto metadata rows (key="case_id") or
    raw/feature rows (key="run_id", via `run_id_to_split_map`)."""
    result = []
    for record in records:
        lookup_value = record[key]
        if lookup_value not in split_map:
            raise KeyError(f"{key} {lookup_value!r} not present in split_map")
        new_record = dict(record)
        new_record["split"] = split_map[lookup_value]
        result.append(new_record)
    return result


def _resolve_case_severity_classes(
    metadata_records: Sequence[Mapping[str, Any]],
) -> dict[str, str]:
    by_case: dict[str, list[Mapping[str, Any]]] = {}
    for index, record in enumerate(metadata_records):
        case_id = record.get("case_id")
        run_id = record.get("run_id")
        severity_class = record.get("severity_class")
        if not case_id:
            raise ValueError(f"metadata record at index {index} is missing case_id")
        if not run_id:
            raise ValueError(f"metadata record at index {index} is missing run_id")
        if not severity_class:
            raise ValueError(
                f"metadata record at index {index} (run_id={run_id!r}) is missing severity_class"
            )
        by_case.setdefault(case_id, []).append(record)

    return {
        case_id: _select_case_anchor_record(case_id, records)["severity_class"]
        for case_id, records in by_case.items()
    }


def _select_case_anchor_record(
    case_id: str, records: list[Mapping[str, Any]]
) -> Mapping[str, Any]:
    """A case's stratification class comes from its pre-stent run (for
    a pair) or its own run (for a standalone case) -- never the
    post-stent residual, which is a different (usually lower) severity
    by construction."""
    pre_records = [r for r in records if r.get("stent_state") == STENT_STATE_PRE]
    standalone_records = [r for r in records if r.get("stent_state") == STENT_STATE_STANDALONE]

    if pre_records:
        if len(pre_records) > 1:
            raise ValueError(f"case_id {case_id!r} has more than one 'pre' run")
        return pre_records[0]
    if standalone_records:
        if len(standalone_records) > 1:
            raise ValueError(f"case_id {case_id!r} has more than one 'standalone' run")
        return standalone_records[0]

    stent_states = [r.get("stent_state") for r in records]
    raise ValueError(
        f"case_id {case_id!r} has no 'pre' or 'standalone' run to derive its case-level "
        f"severity_class from (stent_state values found: {stent_states!r})"
    )


def _validate_fractions(train_fraction: float, val_fraction: float, test_fraction: float) -> None:
    for name, value in (
        ("train_fraction", train_fraction),
        ("val_fraction", val_fraction),
        ("test_fraction", test_fraction),
    ):
        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
            or value <= 0
        ):
            raise ValueError(f"{name} must be a positive finite number, got {value!r}")
    total = train_fraction + val_fraction + test_fraction
    if abs(total - 1.0) > _FRACTION_SUM_TOLERANCE:
        raise ValueError(
            "train_fraction + val_fraction + test_fraction must sum to 1.0 "
            f"(within {_FRACTION_SUM_TOLERANCE}), got {total!r}"
        )


def _largest_remainder_counts(n: int, fractions: Sequence[float]) -> tuple[int, ...]:
    """Hamilton/largest-remainder apportionment: split `n` items across
    len(fractions) buckets so the counts sum to exactly n while staying
    as close as possible to `fractions`. Deterministic tie-break: among
    equal remainders, the earlier bucket (train, then val, then test)
    wins the extra item."""
    raw = [n * f for f in fractions]
    floors = [math.floor(x) for x in raw]
    remainder = n - sum(floors)
    order = sorted(range(len(fractions)), key=lambda i: (-(raw[i] - floors[i]), i))
    counts = list(floors)
    for i in order[:remainder]:
        counts[i] += 1
    return tuple(counts)


def _seed_rng(seed: int, label: str) -> random.Random:
    """Deterministic local RNG derived from (seed, label). Never
    touches the global `random` module state."""
    payload = f"{seed}:{label}".encode("utf-8")
    digest = hashlib.sha256(payload).digest()
    integer_seed = int.from_bytes(digest[:8], "big")
    return random.Random(integer_seed)
