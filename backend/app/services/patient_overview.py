"""Patient list for the patient-first monitoring dashboard (monitoring
redesign): one row per patient with what the list needs to show --
label, vessel, lesion severity, stent model/effectiveness/deployment
state, the narrowing left after the stent -- and whether the patient
can be monitored.

Read-only composition of the existing repositories. "Which lesion" and
"which stent" use the exact selection rules the simulation itself uses
(`clinical_scenario._select_latest_lesion` /
`_select_latest_deployed_stent`), so the list always shows the values
Start Monitoring will actually simulate. A patient's vessel is their
most recently created one (multiple vessels per patient are not
compared side by side in this prototype).
"""
from __future__ import annotations

import sqlite3

from backend.app.schemas.monitoring import PatientOverviewEntry
from backend.app.services.clinical_scenario import (
    ClinicalConfigurationError,
    ClinicalOwnershipError,
    _select_latest_deployed_stent,
    _select_latest_lesion,
    build_clinical_scenario_config,
)
from backend.app.schemas.scenario import ScenarioConfig
from backend.app.services.comparison import pressure_drop_ratio, status_for_pressure_drop_ratio
from backend.app.services.healthy_reference import healthy_reference_config
from backend.app.services.patient_repository import PatientRepository
from backend.app.services.simulation_session import _run_scenario
from backend.app.services.vessel_repository import VesselRepository
from simulation.stentguard_sim.physics.stent import apply_stent

NO_VESSEL_REASON = "No vessel recorded for this patient -- add one under Add patient."
NO_DEPLOYED_STENT_REASON = "No deployed stent recorded for this vessel -- monitoring compares a stented vessel."


def _monitoring_config(patient: sqlite3.Row, vessel: sqlite3.Row, vessels: VesselRepository) -> ScenarioConfig | None:
    """The configuration Start Monitoring will simulate, built with the
    same `build_clinical_scenario_config` the monitoring start uses (same
    lesion/stent selection, same 0.85 fallback for a stent with no
    recorded effectiveness). `None` if it cannot be built (the start
    would fail the same way)."""
    try:
        return build_clinical_scenario_config(
            vessel_id=vessel["vessel_id"],
            patient_id=patient["patient_id"],
            procedure_id=vessel["procedure_id"],
            vessels=vessels,
        ).scenario_config
    except (ClinicalConfigurationError, ClinicalOwnershipError, ValueError):
        return None


def _residual_stenosis_pct(config: ScenarioConfig) -> float:
    """The stenosis percentage that configuration simulates: the
    simulator's own `apply_stent` -- imported, never reimplemented here."""
    if not config.stent.present or config.stent.effectiveness is None:
        return config.stenosis.severity_pct
    return apply_stent(config.stenosis.severity_pct, config.stent.effectiveness)


def _comparison_status(config: ScenarioConfig) -> tuple[str, float]:
    """The physics comparison status monitoring will show for this
    configuration: the patient run and its healthy reference through the
    same `_run_scenario` path a session uses, compared on peak pressure
    drop. The patient/reference drop ratio is the same at every instant in
    this model (both are the same flow times a fixed resistance), so the
    peak ratio is the ratio every frame carries."""
    patient = _run_scenario(config)
    reference = _run_scenario(healthy_reference_config(config))
    drop_ratio = pressure_drop_ratio(max(patient.pressure_drop.total), max(reference.pressure_drop.total))
    return status_for_pressure_drop_ratio(drop_ratio), drop_ratio


def _overview_entry(patient: sqlite3.Row, vessels: VesselRepository) -> PatientOverviewEntry:
    patient_vessels = vessels.list_for_patient(patient["patient_id"])
    if not patient_vessels:
        return PatientOverviewEntry(
            patient_id=patient["patient_id"],
            label=patient["label"],
            monitorable=False,
            not_monitorable_reason=NO_VESSEL_REASON,
        )

    vessel = patient_vessels[-1]
    lesion = _select_latest_lesion(vessels.list_lesions(vessel["vessel_id"]))
    stents = vessels.list_stents(vessel["vessel_id"])
    deployed = _select_latest_deployed_stent(stents)
    # Show the stent that will be simulated; if none is deployed, show
    # the latest recorded one so its (non-deployed) state is visible.
    shown_stent = deployed if deployed is not None else (stents[-1] if stents else None)
    config = _monitoring_config(patient, vessel, vessels) if deployed is not None else None
    status, drop_ratio = _comparison_status(config) if config is not None else (None, None)

    return PatientOverviewEntry(
        patient_id=patient["patient_id"],
        label=patient["label"],
        procedure_id=vessel["procedure_id"],
        vessel_id=vessel["vessel_id"],
        vessel_name=vessel["name"],
        baseline_radius_mm=vessel["baseline_radius_mm"],
        baseline_length_mm=vessel["baseline_length_mm"],
        lesion_severity_pct=lesion["severity_pct"] if lesion is not None else None,
        stent_model=shown_stent["model_name"] if shown_stent is not None else None,
        stent_effectiveness=shown_stent["effectiveness"] if shown_stent is not None else None,
        stent_deployment_state=shown_stent["deployment_state"] if shown_stent is not None else None,
        progression_final_effectiveness=(
            shown_stent["progression_final_effectiveness"] if shown_stent is not None else None
        ),
        progression_duration_s=shown_stent["progression_duration_s"] if shown_stent is not None else None,
        progression_shape=shown_stent["progression_shape"] if shown_stent is not None else None,
        residual_stenosis_pct=_residual_stenosis_pct(config) if config is not None else None,
        comparison_status=status,
        pressure_drop_ratio=drop_ratio,
        monitorable=deployed is not None,
        not_monitorable_reason=None if deployed is not None else NO_DEPLOYED_STENT_REASON,
    )


def build_patient_overview(patients: PatientRepository, vessels: VesselRepository) -> list[PatientOverviewEntry]:
    return [_overview_entry(patient, vessels) for patient in patients.list_all()]
