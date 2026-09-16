"""Tests for backend/app/services/clinical_scenario.py (Core Phase 2I):
the clinical vessel/lesion/stent -> ScenarioConfig builder.

Matches tests/backend/test_vessel_repository.py's own style: a direct
`init_db(Path(":memory:"))` connection plus the real repositories, no
FastAPI TestClient -- this is a service-layer unit test suite, not an
API test suite (see tests/backend/test_monitoring_endpoint.py for the
API-level coverage of the same feature).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from backend.app.core.db import init_db
from backend.app.services.clinical_scenario import (
    ClinicalConfigurationError,
    ClinicalOwnershipError,
    build_clinical_scenario_config,
    validate_lesion_length,
    validate_vessel_ownership,
)
from backend.app.services.patient_repository import PatientRepository
from backend.app.services.procedure_repository import ProcedureRepository
from backend.app.services.vessel_repository import VesselRepository
from simulation.stentguard_sim.physics.stent import DEFAULT_STENT_EFFECTIVENESS


@pytest.fixture()
def conn():
    return init_db(Path(":memory:"))


@pytest.fixture()
def patients(conn) -> PatientRepository:
    return PatientRepository(conn)


@pytest.fixture()
def procedures(conn) -> ProcedureRepository:
    return ProcedureRepository(conn)


@pytest.fixture()
def vessels(conn) -> VesselRepository:
    return VesselRepository(conn)


@pytest.fixture()
def patient_id(patients) -> str:
    return patients.create("Demo", None, None, None)["patient_id"]


@pytest.fixture()
def other_patient_id(patients) -> str:
    return patients.create("Other", None, None, None)["patient_id"]


@pytest.fixture()
def procedure_id(procedures, patient_id) -> str:
    return procedures.create(
        patient_id, "diagnostic_angiography", "2026-09-01T10:00:00Z", "LAD", "completed", None
    )["procedure_id"]


@pytest.fixture()
def vessel_id(vessels, patient_id, procedure_id) -> str:
    return vessels.create_vessel(patient_id, procedure_id, "LAD segment 1", "coronary", 2.5, 40.0)[
        "vessel_id"
    ]


# --------------------------------------------------------------------------
# 1/2. vessel radius/length mapping
# --------------------------------------------------------------------------


def test_vessel_radius_and_length_map_directly(vessels, patient_id, procedure_id, vessel_id):
    result = build_clinical_scenario_config(
        vessel_id=vessel_id, patient_id=patient_id, procedure_id=procedure_id, vessels=vessels
    )
    assert result.scenario_config.vessel.radius_mm == 2.5
    assert result.scenario_config.vessel.length_mm == 40.0


# --------------------------------------------------------------------------
# 3/4/5. latest lesion selection + severity/length mapping
# --------------------------------------------------------------------------


def test_latest_lesion_is_selected_by_created_at(vessels, patient_id, procedure_id, vessel_id):
    older = vessels.add_lesion(vessel_id, 0.3, 40.0, 5.0)
    # Force a strictly later created_at than `older`'s, deterministically,
    # rather than relying on real-clock timing between two calls.
    conn = vessels._conn
    conn.execute(
        "UPDATE lesions SET created_at = ? WHERE lesion_id = ?",
        ("2020-01-01T00:00:00+00:00", older["lesion_id"]),
    )
    newer = vessels.add_lesion(vessel_id, 0.6, 75.0, 8.0)
    conn.execute(
        "UPDATE lesions SET created_at = ? WHERE lesion_id = ?",
        ("2030-01-01T00:00:00+00:00", newer["lesion_id"]),
    )
    conn.commit()

    result = build_clinical_scenario_config(
        vessel_id=vessel_id, patient_id=patient_id, procedure_id=procedure_id, vessels=vessels
    )
    assert result.lesion_id == newer["lesion_id"]
    assert result.scenario_config.stenosis.severity_pct == 75.0
    assert result.scenario_config.stenosis.length_mm == 8.0


def test_multiple_lesions_are_not_silently_aggregated(vessels, patient_id, procedure_id, vessel_id):
    """Selection, not aggregation: the result must equal exactly one
    lesion's own values, never an average/sum/combination of both."""
    vessels.add_lesion(vessel_id, 0.3, 20.0, 4.0)
    vessels.add_lesion(vessel_id, 0.6, 60.0, 8.0)

    result = build_clinical_scenario_config(
        vessel_id=vessel_id, patient_id=patient_id, procedure_id=procedure_id, vessels=vessels
    )
    assert result.scenario_config.stenosis.severity_pct in (20.0, 60.0)
    assert result.scenario_config.stenosis.severity_pct != 40.0  # not an average of 20/60


# --------------------------------------------------------------------------
# 6. no lesion -> zero stenosis
# --------------------------------------------------------------------------


def test_no_lesion_produces_zero_severity(vessels, patient_id, procedure_id, vessel_id):
    result = build_clinical_scenario_config(
        vessel_id=vessel_id, patient_id=patient_id, procedure_id=procedure_id, vessels=vessels
    )
    assert result.lesion_id is None
    assert result.scenario_config.stenosis.severity_pct == 0.0
    assert 0.0 < result.scenario_config.stenosis.length_mm <= 40.0


def test_no_lesion_does_not_write_a_fake_lesion_row(vessels, patient_id, procedure_id, vessel_id):
    build_clinical_scenario_config(
        vessel_id=vessel_id, patient_id=patient_id, procedure_id=procedure_id, vessels=vessels
    )
    assert vessels.list_lesions(vessel_id) == []


# --------------------------------------------------------------------------
# 7/8/9/10/16. stent selection + effectiveness source
# --------------------------------------------------------------------------


def test_latest_deployed_stent_is_selected(vessels, patient_id, procedure_id, vessel_id):
    older = vessels.add_stent(vessel_id, "DeviceA", 0.5, "deployed", 0.7)
    conn = vessels._conn
    conn.execute(
        "UPDATE stents SET created_at = ? WHERE stent_id = ?",
        ("2020-01-01T00:00:00+00:00", older["stent_id"]),
    )
    newer = vessels.add_stent(vessel_id, "DeviceB", 0.5, "deployed", 0.9)
    conn.execute(
        "UPDATE stents SET created_at = ? WHERE stent_id = ?",
        ("2030-01-01T00:00:00+00:00", newer["stent_id"]),
    )
    conn.commit()

    result = build_clinical_scenario_config(
        vessel_id=vessel_id, patient_id=patient_id, procedure_id=procedure_id, vessels=vessels
    )
    assert result.stent_id == newer["stent_id"]
    assert result.scenario_config.stent.present is True
    assert result.scenario_config.stent.effectiveness == 0.9
    assert result.stent_effectiveness_source == "clinical"


def test_non_deployed_stent_is_ignored(vessels, patient_id, procedure_id, vessel_id):
    vessels.add_stent(vessel_id, "PlannedDevice", 0.5, "planned", 0.95)

    result = build_clinical_scenario_config(
        vessel_id=vessel_id, patient_id=patient_id, procedure_id=procedure_id, vessels=vessels
    )
    assert result.stent_id is None
    assert result.scenario_config.stent.present is False
    assert result.scenario_config.stent.effectiveness is None
    assert result.stent_effectiveness_source is None


def test_deployed_stent_with_null_effectiveness_uses_documented_fallback(
    vessels, patient_id, procedure_id, vessel_id
):
    stent = vessels.add_stent(vessel_id, "DeviceC", 0.5, "deployed", None)

    result = build_clinical_scenario_config(
        vessel_id=vessel_id, patient_id=patient_id, procedure_id=procedure_id, vessels=vessels
    )
    assert result.stent_id == stent["stent_id"]
    assert result.scenario_config.stent.effectiveness == DEFAULT_STENT_EFFECTIVENESS
    assert result.stent_effectiveness_source == "fallback"


def test_explicit_effectiveness_is_distinguishable_from_fallback(
    vessels, patient_id, procedure_id, vessel_id
):
    vessels.add_stent(vessel_id, "DeviceD", 0.5, "deployed", DEFAULT_STENT_EFFECTIVENESS)

    result = build_clinical_scenario_config(
        vessel_id=vessel_id, patient_id=patient_id, procedure_id=procedure_id, vessels=vessels
    )
    # Same numeric value as the fallback, but the source must still say
    # "clinical" -- this is the "possible to distinguish A from B"
    # requirement, not merely "the number happens to differ".
    assert result.scenario_config.stent.effectiveness == DEFAULT_STENT_EFFECTIVENESS
    assert result.stent_effectiveness_source == "clinical"


def test_multiple_stents_select_the_latest_deployed_one(vessels, patient_id, procedure_id, vessel_id):
    conn = vessels._conn
    retrieved = vessels.add_stent(vessel_id, "Retrieved", 0.2, "retrieved", 0.5)
    conn.execute(
        "UPDATE stents SET created_at = ? WHERE stent_id = ?",
        ("2019-01-01T00:00:00+00:00", retrieved["stent_id"]),
    )
    old_deployed = vessels.add_stent(vessel_id, "OldDeployed", 0.4, "deployed", 0.6)
    conn.execute(
        "UPDATE stents SET created_at = ? WHERE stent_id = ?",
        ("2020-01-01T00:00:00+00:00", old_deployed["stent_id"]),
    )
    new_deployed = vessels.add_stent(vessel_id, "NewDeployed", 0.5, "deployed", 0.8)
    conn.execute(
        "UPDATE stents SET created_at = ? WHERE stent_id = ?",
        ("2030-01-01T00:00:00+00:00", new_deployed["stent_id"]),
    )
    conn.commit()

    result = build_clinical_scenario_config(
        vessel_id=vessel_id, patient_id=patient_id, procedure_id=procedure_id, vessels=vessels
    )
    assert result.stent_id == new_deployed["stent_id"]
    assert result.scenario_config.stent.effectiveness == 0.8


# --------------------------------------------------------------------------
# 11/12. ownership validation
# --------------------------------------------------------------------------


def test_vessel_belonging_to_another_patient_is_rejected(
    vessels, patient_id, other_patient_id, procedure_id, vessel_id
):
    with pytest.raises(ClinicalOwnershipError):
        build_clinical_scenario_config(
            vessel_id=vessel_id, patient_id=other_patient_id, procedure_id=None, vessels=vessels
        )


def test_vessel_belonging_to_another_procedure_is_rejected(vessels, patient_id, procedure_id, vessel_id):
    with pytest.raises(ClinicalOwnershipError):
        build_clinical_scenario_config(
            vessel_id=vessel_id, patient_id=patient_id, procedure_id="some-other-procedure", vessels=vessels
        )


def test_validate_vessel_ownership_directly(vessels, patient_id, procedure_id, vessel_id):
    vessel = vessels.get_vessel(vessel_id)
    validate_vessel_ownership(vessel, patient_id=patient_id, procedure_id=procedure_id)  # no raise
    with pytest.raises(ClinicalOwnershipError):
        validate_vessel_ownership(vessel, patient_id="nobody", procedure_id=None)


def test_unknown_vessel_id_is_rejected(vessels, patient_id):
    with pytest.raises(ClinicalOwnershipError):
        build_clinical_scenario_config(
            vessel_id="does-not-exist", patient_id=patient_id, procedure_id=None, vessels=vessels
        )


# --------------------------------------------------------------------------
# 13. lesion length > vessel length
# --------------------------------------------------------------------------


def test_lesion_length_exceeding_vessel_length_is_rejected(vessels, patient_id, procedure_id, vessel_id):
    vessels.add_lesion(vessel_id, 0.5, 50.0, 999.0)  # vessel is 40.0mm
    with pytest.raises(ClinicalConfigurationError):
        build_clinical_scenario_config(
            vessel_id=vessel_id, patient_id=patient_id, procedure_id=procedure_id, vessels=vessels
        )


def test_validate_lesion_length_helper_directly():
    validate_lesion_length(10.0, 40.0)  # no raise
    with pytest.raises(ClinicalConfigurationError):
        validate_lesion_length(41.0, 40.0)


# --------------------------------------------------------------------------
# 14. location_frac is NOT mapped into the 0D physics config
# --------------------------------------------------------------------------


def test_location_frac_is_not_mapped_into_scenario_config(vessels, patient_id, procedure_id, vessel_id):
    vessels.add_lesion(vessel_id, 0.42, 55.0, 6.0)
    vessels.add_stent(vessel_id, "Device", 0.73, "deployed", 0.8)

    result = build_clinical_scenario_config(
        vessel_id=vessel_id, patient_id=patient_id, procedure_id=procedure_id, vessels=vessels
    )
    # ScenarioConfig's stenosis/stent sub-models have no location field
    # at all (extra="forbid") -- this asserts the actual schema shape,
    # not just that this builder happens not to set one.
    assert not hasattr(result.scenario_config.stenosis, "location_frac")
    assert not hasattr(result.scenario_config.stent, "location_frac")
    assert "location_frac" not in type(result.scenario_config.stenosis).model_fields
    assert "location_frac" not in type(result.scenario_config.stent).model_fields
