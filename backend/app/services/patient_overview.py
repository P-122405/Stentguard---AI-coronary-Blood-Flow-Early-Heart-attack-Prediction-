"""Patient list for the patient-first monitoring dashboard (monitoring
redesign): one row per patient with what the list needs to show --
label, vessel, lesion severity, stent model/effectiveness/deployment
state -- and whether the patient can be monitored.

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
from backend.app.services.clinical_scenario import _select_latest_deployed_stent, _select_latest_lesion
from backend.app.services.patient_repository import PatientRepository
from backend.app.services.vessel_repository import VesselRepository

NO_VESSEL_REASON = "No vessel recorded for this patient -- add one under Add patient."
NO_DEPLOYED_STENT_REASON = "No deployed stent recorded for this vessel -- monitoring compares a stented vessel."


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
        monitorable=deployed is not None,
        not_monitorable_reason=None if deployed is not None else NO_DEPLOYED_STENT_REASON,
    )


def build_patient_overview(patients: PatientRepository, vessels: VesselRepository) -> list[PatientOverviewEntry]:
    return [_overview_entry(patient, vessels) for patient in patients.list_all()]
