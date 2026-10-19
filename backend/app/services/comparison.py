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

from backend.app.schemas.simulation import ComparisonSummary
from backend.app.services.alarm_thresholds import ALARM_THRESHOLDS
from simulation.stentguard_sim.results import SimulationResult
from simulation.stentguard_sim.units import m_to_mm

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
# deviating". The values come from config/alarm_thresholds.json (8% and 225%
# deviation, i.e. ratios 1.08 and 3.25); see alarm_thresholds.py.
WITHIN_HEALTHY_RANGE_MAX_RATIO = ALARM_THRESHOLDS.within_healthy_range_max_ratio
DEVIATING_MAX_RATIO = ALARM_THRESHOLDS.deviating_max_ratio

_M2_TO_MM2 = 1e6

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


# --------------------------------------------------------------------------
# Physics comparison vs. ML classifier (comparison view)
# --------------------------------------------------------------------------
# The two thresholds above were placed at the ratios the default vessel
# has at the ML labelling convention's 10% (healthy/mild) and 50%
# (mild/moderate) class boundaries, so each status level corresponds to
# ML classes as below. "moderate" and "severe" both sit above 50% and
# both map to the top level.
STATUS_FOR_ML_CLASS: dict[str, StatusLevel] = {
    "healthy": STATUS_WITHIN_HEALTHY_RANGE,
    "mild": STATUS_DEVIATING,
    "moderate": STATUS_SIGNIFICANTLY_DEVIATING,
    "severe": STATUS_SIGNIFICANTLY_DEVIATING,
}


def ml_agrees_with_status(ml_flow_state: str | None, status: StatusLevel) -> bool | None:
    """Whether the ML class falls in the same band as the physics status.
    `None` when there is no prediction yet or the class is unknown --
    no agreement is claimed either way."""
    if ml_flow_state is None or ml_flow_state not in STATUS_FOR_ML_CLASS:
        return None
    return STATUS_FOR_ML_CLASS[ml_flow_state] == status


def ratio(patient: float, reference: float) -> float:
    """Patient / reference; 1.0 when the reference is 0 (the two are
    then identical in this model: both 0)."""
    return patient / reference if reference != 0 else 1.0


def build_comparison_summary(patient: SimulationResult, reference: SimulationResult) -> ComparisonSummary:
    """Per-session patient vs. reference values for the comparison panel
    and the vessel annotations. Reads what the simulator produced for the
    two cached runs; the only operations are max, difference, ratio, x2
    (radius -> diameter) and m -> mm unit conversion."""
    p_params, r_params = patient.parameters, reference.parameters
    p_stenosis = patient.scenario.stenosis_percentage
    r_stenosis = reference.scenario.stenosis_percentage
    p_diameter = 2 * m_to_mm(p_params.effective_radius_m)
    r_diameter = 2 * m_to_mm(r_params.effective_radius_m)
    p_area = p_params.effective_area_m2 * _M2_TO_MM2
    r_area = r_params.effective_area_m2 * _M2_TO_MM2
    p_drop, r_drop = max(patient.pressure_drop.total), max(reference.pressure_drop.total)
    p_vel, r_vel = max(patient.velocity.stenosis), max(reference.velocity.stenosis)
    p_res, r_res = p_params.resistance_total_pa_s_m3, r_params.resistance_total_pa_s_m3
    return ComparisonSummary(
        patient_stenosis_pct=p_stenosis,
        reference_stenosis_pct=r_stenosis,
        stenosis_difference_pct_points=p_stenosis - r_stenosis,
        patient_min_lumen_diameter_mm=p_diameter,
        reference_min_lumen_diameter_mm=r_diameter,
        min_lumen_diameter_difference_mm=p_diameter - r_diameter,
        patient_lumen_area_mm2=p_area,
        reference_lumen_area_mm2=r_area,
        lumen_area_difference_mm2=p_area - r_area,
        lumen_area_pct_of_reference=ratio(p_area, r_area) * 100.0,
        patient_peak_pressure_drop_mmhg=p_drop,
        reference_peak_pressure_drop_mmhg=r_drop,
        peak_pressure_drop_difference_mmhg=p_drop - r_drop,
        peak_pressure_drop_ratio=pressure_drop_ratio(p_drop, r_drop),
        patient_peak_stenosis_velocity_m_s=p_vel,
        reference_peak_stenosis_velocity_m_s=r_vel,
        peak_stenosis_velocity_difference_m_s=p_vel - r_vel,
        peak_stenosis_velocity_ratio=ratio(p_vel, r_vel),
        patient_resistance_pa_s_m3=p_res,
        reference_resistance_pa_s_m3=r_res,
        resistance_ratio=ratio(p_res, r_res),
        within_healthy_range_max_ratio=WITHIN_HEALTHY_RANGE_MAX_RATIO,
        deviating_max_ratio=DEVIATING_MAX_RATIO,
    )
