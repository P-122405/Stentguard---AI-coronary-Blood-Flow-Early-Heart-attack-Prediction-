"""Tests for POST/GET /patients, GET /patients/{id} (Core Phase 1).

Uses FastAPI's TestClient against the real `backend.app.main.app`,
including its `lifespan` context -- same convention
`tests/backend/test_simulation_endpoint.py` already establishes.
`backend.app.core.db.DB_PATH` is monkeypatched to an in-memory
database before the app starts, so no test ever touches the real
`data/core/stentguard_core.sqlite3` file.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.app.core.db as db_module
from backend.app.core.db import reset_connection
from backend.app.main import app
from backend.app.services.patient_repository import reset_patient_repository
from backend.app.services.scenario_registry import reset_scenario_registry_cache


@pytest.fixture(autouse=True)
def _clear_caches(monkeypatch):
    monkeypatch.setattr(db_module, "DB_PATH", Path(":memory:"))
    reset_scenario_registry_cache()
    reset_connection()
    reset_patient_repository()
    yield
    reset_scenario_registry_cache()
    reset_connection()
    reset_patient_repository()


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def _create(client, label="Demo Patient A", **extra):
    return client.post("/patients", json={"label": label, **extra})


def test_create_returns_200_with_generated_id(client):
    response = _create(client)
    assert response.status_code == 200
    body = response.json()
    assert body["patient_id"]
    assert body["label"] == "Demo Patient A"
    assert body["created_at"] == body["updated_at"]


def test_create_rejects_unknown_fields(client):
    response = client.post("/patients", json={"label": "A", "unexpected": 1})
    assert response.status_code == 422


def test_create_rejects_empty_label(client):
    response = client.post("/patients", json={"label": ""})
    assert response.status_code == 422


def test_create_accepts_optional_demographic_fields(client):
    response = _create(client, age_years=58, sex="female", notes="note")
    body = response.json()
    assert body["age_years"] == 58
    assert body["sex"] == "female"
    assert body["notes"] == "note"


def test_list_returns_every_created_patient(client):
    _create(client, label="A")
    _create(client, label="B")
    response = client.get("/patients")
    assert response.status_code == 200
    labels = {p["label"] for p in response.json()["patients"]}
    assert labels == {"A", "B"}


def test_list_empty_when_none_created(client):
    response = client.get("/patients")
    assert response.status_code == 200
    assert response.json() == {"patients": []}


def test_get_returns_the_created_patient(client):
    created = _create(client).json()
    response = client.get(f"/patients/{created['patient_id']}")
    assert response.status_code == 200
    assert response.json() == created


def test_get_unknown_id_returns_404(client):
    response = client.get("/patients/does-not-exist")
    assert response.status_code == 404
