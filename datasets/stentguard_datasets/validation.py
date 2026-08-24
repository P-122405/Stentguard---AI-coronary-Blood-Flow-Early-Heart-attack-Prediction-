"""Mechanical validation for Phase 3 datasets (metadata / raw
trajectory / feature layers).

Pure functions over plain records (list[dict]-like rows) -- no
filesystem access, no dataset generation. Every check either passes
silently (returns None) or raises `ValueError` with an actionable
message, matching the existing Phase 2 style (see
`simulation.stentguard_sim.parameters._require`): this codebase has no
prior custom exception hierarchy, so individual checks stay plain
ValueError for easy `pytest.raises(ValueError)` testing. The one
addition is `DatasetValidationError` (itself a ValueError subclass),
raised only by the aggregate `validate_dataset()` when it needs to
report more than one failure at once.

Canonical definitions are always imported, never re-declared:
    schema.py     -- RAW_COLUMNS / FEATURE_COLUMNS / LEAKAGE_COLUMNS
    sampling.py   -- SamplingRanges / FIXED_* parameter values
    splitting.py  -- SPLIT_NAMES / STENT_STATE_*
    simulation.stentguard_sim.scenarios -- SEVERITY_CLASSES / classify_severity
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from datasets.stentguard_datasets.schema import FEATURE_COLUMNS, LEAKAGE_COLUMNS, RAW_COLUMNS
from datasets.stentguard_datasets.sampling import (
    DEFAULT_SAMPLING_RANGES,
    FIXED_BLOOD_VISCOSITY_PA_S,
    FIXED_DURATION_S,
    FIXED_REFERENCE_PRESSURE_MMHG,
    FIXED_STENOSIS_LENGTH_MM,
    FIXED_TIMESTEP_S,
    FIXED_VESSEL_LENGTH_MM,
    SamplingRanges,
)
from datasets.stentguard_datasets.splitting import SPLIT_NAMES
from simulation.stentguard_sim.scenarios import SEVERITY_CLASSES, classify_severity

DEFAULT_CLASS_BALANCE_TOLERANCE = 0.10
"""Absolute tolerance (fraction of total, e.g. 0.10 == 10 percentage
points) each class's observed proportion may deviate from its target
proportion before `check_class_balance` rejects it. Deliberately loose:
finite/small samples cannot hit an exact 25%-per-class split, and
stent-pair sampling is restricted to moderate/severe (Step 2), which
skews the *run*-level distribution away from a flat 25% even when
standalone-run sampling itself targets equal class probability."""

_NUMERIC_TYPES = (int, float)


class DatasetValidationError(ValueError):
    """Raised by `validate_dataset()` when one or more checks fail.
    `.errors` holds every individual failure message (not just the
    first), so a caller can see the full picture in one pass."""

    def __init__(self, message: str, errors: Sequence[str] = ()):
        self.errors = list(errors)
        full_message = message
        if self.errors:
            full_message += "\n" + "\n".join(f"- {e}" for e in self.errors)
        super().__init__(full_message)


class ValidationReport:
    """Result of `validate_dataset(..., raise_on_error=False)`."""

    def __init__(self, errors: Sequence[str]):
        self.errors = list(errors)

    @property
    def is_valid(self) -> bool:
        return not self.errors

    def __bool__(self) -> bool:
        return self.is_valid

    def __repr__(self) -> str:
        return f"ValidationReport(is_valid={self.is_valid}, errors={self.errors!r})"


# --------------------------------------------------------------------------
# 1. Finite numeric values
# --------------------------------------------------------------------------


def check_finite(records: Sequence[Mapping[str, Any]], label: str = "records") -> None:
    """No NaN/+Inf/-Inf in any numeric field of any record. `None` is
    treated as "not applicable" (e.g. pre_stent_stenosis_percentage on
    a standalone run) and skipped, never counted as a violation."""
    violations = []
    for index, record in enumerate(records):
        for key, value in record.items():
            if isinstance(value, bool) or value is None:
                continue
            if isinstance(value, _NUMERIC_TYPES) and not math.isfinite(value):
                violations.append(f"{label}[{index}].{key} = {value!r}")
    if violations:
        raise ValueError(f"non-finite value(s) found in {label}: " + "; ".join(violations))


# --------------------------------------------------------------------------
# 2. Severity label validity
# --------------------------------------------------------------------------


def check_severity_labels(metadata_records: Sequence[Mapping[str, Any]]) -> None:
    """severity_class must be a real Phase 2 SEVERITY_CLASSES key, and
    must match classify_severity(stenosis_percentage) exactly -- the
    real Phase 2 implementation is the sole source of truth, the
    thresholds are never duplicated here."""
    violations = []
    for index, record in enumerate(metadata_records):
        severity_class = record.get("severity_class")
        stenosis_percentage = record.get("stenosis_percentage")
        run_id = record.get("run_id")
        if severity_class not in SEVERITY_CLASSES:
            violations.append(
                f"metadata[{index}] (run_id={run_id!r}): severity_class={severity_class!r} "
                f"is not one of {sorted(SEVERITY_CLASSES)}"
            )
            continue
        expected = classify_severity(stenosis_percentage)
        if expected != severity_class:
            violations.append(
                f"metadata[{index}] (run_id={run_id!r}): severity_class={severity_class!r} "
                f"but classify_severity(stenosis_percentage={stenosis_percentage!r}) = {expected!r}"
            )
    if violations:
        raise ValueError("invalid severity_class value(s): " + "; ".join(violations))


# --------------------------------------------------------------------------
# 3. Parameter range validation
# --------------------------------------------------------------------------


def check_parameter_ranges(
    metadata_records: Sequence[Mapping[str, Any]],
    ranges: SamplingRanges = DEFAULT_SAMPLING_RANGES,
) -> None:
    """Every sampled/fixed parameter must fall inside the Phase 3
    declared ranges (sampling.py) -- never re-declared here."""
    violations = []
    for index, record in enumerate(metadata_records):
        run_id = record.get("run_id")

        def fail(message: str) -> None:
            violations.append(f"metadata[{index}] (run_id={run_id!r}): {message}")

        severity_class = record.get("severity_class")
        stenosis_percentage = record.get("stenosis_percentage")
        if severity_class in SEVERITY_CLASSES and stenosis_percentage is not None:
            low, high = SEVERITY_CLASSES[severity_class]
            if not (low <= stenosis_percentage <= high):
                fail(
                    f"stenosis_percentage={stenosis_percentage!r} outside its severity_class "
                    f"{severity_class!r} range [{low}, {high}]"
                )

        _check_in_range(fail, record, "heart_rate_bpm", ranges.heart_rate_bpm)
        _check_in_range(fail, record, "mean_flow_ml_s", ranges.mean_flow_ml_s)
        _check_in_range(fail, record, "waveform_amplitude", ranges.waveform_amplitude)
        _check_in_range(fail, record, "baseline_radius_mm", ranges.baseline_radius_mm)

        _check_fixed(fail, record, "blood_viscosity_pa_s", FIXED_BLOOD_VISCOSITY_PA_S)
        _check_fixed(fail, record, "vessel_length_mm", FIXED_VESSEL_LENGTH_MM)
        _check_fixed(fail, record, "stenosis_length_mm", FIXED_STENOSIS_LENGTH_MM)
        _check_fixed(fail, record, "reference_pressure_mmhg", FIXED_REFERENCE_PRESSURE_MMHG)
        # duration_s/timestep_s are not schema.METADATA_COLUMNS today, so
        # this only fires if some future caller adds them to a record --
        # "if represented in metadata must match" is exactly the checked
        # condition, since _check_fixed already no-ops on an absent key.
        _check_fixed(fail, record, "duration_s", FIXED_DURATION_S)
        _check_fixed(fail, record, "timestep_s", FIXED_TIMESTEP_S)

        stent_effectiveness = record.get("stent_effectiveness")
        if stent_effectiveness is not None:
            _check_in_range(fail, record, "stent_effectiveness", ranges.stent_effectiveness)

    if violations:
        raise ValueError("parameter(s) out of range: " + "; ".join(violations))


def _check_in_range(fail, record, key: str, bounds: tuple[float, float]) -> None:
    if key not in record or record[key] is None:
        return
    value = record[key]
    low, high = bounds
    if not (low <= value <= high):
        fail(f"{key}={value!r} outside declared range [{low}, {high}]")


def _check_fixed(fail, record, key: str, expected: float) -> None:
    if key not in record or record[key] is None:
        return
    value = record[key]
    if not math.isclose(value, expected, rel_tol=1e-9, abs_tol=1e-12):
        fail(f"{key}={value!r} does not match the fixed value {expected!r}")


# --------------------------------------------------------------------------
# 4. Referential integrity
# --------------------------------------------------------------------------


def check_referential_integrity(
    metadata_records: Sequence[Mapping[str, Any]],
    raw_records: Sequence[Mapping[str, Any]] | None = None,
    feature_records: Sequence[Mapping[str, Any]] | None = None,
) -> None:
    violations: list[str] = []

    metadata_run_ids = []
    seen: set[str] = set()
    for index, record in enumerate(metadata_records):
        run_id = record.get("run_id")
        case_id = record.get("case_id")
        if not run_id:
            violations.append(f"metadata[{index}]: empty/missing run_id")
        if not case_id:
            violations.append(f"metadata[{index}]: empty/missing case_id")
        if run_id:
            if run_id in seen:
                violations.append(f"metadata: duplicate run_id {run_id!r}")
            seen.add(run_id)
            metadata_run_ids.append(run_id)
    metadata_run_id_set = set(metadata_run_ids)

    if raw_records is not None:
        raw_run_ids = set()
        for index, record in enumerate(raw_records):
            run_id = record.get("run_id")
            if not run_id:
                violations.append(f"raw[{index}]: empty/missing run_id")
            else:
                raw_run_ids.add(run_id)
        orphans = raw_run_ids - metadata_run_id_set
        if orphans:
            violations.append(f"raw: run_id(s) with no matching metadata record: {sorted(orphans)}")

    if feature_records is not None:
        feature_run_ids = set()
        seen_windows: set[tuple[str, Any]] = set()
        for index, record in enumerate(feature_records):
            run_id = record.get("run_id")
            if not run_id:
                violations.append(f"feature[{index}]: empty/missing run_id")
            else:
                feature_run_ids.add(run_id)
            window_index = record.get("window_index")
            window_key = (run_id, window_index)
            if window_key in seen_windows:
                violations.append(
                    f"feature: duplicate (run_id, window_index) = {window_key!r}"
                )
            seen_windows.add(window_key)
        orphans = feature_run_ids - metadata_run_id_set
        if orphans:
            violations.append(
                f"feature: run_id(s) with no matching metadata record: {sorted(orphans)}"
            )

    if violations:
        raise ValueError("referential integrity violation(s): " + "; ".join(violations))


# --------------------------------------------------------------------------
# 5. Split integrity
# --------------------------------------------------------------------------


def check_split_integrity(metadata_records: Sequence[Mapping[str, Any]]) -> None:
    """split must be a known SPLIT_NAMES value, and every record
    belonging to the same case_id (which includes a pre/post pair)
    must carry the same split."""
    violations = []
    case_splits: dict[str, set[str]] = {}
    for index, record in enumerate(metadata_records):
        split = record.get("split")
        run_id = record.get("run_id")
        case_id = record.get("case_id")
        if split is None:
            continue
        if split not in SPLIT_NAMES:
            violations.append(
                f"metadata[{index}] (run_id={run_id!r}): split={split!r} not in {SPLIT_NAMES}"
            )
            continue
        if case_id:
            case_splits.setdefault(case_id, set()).add(split)

    for case_id, splits in case_splits.items():
        if len(splits) > 1:
            violations.append(f"case_id {case_id!r} spans multiple splits: {sorted(splits)}")

    if violations:
        raise ValueError("split integrity violation(s): " + "; ".join(violations))


# --------------------------------------------------------------------------
# 6. Class balance
# --------------------------------------------------------------------------


def check_class_balance(
    labels: Sequence[str],
    expected_classes: Sequence[str] | None = None,
    target_proportions: Mapping[str, float] | None = None,
    tolerance: float = DEFAULT_CLASS_BALANCE_TOLERANCE,
) -> None:
    """Assert every class's observed share of `labels` is within
    `tolerance` (absolute, e.g. 0.10 = 10 percentage points) of its
    target share. Defaults to an equal target across `expected_classes`
    (or the classes actually observed, if not given) -- this
    deliberately does NOT demand an exact 25%-per-class split."""
    if len(labels) == 0:
        raise ValueError("cannot check class balance: no labels supplied")

    classes = list(expected_classes) if expected_classes is not None else sorted(set(labels))
    if target_proportions is None:
        target_proportions = {c: 1.0 / len(classes) for c in classes}

    total = len(labels)
    counts = {c: 0 for c in classes}
    for label in labels:
        if label in counts:
            counts[label] += 1

    violations = []
    for cls in classes:
        observed = counts[cls] / total
        target = target_proportions[cls]
        if abs(observed - target) > tolerance:
            violations.append(
                f"class {cls!r}: observed proportion {observed:.3f} deviates from target "
                f"{target:.3f} by more than tolerance {tolerance:.3f}"
            )
    if violations:
        raise ValueError("class balance violation(s): " + "; ".join(violations))


def check_metadata_class_balance(
    metadata_records: Sequence[Mapping[str, Any]],
    tolerance: float = DEFAULT_CLASS_BALANCE_TOLERANCE,
) -> None:
    """Row/run-level severity_class balance across metadata_records."""
    labels = [record["severity_class"] for record in metadata_records]
    check_class_balance(labels, expected_classes=sorted(SEVERITY_CLASSES), tolerance=tolerance)


# --------------------------------------------------------------------------
# 7. Leakage-column check
# --------------------------------------------------------------------------


def check_leakage_columns(feature_records: Sequence[Mapping[str, Any]]) -> None:
    """The feature table must never contain any LEAKAGE_COLUMNS
    (schema.py) key, mechanically -- not just by convention."""
    present_leakage_columns: set[str] = set()
    for record in feature_records:
        present_leakage_columns |= set(record.keys()) & set(LEAKAGE_COLUMNS)
    if present_leakage_columns:
        raise ValueError(
            "feature table contains leakage column(s): " + ", ".join(sorted(present_leakage_columns))
        )


# --------------------------------------------------------------------------
# 8 / 9. Required feature / raw schema
# --------------------------------------------------------------------------


def check_required_feature_columns(feature_records: Sequence[Mapping[str, Any]]) -> None:
    _check_exact_columns(feature_records, FEATURE_COLUMNS, label="feature")


def check_required_raw_columns(raw_records: Sequence[Mapping[str, Any]]) -> None:
    _check_exact_columns(raw_records, RAW_COLUMNS, label="raw")


def _check_exact_columns(
    records: Sequence[Mapping[str, Any]], expected_columns: Sequence[str], label: str
) -> None:
    if len(records) == 0:
        raise ValueError(f"cannot validate {label} schema: no records supplied")
    expected = set(expected_columns)
    violations = []
    for index, record in enumerate(records):
        actual = set(record.keys())
        if actual != expected:
            missing = expected - actual
            extra = actual - expected
            violations.append(f"{label}[{index}]: missing={sorted(missing)}, extra={sorted(extra)}")
    if violations:
        raise ValueError(f"{label} schema mismatch: " + "; ".join(violations))


# --------------------------------------------------------------------------
# 10. Manifest / count consistency (optional -- no manifest artifact
# exists yet; every argument here is optional and only what's supplied
# is checked)
# --------------------------------------------------------------------------


def check_run_counts(
    metadata_records: Sequence[Mapping[str, Any]],
    raw_records: Sequence[Mapping[str, Any]] | None = None,
    feature_records: Sequence[Mapping[str, Any]] | None = None,
    expected_run_count: int | None = None,
) -> None:
    metadata_run_ids = [r["run_id"] for r in metadata_records]
    metadata_run_id_set = set(metadata_run_ids)
    violations = []

    if len(metadata_run_ids) != len(metadata_run_id_set):
        violations.append("duplicate run_id value(s) detected in metadata_records")

    if expected_run_count is not None and len(metadata_run_id_set) != expected_run_count:
        violations.append(
            f"metadata run count {len(metadata_run_id_set)} != expected_run_count {expected_run_count}"
        )

    if raw_records is not None:
        raw_run_ids = {r["run_id"] for r in raw_records}
        missing = metadata_run_id_set - raw_run_ids
        if missing:
            violations.append(f"run_id(s) present in metadata but absent from raw trajectory: {sorted(missing)}")

    if feature_records is not None:
        feature_run_ids = {r["run_id"] for r in feature_records}
        missing = metadata_run_id_set - feature_run_ids
        if missing:
            violations.append(f"run_id(s) present in metadata but absent from features: {sorted(missing)}")

    if violations:
        raise ValueError("run count inconsistency: " + "; ".join(violations))


# --------------------------------------------------------------------------
# 11. Monotonicity spot check (dataset-level sanity only -- never
# reimplements or calls the simulator)
# --------------------------------------------------------------------------


def assert_monotonic_relationship(
    records: Sequence[Mapping[str, Any]],
    x_key: str,
    y_key: str,
    group_keys: Sequence[str] = (),
) -> None:
    """Group `records` by `group_keys` (e.g. the non-severity scenario
    parameters); within each group, sort by `x_key` and assert `y_key`
    is strictly increasing. Intended use: with x_key="stenosis_percentage"
    and y_key="pressure_drop_total_mean", holding heart rate/flow/etc.
    fixed, higher stenosis should mean strictly higher pressure drop."""
    groups: dict[tuple[Any, ...], list[Mapping[str, Any]]] = {}
    for record in records:
        key = tuple(record[k] for k in group_keys)
        groups.setdefault(key, []).append(record)

    violations = []
    for group_key, group_records in groups.items():
        ordered = sorted(group_records, key=lambda r: r[x_key])
        for prev, curr in zip(ordered, ordered[1:]):
            if not (curr[y_key] > prev[y_key]):
                violations.append(
                    f"group {group_key!r}: {x_key}={prev[x_key]!r}->{curr[x_key]!r} did not "
                    f"strictly increase {y_key} ({prev[y_key]!r} -> {curr[y_key]!r})"
                )
    if violations:
        raise ValueError(
            f"monotonicity violation(s) for {x_key} -> {y_key}: " + "; ".join(violations)
        )


# --------------------------------------------------------------------------
# 12. Reproducibility support
# --------------------------------------------------------------------------

# generated_at is intentionally excluded: it's metadata-only wall-clock
# time, never part of a run's deterministic identity (manifest.py).
_REPRODUCIBILITY_IGNORED_KEYS = frozenset({"generated_at"})


def compare_metadata_records(
    expected: Mapping[str, Any], actual: Mapping[str, Any], numeric_tolerance: float = 0.0
) -> list[str]:
    """Field-by-field comparison of two metadata records. Sampling
    identity fields (run_id, case_id, seed, ...) and non-numeric fields
    must match exactly; numeric resolved-parameter fields compare with
    `numeric_tolerance` (default 0.0 = exact). Returns a list of
    human-readable mismatches (empty == equivalent)."""
    mismatches = []
    keys = (set(expected) | set(actual)) - _REPRODUCIBILITY_IGNORED_KEYS
    for key in sorted(keys):
        if key not in expected:
            mismatches.append(f"{key}: missing in expected")
            continue
        if key not in actual:
            mismatches.append(f"{key}: missing in actual")
            continue
        e, a = expected[key], actual[key]
        if _is_numeric(e) and _is_numeric(a):
            if not math.isclose(e, a, rel_tol=numeric_tolerance, abs_tol=numeric_tolerance) and e != a:
                mismatches.append(f"{key}: {e!r} != {a!r}")
        elif e != a:
            mismatches.append(f"{key}: {e!r} != {a!r}")
    return mismatches


def assert_metadata_records_equivalent(
    expected: Mapping[str, Any], actual: Mapping[str, Any], numeric_tolerance: float = 0.0
) -> None:
    mismatches = compare_metadata_records(expected, actual, numeric_tolerance=numeric_tolerance)
    if mismatches:
        raise DatasetValidationError("metadata records are not equivalent", mismatches)


def compare_numeric_rows(
    expected: Mapping[str, Any],
    actual: Mapping[str, Any],
    tolerance: float = 1e-9,
    ignore_keys: Sequence[str] = (),
) -> list[str]:
    """Like `compare_metadata_records` but intended for raw/feature
    rows: numeric fields compare with `tolerance` by default (not
    exact), reflecting that these are computed/simulated values rather
    than sampling-identity fields."""
    ignored = set(ignore_keys) | _REPRODUCIBILITY_IGNORED_KEYS
    mismatches = []
    keys = (set(expected) | set(actual)) - ignored
    for key in sorted(keys):
        if key not in expected:
            mismatches.append(f"{key}: missing in expected")
            continue
        if key not in actual:
            mismatches.append(f"{key}: missing in actual")
            continue
        e, a = expected[key], actual[key]
        if _is_numeric(e) and _is_numeric(a):
            if not math.isclose(e, a, rel_tol=tolerance, abs_tol=tolerance):
                mismatches.append(f"{key}: {e!r} != {a!r} (tolerance={tolerance})")
        elif e != a:
            mismatches.append(f"{key}: {e!r} != {a!r}")
    return mismatches


def _is_numeric(value: Any) -> bool:
    return isinstance(value, _NUMERIC_TYPES) and not isinstance(value, bool)


# --------------------------------------------------------------------------
# Aggregate entry point
# --------------------------------------------------------------------------


def validate_dataset(
    metadata_records: Sequence[Mapping[str, Any]],
    raw_records: Sequence[Mapping[str, Any]] | None = None,
    feature_records: Sequence[Mapping[str, Any]] | None = None,
    class_balance_tolerance: float = DEFAULT_CLASS_BALANCE_TOLERANCE,
    expected_run_count: int | None = None,
    raise_on_error: bool = True,
) -> ValidationReport:
    """Run every applicable check and collect ALL failures (not just
    the first). Raises `DatasetValidationError` by default; pass
    `raise_on_error=False` to get a `ValidationReport` back instead."""
    checks: list[Any] = [
        lambda: check_finite(metadata_records, "metadata"),
        lambda: check_severity_labels(metadata_records),
        lambda: check_parameter_ranges(metadata_records),
        lambda: check_referential_integrity(metadata_records, raw_records, feature_records),
        lambda: check_split_integrity(metadata_records),
        lambda: check_metadata_class_balance(metadata_records, tolerance=class_balance_tolerance),
        lambda: check_run_counts(
            metadata_records,
            raw_records=raw_records,
            feature_records=feature_records,
            expected_run_count=expected_run_count,
        ),
    ]
    if raw_records is not None:
        checks.append(lambda: check_required_raw_columns(raw_records))
        checks.append(lambda: check_finite(raw_records, "raw"))
    if feature_records is not None:
        checks.append(lambda: check_required_feature_columns(feature_records))
        checks.append(lambda: check_leakage_columns(feature_records))
        checks.append(lambda: check_finite(feature_records, "features"))

    errors: list[str] = []
    for check in checks:
        try:
            check()
        except ValueError as exc:
            errors.append(str(exc))

    report = ValidationReport(errors)
    if raise_on_error and errors:
        raise DatasetValidationError(f"dataset validation failed with {len(errors)} error(s)", errors)
    return report
