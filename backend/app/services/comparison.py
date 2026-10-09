"""Patient-vs-healthy-reference comparison (monitoring redesign).

Pure arithmetic over values the simulator has already produced for the
patient run and its healthy reference at the same `t` -- differences,
percentages and a ratio. No physics is computed here.

OVERALL STATUS -- SYNTHETIC, NON-CLINICAL THRESHOLDS
----------------------------------------------------
The status is decided by the pressure-drop ratio: the patient's total
pressure drop across the vessel divided by the healthy reference's, at
the same instant. In this 0D model both pressure drops are the same
flow waveform Q(t) multiplied by a fixed resistance, so the ratio is
the patient-to-reference resistance ratio: it is constant over a
session and does not flicker with the cardiac cycle.

The two thresholds are the ratios the default demo vessel (2.0 mm
radius, 40 mm long, 6 mm lesion) has at the project's own synthetic
severity-class boundaries (docs/mathematical_model.md §7):

- 10% stenosis (healthy/mild boundary)  -> ratio ~1.079, rounded to 1.08
- 50% stenosis (mild/moderate boundary) -> ratio 3.25

so "within healthy range" corresponds to a residual narrowing the
labelling convention would call healthy, "deviating" to mild, and
"significantly deviating" to moderate or worse -- for that vessel
geometry. For other vessel/lesion lengths the same ratio corresponds to
a different percentage. These are synthetic labels chosen to line up
with the ML classes; they are NOT clinical thresholds and must never be
presented as diagnostic.

Flow difference: flow is the imposed input of this model (the same
waveform for patient and reference), so the flow difference is always
zero here. It is still reported, computed from the real values, rather
than hidden.
"""
from __future__ import annotations

from typing import Literal

StatusLevel = Literal["within healthy range", "deviating", "significantly deviating"]

STATUS_WITHIN_HEALTHY_RANGE: StatusLevel = "within healthy range"
STATUS_DEVIATING: StatusLevel = "deviating"
STATUS_SIGNIFICANTLY_DEVIATING: StatusLevel = "significantly deviating"

# Ordered from least to most severe; the index is the status "level".
STATUS_LEVELS: tuple[StatusLevel, ...] = (
    STATUS_WITHIN_HEALTHY_RANGE,
    STATUS_DEVIATING,
    STATUS_SIGNIFICANTLY_DEVIATING,
)

# Synthetic, non-clinical thresholds on the patient/reference
# pressure-drop ratio -- see the module docstring for where they come
# from. A ratio <= WITHIN_HEALTHY_RANGE_MAX_RATIO is "within healthy
# range"; <= DEVIATING_MAX_RATIO is "deviating"; above it, "significantly
# deviating".
WITHIN_HEALTHY_RANGE_MAX_RATIO = 1.08
DEVIATING_MAX_RATIO = 3.25

# Event severity recorded when the status changes to each level.
STATUS_EVENT_SEVERITY: dict[StatusLevel, str] = {
    STATUS_WITHIN_HEALTHY_RANGE: "info",
    STATUS_DEVIATING: "warning",
    STATUS_SIGNIFICANTLY_DEVIATING: "critical",
}


def status_for_pressure_drop_ratio(ratio: float) -> StatusLevel:
    if ratio <= WITHIN_HEALTHY_RANGE_MAX_RATIO:
        return STATUS_WITHIN_HEALTHY_RANGE
    if ratio <= DEVIATING_MAX_RATIO:
        return STATUS_DEVIATING
    return STATUS_SIGNIFICANTLY_DEVIATING


def difference(patient: float, reference: float) -> tuple[float, float]:
    """`(patient - reference, percent of reference)`. The percentage is
    0.0 when the reference value is 0 (never the case for pressure or
    flow in this model, whose flow is strictly positive)."""
    diff = patient - reference
    pct = (diff / reference) * 100.0 if reference != 0 else 0.0
    return diff, pct


def pressure_drop_ratio(patient_drop: float, reference_drop: float) -> float:
    """Patient / reference total pressure drop. 1.0 if the reference
    drop is 0 (impossible here: flow > 0 and resistance > 0)."""
    return patient_drop / reference_drop if reference_drop != 0 else 1.0
