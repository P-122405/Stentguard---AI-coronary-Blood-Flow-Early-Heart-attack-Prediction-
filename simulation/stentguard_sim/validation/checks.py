"""Small, reusable, pure predicate functions used by the pytest
validation suite (tests/simulation/). Kept separate from the tests
themselves so the same checks could later be reused by a dataset-QA
pass in Phase 2C+/Phase 3, without duplicating logic.
"""
from __future__ import annotations

import math
from collections.abc import Sequence


def all_finite(values: Sequence[float]) -> bool:
    return all(math.isfinite(v) for v in values)


def all_positive(values: Sequence[float]) -> bool:
    return all(v > 0 for v in values)


def is_strictly_increasing(values: Sequence[float]) -> bool:
    return all(b > a for a, b in zip(values, values[1:]))


def is_non_decreasing(values: Sequence[float]) -> bool:
    return all(b >= a for a, b in zip(values, values[1:]))
