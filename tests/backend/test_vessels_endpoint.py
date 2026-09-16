"""Tests for the vessel router: GET /vessels/{id}, GET /vessels/{id}/state,
POST /vessels, POST /vessels/{id}/lesions, POST /vessels/{id}/stents
(Core Phase 1 + sprint create-endpoint additions), and
GET /procedures/{id}/vessels (Core Phase 2H, Requirement 2).

The GET tests below seed a vessel/lesion/stent directly through
`backend.app.services.vessel_repository.VesselRepository` (still valid
-- it's the same repository the new POST routes call); the POST tests
exercise the routes themselves.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.app.core.db as db_module
from backend.app.core.db import get_connection, reset_connection
from backend.app.main import app
from backend.app.services.patient_repository import PatientRepository, reset_patient_repository
from backend.app.services.procedure_repository import reset_procedure_repository
from backend.app.services.scenario_registry import reset_scenario_registry_cache
from backend.app.services.vessel_repository import VesselRepository, reset_vessel_repository


@pytest.fixture(autouse=True)
def _clear_caches(monkeypatch):
    monkeypatch.setattr(db_module, "DB_PATH", Path(":memory:"))
    reset_scenario_registry_cache()
    reset_connection()
    reset_patient_repository()
    reset_procedure_repository()
    reset_vessel_repository()
    yield
    reset_scenario_registry_cache()
    reset_connection()
    reset_patient_repository()
    reset_procedure_repository()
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


# --------------------------------------------------------------------------
# POST /vessels
# --------------------------------------------------------------------------


@pytest.fixture()
def patient_id(client) -> str:
    return PatientRepository(get_connection()).create("Demo", None, None, None)["patient_id"]


def test_create_vessel_returns_200(client, patient_id):
    response = client.post(
        "/vessels",
        json={"patient_id": patient_id, "name": "LAD segment 1", "baseline_radius_mm": 2.0, "baseline_length_mm": 40.0},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["patient_id"] == patient_id
    assert body["procedure_id"] is None
    assert body["baseline_radius_mm"] == 2.0


def test_create_vessel_rejects_unknown_patient(client):
    response = client.post(
        "/vessels",
        json={"patient_id": "does-not-exist", "name": "LAD", "baseline_radius_mm": 2.0, "baseline_length_mm": 40.0},
    )
    assert response.status_code == 404


def test_create_vessel_with_procedure_belonging_to_a_different_patient_returns_404(client, patient_id):
    other_patient_id = PatientRepository(get_connection()).create("Other", None, None, None)["patient_id"]
    procedure = client.post(
        "/procedures",
        json={
            "patient_id": other_patient_id,
            "procedure_type": "diagnostic_angiography",
            "performed_at": "2026-09-01T10:00:00Z",
            "target_vessel": "LAD",
        },
    ).json()
    response = client.post(
        "/vessels",
        json={
            "patient_id": patient_id,
            "procedure_id": procedure["procedure_id"],
            "name": "LAD",
            "baseline_radius_mm": 2.0,
            "baseline_length_mm": 40.0,
        },
    )
    assert response.status_code == 404


def test_create_vessel_rejects_unknown_fields(client, patient_id):
    response = client.post(
        "/vessels",
        json={
            "patient_id": patient_id,
            "name": "LAD",
            "baseline_radius_mm": 2.0,
            "baseline_length_mm": 40.0,
            "unexpected": 1,
        },
    )
    assert response.status_code == 422


# --------------------------------------------------------------------------
# POST /vessels/{id}/lesions and /stents
# --------------------------------------------------------------------------


def test_create_lesion_returns_200(client, vessel_id):
    response = client.post(
        f"/vessels/{vessel_id}/lesions",
        json={"location_frac": 0.5, "severity_pct": 80.0, "length_mm": 6.0},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["vessel_id"] == vessel_id
    assert body["severity_pct"] == 80.0

    state = client.get(f"/vessels/{vessel_id}/state").json()
    assert len(state["lesions"]) == 1


def test_create_lesion_unknown_vessel_returns_404(client):
    response = client.post(
        "/vessels/does-not-exist/lesions", json={"location_frac": 0.5, "severity_pct": 80.0, "length_mm": 6.0}
    )
    assert response.status_code == 404


def test_create_lesion_rejects_severity_at_100_pct(client, vessel_id):
    response = client.post(
        f"/vessels/{vessel_id}/lesions", json={"location_frac": 0.5, "severity_pct": 100.0, "length_mm": 6.0}
    )
    assert response.status_code == 422


def test_create_lesion_rejects_length_exceeding_vessel_length(client, vessel_id):
    """Core Phase 2I, decision 5: rejected at record-creation time (the
    vessel's own baseline_length_mm, 40.0, is already known here), not
    deferred to a later, harder-to-diagnose simulation-start failure."""
    response = client.post(
        f"/vessels/{vessel_id}/lesions", json={"severity_pct": 50.0, "length_mm": 41.0}
    )
    assert response.status_code == 422


def test_create_lesion_accepts_length_equal_to_vessel_length(client, vessel_id):
    response = client.post(
        f"/vessels/{vessel_id}/lesions", json={"severity_pct": 50.0, "length_mm": 40.0}
    )
    assert response.status_code == 200


def test_create_stent_returns_200(client, vessel_id):
    response = client.post(
        f"/vessels/{vessel_id}/stents",
        json={"model_name": "Generic DES 3.0x18mm", "location_frac": 0.5, "effectiveness": 0.85},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["vessel_id"] == vessel_id
    assert body["deployment_state"] == "deployed"
    assert body["effectiveness"] == 0.85

    state = client.get(f"/vessels/{vessel_id}/state").json()
    assert len(state["stents"]) == 1


def test_create_stent_unknown_vessel_returns_404(client):
    response = client.post("/vessels/does-not-exist/stents", json={})
    assert response.status_code == 404


# --------------------------------------------------------------------------
# GET /procedures/{id}/vessels (Core Phase 2H, Requirement 2: "a Procedure
# must identify its Vessel").
# --------------------------------------------------------------------------


@pytest.fixture()
def procedure_id(client, patient_id) -> str:
    response = client.post(
        "/procedures",
        json={
            "patient_id": patient_id,
            "procedure_type": "diagnostic_angiography",
            "performed_at": "2026-09-01T10:00:00Z",
            "target_vessel": "LAD",
        },
    )
    return response.json()["procedure_id"]


def test_list_vessels_for_procedure_returns_empty_before_any_vessel_exists(client, patient_id, procedure_id):
    response = client.get(f"/procedures/{procedure_id}/vessels")
    assert response.status_code == 200
    assert response.json() == {"vessels": []}


def test_list_vessels_for_procedure_returns_the_real_recorded_vessel(client, patient_id, procedure_id):
    created = client.post(
        "/vessels",
        json={
            "patient_id": patient_id,
            "procedure_id": procedure_id,
            "name": "LAD segment 1",
            "baseline_radius_mm": 2.0,
            "baseline_length_mm": 40.0,
        },
    ).json()

    response = client.get(f"/procedures/{procedure_id}/vessels")
    assert response.status_code == 200
    vessels = response.json()["vessels"]
    assert len(vessels) == 1
    assert vessels[0]["vessel_id"] == created["vessel_id"]
    assert vessels[0]["procedure_id"] == procedure_id


def test_list_vessels_for_procedure_excludes_vessels_from_other_procedures(client, patient_id, procedure_id):
    other_procedure_id = client.post(
        "/procedures",
        json={
            "patient_id": patient_id,
            "procedure_type": "pci",
            "performed_at": "2026-09-02T10:00:00Z",
            "target_vessel": "RCA",
        },
    ).json()["procedure_id"]
    client.post(
        "/vessels",
        json={
            "patient_id": patient_id,
            "procedure_id": other_procedure_id,
            "name": "RCA",
            "baseline_radius_mm": 2.2,
            "baseline_length_mm": 35.0,
        },
    )

    response = client.get(f"/procedures/{procedure_id}/vessels")
    assert response.status_code == 200
    assert response.json() == {"vessels": []}


def test_list_vessels_for_procedure_unknown_procedure_returns_404(client):
    response = client.get("/procedures/does-not-exist/vessels")
    assert response.status_code == 404
