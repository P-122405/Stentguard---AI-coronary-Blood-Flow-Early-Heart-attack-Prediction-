"""Simulated progression (time-compressed, synthetic): the optional
per-stent progression fields -- migration onto an existing database,
request validation, the API round trip, and the patient overview."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.app.core.db as db_module
from backend.app.core.db import get_connection, init_db, reset_connection
from backend.app.main import app
from backend.app.services.patient_overview import build_patient_overview
from backend.app.services.patient_repository import PatientRepository, reset_patient_repository
from backend.app.services.procedure_repository import reset_procedure_repository
from backend.app.services.scenario_registry import reset_scenario_registry_cache
from backend.app.services.vessel_repository import VesselRepository, reset_vessel_repository

PROGRESSION_COLUMNS = {"progression_final_effectiveness", "progression_duration_s", "progression_shape"}

# The stents table exactly as it was created before this change.
_OLD_SCHEMA = """
CREATE TABLE patients (patient_id TEXT PRIMARY KEY, label TEXT NOT NULL, age_years INTEGER, sex TEXT,
    notes TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE vessels (vessel_id TEXT PRIMARY KEY, patient_id TEXT NOT NULL, procedure_id TEXT, name TEXT,
    vessel_type TEXT, baseline_radius_mm REAL, baseline_length_mm REAL, created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL);
CREATE TABLE stents (
    stent_id          TEXT PRIMARY KEY,
    vessel_id         TEXT NOT NULL REFERENCES vessels(vessel_id),
    model_name        TEXT,
    location_frac     REAL,
    deployment_state  TEXT NOT NULL,
    effectiveness     REAL,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL
);
"""


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


# --------------------------------------------------------------------------
# Migration
# --------------------------------------------------------------------------


def test_migration_adds_the_progression_columns_to_an_existing_database(tmp_path):
    path = tmp_path / "old.sqlite3"
    old = sqlite3.connect(path)
    old.executescript(_OLD_SCHEMA)
    old.execute("INSERT INTO patients VALUES ('p1', 'Old patient', NULL, NULL, NULL, 't', 't')")
    old.execute("INSERT INTO vessels VALUES ('v1', 'p1', NULL, 'LAD', NULL, 2.0, 40.0, 't', 't')")
    old.execute("INSERT INTO stents VALUES ('s1', 'v1', 'DES', NULL, 'deployed', 0.85, 't', 't')")
    old.commit()
    old.close()
    assert not PROGRESSION_COLUMNS & _columns(sqlite3.connect(path), "stents")

    conn = init_db(path)
    assert PROGRESSION_COLUMNS <= _columns(conn, "stents")
    row = conn.execute("SELECT * FROM stents WHERE stent_id = 's1'").fetchone()
    assert row["effectiveness"] == 0.85
    assert row["progression_final_effectiveness"] is None
    assert row["progression_duration_s"] is None
    assert row["progression_shape"] is None
    conn.close()

    # Safe to run again on the already-migrated file.
    again = init_db(path)
    assert PROGRESSION_COLUMNS <= _columns(again, "stents")
    again.close()


def test_a_fresh_database_has_the_progression_columns():
    conn = init_db(Path(":memory:"))
    assert PROGRESSION_COLUMNS <= _columns(conn, "stents")


def test_repository_defaults_to_no_progression_and_stores_one_when_given():
    conn = init_db(Path(":memory:"))
    patient = PatientRepository(conn).create("P", None, None, None)
    vessels = VesselRepository(conn)
    vessel = vessels.create_vessel(patient["patient_id"], None, "LAD", None, 2.0, 40.0)
    plain = vessels.add_stent(vessel["vessel_id"], "DES", None, "deployed", 0.85)
    assert (plain["progression_final_effectiveness"], plain["progression_duration_s"], plain["progression_shape"]) == (
        None,
        None,
        None,
    )
    progressive = vessels.add_stent(
        vessel["vessel_id"],
        "DES",
        None,
        "deployed",
        0.85,
        progression_final_effectiveness=0.25,
        progression_duration_s=180.0,
        progression_shape="sigmoid",
    )
    assert (
        progressive["progression_final_effectiveness"],
        progressive["progression_duration_s"],
        progressive["progression_shape"],
    ) == (0.25, 180.0, "sigmoid")


# --------------------------------------------------------------------------
# API: validation and round trip
# --------------------------------------------------------------------------


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(db_module, "DB_PATH", Path(":memory:"))
    for reset in (reset_scenario_registry_cache, reset_connection, reset_patient_repository,
                  reset_procedure_repository, reset_vessel_repository):
        reset()
    with TestClient(app) as c:
        yield c
    for reset in (reset_scenario_registry_cache, reset_connection, reset_patient_repository,
                  reset_procedure_repository, reset_vessel_repository):
        reset()


@pytest.fixture()
def vessel_id(client) -> str:
    conn = get_connection()
    patient_id = PatientRepository(conn).create("Progressive", None, None, None)["patient_id"]
    return VesselRepository(conn).create_vessel(patient_id, None, "LAD segment 1", None, 2.0, 40.0)["vessel_id"]


def _post(client, vessel_id, **fields):
    return client.post(f"/vessels/{vessel_id}/stents", json={"effectiveness": 0.85, **fields})


def test_a_stent_with_a_progression_round_trips(client, vessel_id):
    response = _post(
        client,
        vessel_id,
        progression_final_effectiveness=0.25,
        progression_duration_s=180,
        progression_shape="sigmoid",
    )
    assert response.status_code == 200
    body = response.json()
    assert body["progression_final_effectiveness"] == 0.25
    assert body["progression_duration_s"] == 180
    assert body["progression_shape"] == "sigmoid"
    stent = client.get(f"/vessels/{vessel_id}/state").json()["stents"][0]
    assert stent["progression_shape"] == "sigmoid"


def test_a_stent_without_progression_reports_nulls(client, vessel_id):
    body = _post(client, vessel_id).json()
    assert body["progression_final_effectiveness"] is None
    assert body["progression_duration_s"] is None
    assert body["progression_shape"] is None


def test_shape_defaults_to_linear(client, vessel_id):
    body = _post(client, vessel_id, progression_final_effectiveness=0.5, progression_duration_s=60).json()
    assert body["progression_shape"] == "linear"


@pytest.mark.parametrize(
    "fields",
    [
        {"progression_final_effectiveness": -0.1, "progression_duration_s": 60},  # below 0
        {"progression_final_effectiveness": 1.1, "progression_duration_s": 60},  # above 1
        {"progression_final_effectiveness": 0.85, "progression_duration_s": 60},  # not lower than start
        {"progression_final_effectiveness": 0.9, "progression_duration_s": 60},  # higher than start
        {"progression_final_effectiveness": 0.25, "progression_duration_s": 29.9},  # too short
        {"progression_final_effectiveness": 0.25, "progression_duration_s": 3600.1},  # too long
        {"progression_final_effectiveness": 0.25},  # duration missing
        {"progression_duration_s": 60},  # final missing
        {"progression_shape": "sigmoid"},  # shape alone
        {"progression_final_effectiveness": 0.25, "progression_duration_s": 60, "progression_shape": "cubic"},
    ],
)
def test_invalid_progressions_are_rejected(client, vessel_id, fields):
    assert _post(client, vessel_id, **fields).status_code == 422


def test_a_progression_needs_a_starting_effectiveness(client, vessel_id):
    response = client.post(
        f"/vessels/{vessel_id}/stents",
        json={"progression_final_effectiveness": 0.25, "progression_duration_s": 60},
    )
    assert response.status_code == 422


@pytest.mark.parametrize("duration", [30, 3600])
def test_duration_bounds_are_inclusive(client, vessel_id, duration):
    assert _post(client, vessel_id, progression_final_effectiveness=0.25, progression_duration_s=duration).status_code == 200


def test_overview_reports_the_shown_stents_progression(client, vessel_id):
    _post(client, vessel_id, progression_final_effectiveness=0.25, progression_duration_s=180, progression_shape="sigmoid")
    conn = get_connection()
    entry = build_patient_overview(PatientRepository(conn), VesselRepository(conn))[0]
    assert (entry.progression_final_effectiveness, entry.progression_duration_s, entry.progression_shape) == (
        0.25,
        180.0,
        "sigmoid",
    )
