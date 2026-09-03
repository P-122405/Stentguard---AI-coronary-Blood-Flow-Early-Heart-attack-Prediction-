"""Tests for GET /vessels/{id} and GET /vessels/{id}/state (Core Phase 1).

No POST /vessels endpoint exists in Phase 1 (see
`backend.app.schemas.vessel`'s module docstring), so these tests seed
a vessel/lesion/stent directly through
`backend.app.services.vessel_repository.VesselRepository` -- the same
sanctioned pattern
`tests/backend/test_simulation_endpoint.py` uses for its own
service-layer setup, applied here because the router genuinely has no
write path yet.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.app.core.db as db_module
from backend.app.core.db import get_connection, reset_connection
from backend.app.main import app
from backend.app.services.patient_repository import PatientRepository, reset_patient_repository
from backend.app.services.scenario_registry import reset_scenario_registry_cache
from backend.app.services.vessel_repository import VesselRepository, reset_vessel_repository


@pytest.fixture(autouse=True)
def _clear_caches(monkeypatch):
    monkeypatch.setattr(db_module, "DB_PATH", Path(":memory:"))
    reset_scenario_registry_cache()
    reset_connection()
    reset_patient_repository()
    reset_vessel_repository()
    yield
    reset_scenario_registry_cache()
    reset_connection()
    reset_patient_repository()
    reset_vessel_repository()


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def vessel_id(client) -> str:
    conn = get_connection()
    patient_id = PatientRepository(conn).create("Demo", None, None, None)["patient_id"]
    vessel = VesselRepository(conn).create_vessel(patient_id, None, "LAD segment 1", "coronary", 2.0, 40.0)
    return vessel["vessel_id"]


def test_get_vessel_returns_200(client, vessel_id):
    response = client.get(f"/vessels/{vessel_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["vessel_id"] == vessel_id
    assert body["baseline_radius_mm"] == 2.0


def test_get_vessel_unknown_id_returns_404(client):
    assert client.get("/vessels/does-not-exist").status_code == 404


def test_get_vessel_state_includes_lesions_and_stents(client, vessel_id):
    conn = get_connection()
    repo = VesselRepository(conn)
    repo.add_lesion(vessel_id, 0.5, 80.0, 6.0)
    repo.add_stent(vessel_id, "Generic DES 3.0x18mm", 0.5, "deployed", 0.6)

    response = client.get(f"/vessels/{vessel_id}/state")
    assert response.status_code == 200
    body = response.json()
    assert body["vessel"]["vessel_id"] == vessel_id
    assert len(body["lesions"]) == 1
    assert body["lesions"][0]["severity_pct"] == 80.0
    assert len(body["stents"]) == 1
    assert body["stents"][0]["deployment_state"] == "deployed"


def test_get_vessel_state_empty_lesions_and_stents_when_none_recorded(client, vessel_id):
    response = client.get(f"/vessels/{vessel_id}/state")
    body = response.json()
    assert body["lesions"] == []
    assert body["stents"] == []


def test_get_vessel_state_unknown_id_returns_404(client):
    assert client.get("/vessels/does-not-exist/state").status_code == 404
