"""Tests for backend/app/services/procedure_repository.py (Core Phase 1)."""
from __future__ import annotations

from pathlib import Path

import pytest

from backend.app.core.db import init_db
from backend.app.services.patient_repository import PatientRepository
from backend.app.services.procedure_repository import ProcedureNotFoundError, ProcedureRepository


@pytest.fixture()
def conn():
    return init_db(Path(":memory:"))


@pytest.fixture()
def patient_id(conn) -> str:
    return PatientRepository(conn).create("Demo", None, None, None)["patient_id"]


@pytest.fixture()
def repo(conn) -> ProcedureRepository:
    return ProcedureRepository(conn)


def test_create_returns_a_full_procedure_row(repo, patient_id):
    row = repo.create(patient_id, "diagnostic_angiography", "2026-09-01T10:00:00Z", "LAD", "planned", "note")
    assert row["patient_id"] == patient_id
    assert row["procedure_type"] == "diagnostic_angiography"
    assert row["target_vessel"] == "LAD"
    assert row["status"] == "planned"
    assert row["notes"] == "note"


def test_get_returns_the_created_procedure(repo, patient_id):
    created = repo.create(patient_id, "t", "2026-01-01", "LAD", "planned", None)
    fetched = repo.get(created["procedure_id"])
    assert fetched["procedure_id"] == created["procedure_id"]


def test_get_raises_for_unknown_id(repo):
    with pytest.raises(ProcedureNotFoundError):
        repo.get("does-not-exist")


def test_list_for_patient_returns_only_that_patients_procedures(conn, repo, patient_id):
    other_patient_id = PatientRepository(conn).create("Other", None, None, None)["patient_id"]
    mine = repo.create(patient_id, "t", "2026-01-01", "LAD", "planned", None)
    repo.create(other_patient_id, "t", "2026-01-01", "RCA", "planned", None)

    rows = repo.list_for_patient(patient_id)
    assert [row["procedure_id"] for row in rows] == [mine["procedure_id"]]


def test_list_for_patient_empty_when_none_exist(repo, patient_id):
    assert repo.list_for_patient(patient_id) == []
