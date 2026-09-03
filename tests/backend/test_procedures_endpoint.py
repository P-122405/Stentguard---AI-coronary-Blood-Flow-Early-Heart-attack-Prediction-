"""Tests for POST /procedures, GET /procedures/{id}, and
GET /patients/{id}/procedures (Core Phase 1). Same TestClient/in-memory
DB convention as test_patients_endpoint.py.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.app.core.db as db_module
from backend.app.core.db import reset_connection
from backend.app.main import app
from backend.app.services.patient_repository import reset_patient_repository
from backend.app.services.procedure_repository import reset_procedure_repository
from backend.app.services.scenario_registry import reset_scenario_registry_cache


@pytest.fixture(autouse=True)
def _clear_caches(monkeypatch):
    monkeypatch.setattr(db_module, "DB_PATH", Path(":memory:"))
    reset_scenario_registry_cache()
    reset_connection()
    reset_patient_repository()
    reset_procedure_repository()
    yield
    reset_scenario_registry_cache()
    reset_connection()
    reset_patient_repository()
    reset_procedure_repository()


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def patient_id(client) -> str:
    return client.post("/patients", json={"label": "Demo"}).json()["patient_id"]


def _create_procedure(client, patient_id, **overrides):
    payload = {
        "patient_id": patient_id,
        "procedure_type": "diagnostic_angiography",
        "performed_at": "2026-09-01T10:00:00Z",
        "target_vessel": "LAD",
        **overrides,
    }
    return client.post("/procedures", json=payload)


def test_create_returns_200(client, patient_id):
    response = _create_procedure(client, patient_id)
    assert response.status_code == 200
    body = response.json()
    assert body["patient_id"] == patient_id
    assert body["status"] == "planned"


def test_create_defaults_status_to_planned_when_omitted(client, patient_id):
    body = _create_procedure(client, patient_id).json()
    assert body["status"] == "planned"


def test_create_accepts_an_explicit_status(client, patient_id):
    body = _create_procedure(client, patient_id, status="completed").json()
    assert body["status"] == "completed"


def test_create_rejects_unknown_patient_id(client):
    response = _create_procedure(client, "does-not-exist")
    assert response.status_code == 404


def test_create_rejects_unknown_fields(client, patient_id):
    response = client.post(
        "/procedures",
        json={
            "patient_id": patient_id,
            "procedure_type": "t",
            "performed_at": "2026-01-01",
            "target_vessel": "LAD",
            "unexpected": 1,
        },
    )
    assert response.status_code == 422


def test_get_returns_the_created_procedure(client, patient_id):
    created = _create_procedure(client, patient_id).json()
    response = client.get(f"/procedures/{created['procedure_id']}")
    assert response.status_code == 200
    assert response.json() == created


def test_get_unknown_id_returns_404(client):
    assert client.get("/procedures/does-not-exist").status_code == 404


def test_list_for_patient_returns_only_that_patients_procedures(client, patient_id):
    other_patient_id = client.post("/patients", json={"label": "Other"}).json()["patient_id"]
    mine = _create_procedure(client, patient_id).json()
    _create_procedure(client, other_patient_id)

    response = client.get(f"/patients/{patient_id}/procedures")
    assert response.status_code == 200
    ids = [p["procedure_id"] for p in response.json()["procedures"]]
    assert ids == [mine["procedure_id"]]


def test_list_for_unknown_patient_returns_404(client):
    assert client.get("/patients/does-not-exist/procedures").status_code == 404
