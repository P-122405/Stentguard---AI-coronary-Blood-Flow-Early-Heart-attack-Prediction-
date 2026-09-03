"""Tests for backend/app/services/patient_repository.py (Core Phase 1)."""
from __future__ import annotations

from pathlib import Path

import pytest

from backend.app.core.db import init_db
from backend.app.services.patient_repository import PatientNotFoundError, PatientRepository


@pytest.fixture()
def repo() -> PatientRepository:
    return PatientRepository(init_db(Path(":memory:")))


def test_create_returns_a_full_patient_row(repo):
    row = repo.create("Demo Patient A", 58, "female", "note")
    assert row["label"] == "Demo Patient A"
    assert row["age_years"] == 58
    assert row["sex"] == "female"
    assert row["notes"] == "note"
    assert row["patient_id"]
    assert row["created_at"] == row["updated_at"]


def test_create_generates_a_unique_id_each_time(repo):
    a = repo.create("A", None, None, None)
    b = repo.create("B", None, None, None)
    assert a["patient_id"] != b["patient_id"]


def test_get_returns_the_created_patient(repo):
    created = repo.create("Demo", None, None, None)
    fetched = repo.get(created["patient_id"])
    assert fetched["patient_id"] == created["patient_id"]


def test_get_raises_for_unknown_id(repo):
    with pytest.raises(PatientNotFoundError):
        repo.get("does-not-exist")


def test_exists_true_for_created_patient(repo):
    created = repo.create("Demo", None, None, None)
    assert repo.exists(created["patient_id"]) is True


def test_exists_false_for_unknown_id(repo):
    assert repo.exists("does-not-exist") is False


def test_list_all_returns_every_created_patient_in_creation_order(repo):
    a = repo.create("A", None, None, None)
    b = repo.create("B", None, None, None)
    rows = repo.list_all()
    assert [row["patient_id"] for row in rows] == [a["patient_id"], b["patient_id"]]


def test_list_all_empty_when_no_patients(repo):
    assert repo.list_all() == []
