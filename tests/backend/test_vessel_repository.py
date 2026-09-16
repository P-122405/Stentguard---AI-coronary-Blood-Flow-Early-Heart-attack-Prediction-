"""Tests for backend/app/services/vessel_repository.py (Core Phase 1)."""
from __future__ import annotations

from pathlib import Path

import pytest

from backend.app.core.db import init_db
from backend.app.services.patient_repository import PatientRepository
from backend.app.services.procedure_repository import ProcedureRepository
from backend.app.services.vessel_repository import VesselNotFoundError, VesselRepository


@pytest.fixture()
def conn():
    return init_db(Path(":memory:"))


@pytest.fixture()
def patient_id(conn) -> str:
    return PatientRepository(conn).create("Demo", None, None, None)["patient_id"]


@pytest.fixture()
def repo(conn) -> VesselRepository:
    return VesselRepository(conn)


def test_create_vessel_returns_a_full_row(repo, patient_id):
    row = repo.create_vessel(patient_id, None, "LAD segment 1", "coronary", 2.0, 40.0)
    assert row["patient_id"] == patient_id
    assert row["name"] == "LAD segment 1"
    assert row["baseline_radius_mm"] == 2.0
    assert row["baseline_length_mm"] == 40.0


def test_get_vessel_raises_for_unknown_id(repo):
    with pytest.raises(VesselNotFoundError):
        repo.get_vessel("does-not-exist")


def test_add_lesion_and_list_lesions(repo, patient_id):
    vessel = repo.create_vessel(patient_id, None, "LAD", None, 2.0, 40.0)
    repo.add_lesion(vessel["vessel_id"], 0.5, 80.0, 6.0)

    lesions = repo.list_lesions(vessel["vessel_id"])
    assert len(lesions) == 1
    assert lesions[0]["severity_pct"] == 80.0
    assert lesions[0]["length_mm"] == 6.0


def test_list_lesions_empty_when_none_added(repo, patient_id):
    vessel = repo.create_vessel(patient_id, None, "LAD", None, 2.0, 40.0)
    assert repo.list_lesions(vessel["vessel_id"]) == []


def test_add_stent_and_list_stents(repo, patient_id):
    vessel = repo.create_vessel(patient_id, None, "LAD", None, 2.0, 40.0)
    repo.add_stent(vessel["vessel_id"], "Generic DES 3.0x18mm", 0.5, "deployed", 0.6)

    stents = repo.list_stents(vessel["vessel_id"])
    assert len(stents) == 1
    assert stents[0]["model_name"] == "Generic DES 3.0x18mm"
    assert stents[0]["deployment_state"] == "deployed"
    assert stents[0]["effectiveness"] == 0.6


def test_list_stents_empty_when_none_added(repo, patient_id):
    vessel = repo.create_vessel(patient_id, None, "LAD", None, 2.0, 40.0)
    assert repo.list_stents(vessel["vessel_id"]) == []


def test_list_lesions_breaks_created_at_ties_by_insertion_order(repo, conn, patient_id):
    """Core Phase 2I: `backend.app.services.clinical_scenario`'s "select
    the latest lesion" depends on `list_lesions` never leaving a
    `created_at` tie ambiguous -- same fix, same reason, as
    `MonitoringRepository.list_measurements` (commit 389ad56)."""
    vessel = repo.create_vessel(patient_id, None, "LAD", None, 2.0, 40.0)
    first = repo.add_lesion(vessel["vessel_id"], 0.3, 20.0, 4.0)
    second = repo.add_lesion(vessel["vessel_id"], 0.6, 60.0, 8.0)
    # Force an identical created_at on both rows -- the exact scenario
    # a coarse-resolution clock or a tight insert loop can produce.
    conn.execute(
        "UPDATE lesions SET created_at = '2026-01-01T00:00:00+00:00' WHERE lesion_id IN (?, ?)",
        (first["lesion_id"], second["lesion_id"]),
    )
    conn.commit()

    lesions = repo.list_lesions(vessel["vessel_id"])
    assert [row["lesion_id"] for row in lesions] == [first["lesion_id"], second["lesion_id"]]


def test_list_stents_breaks_created_at_ties_by_insertion_order(repo, conn, patient_id):
    vessel = repo.create_vessel(patient_id, None, "LAD", None, 2.0, 40.0)
    first = repo.add_stent(vessel["vessel_id"], "A", 0.3, "deployed", 0.5)
    second = repo.add_stent(vessel["vessel_id"], "B", 0.6, "deployed", 0.7)
    conn.execute(
        "UPDATE stents SET created_at = '2026-01-01T00:00:00+00:00' WHERE stent_id IN (?, ?)",
        (first["stent_id"], second["stent_id"]),
    )
    conn.commit()

    stents = repo.list_stents(vessel["vessel_id"])
    assert [row["stent_id"] for row in stents] == [first["stent_id"], second["stent_id"]]


def test_list_for_procedure_returns_only_that_procedures_vessel(repo, conn, patient_id):
    procedures = ProcedureRepository(conn)
    proc_1 = procedures.create(patient_id, "diagnostic_angiography", "2026-09-01T10:00:00Z", "LAD", "planned", None)
    proc_2 = procedures.create(patient_id, "pci", "2026-09-02T10:00:00Z", "RCA", "planned", None)

    vessel = repo.create_vessel(patient_id, proc_1["procedure_id"], "LAD", None, 2.0, 40.0)
    repo.create_vessel(patient_id, proc_2["procedure_id"], "RCA", None, 2.2, 35.0)

    rows = repo.list_for_procedure(proc_1["procedure_id"])
    assert [row["vessel_id"] for row in rows] == [vessel["vessel_id"]]


def test_list_for_procedure_empty_when_none_recorded(repo):
    assert repo.list_for_procedure("does-not-exist") == []
