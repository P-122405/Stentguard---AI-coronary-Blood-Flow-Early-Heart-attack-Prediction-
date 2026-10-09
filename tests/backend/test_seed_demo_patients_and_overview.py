"""Monitoring redesign: scripts/seed_demo_patients.py (idempotent seed,
--reset removes only demo patients) and GET /monitoring/patient-overview."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.app.core.db as db_module
from backend.app.core.db import init_db
from backend.app.main import app
from backend.app.services.monitoring_repository import MonitoringRepository, reset_monitoring_repository
from backend.app.services.patient_overview import NO_DEPLOYED_STENT_REASON, NO_VESSEL_REASON, build_patient_overview
from backend.app.services.patient_repository import PatientRepository, reset_patient_repository
from backend.app.services.procedure_repository import reset_procedure_repository
from backend.app.services.vessel_repository import VesselRepository, reset_vessel_repository

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "seed_demo_patients.py"
_spec = importlib.util.spec_from_file_location("seed_demo_patients", _SCRIPT)
seed = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = seed  # dataclasses resolve their module through sys.modules
_spec.loader.exec_module(seed)


@pytest.fixture()
def connection():
    conn = init_db(Path(":memory:"))
    yield conn
    conn.close()


def _counts(conn) -> dict[str, int]:
    return {
        table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in ("patients", "procedures", "vessels", "lesions", "stents", "monitoring_sessions", "events")
    }


def test_seed_creates_four_stented_patients_with_the_documented_effectiveness(connection):
    created = seed.seed_demo_patients(connection)
    assert len(created) == 4
    overview = build_patient_overview(PatientRepository(connection), VesselRepository(connection))
    by_label = {entry.label: entry for entry in overview}
    assert sorted(e.stent_effectiveness for e in overview) == [0.30, 0.60, 0.85, 0.95]
    for entry in by_label.values():
        assert entry.lesion_severity_pct == 80.0
        assert entry.stent_deployment_state == "deployed"
        assert entry.vessel_name == "LAD segment 1"
        assert entry.monitorable is True


def test_seed_is_idempotent(connection):
    seed.seed_demo_patients(connection)
    first = _counts(connection)
    assert seed.seed_demo_patients(connection) == []
    assert _counts(connection) == first


def test_seed_recreates_only_a_missing_demo_patient(connection):
    seed.seed_demo_patients(connection)
    patients = PatientRepository(connection)
    victim = patients.list_by_notes(seed.DEMO_MARKER)[0]
    patients.delete_with_records(victim["patient_id"])
    assert seed.seed_demo_patients(connection) == [victim["label"]]
    assert _counts(connection)["patients"] == 4


def test_reset_removes_only_demo_patients_and_all_their_records(connection):
    patients = PatientRepository(connection)
    other = patients.create(label="Someone else", age_years=None, sex=None, notes=None)
    seed.seed_demo_patients(connection)

    demo_id = patients.list_by_notes(seed.DEMO_MARKER)[0]["patient_id"]
    monitoring = MonitoringRepository(connection)
    session = monitoring.create_session(
        patient_id=demo_id, procedure_id=None, scenario_id="healthy", simulation_session_id=None
    )
    monitoring.record_event(session_id=session["session_id"], event_type="x", severity="info", message="m")

    assert seed.reset_demo_patients(connection) == 4
    counts = _counts(connection)
    assert counts == {
        "patients": 1,
        "procedures": 0,
        "vessels": 0,
        "lesions": 0,
        "stents": 0,
        "monitoring_sessions": 0,
        "events": 0,
    }
    assert patients.get(other["patient_id"])["label"] == "Someone else"
    assert seed.reset_demo_patients(connection) == 0


def test_main_runs_against_a_database_file(tmp_path, capsys):
    db_path = tmp_path / "seed.sqlite3"
    assert seed.main(["--db", str(db_path)]) == 0
    assert seed.main(["--db", str(db_path)]) == 0
    assert "nothing created" in capsys.readouterr().out
    assert seed.main(["--db", str(db_path), "--reset"]) == 0
    conn = init_db(db_path)
    assert conn.execute("SELECT COUNT(*) FROM patients").fetchone()[0] == 0
    conn.close()


def test_overview_marks_patients_without_a_vessel_or_deployed_stent_as_not_monitorable(connection):
    patients = PatientRepository(connection)
    vessels = VesselRepository(connection)
    no_vessel = patients.create(label="No vessel", age_years=None, sex=None, notes=None)
    planned = patients.create(label="Planned stent only", age_years=None, sex=None, notes=None)
    vessel = vessels.create_vessel(planned["patient_id"], None, "RCA", None, 2.0, 40.0)
    vessels.add_lesion(vessel["vessel_id"], None, 70.0, 6.0)
    vessels.add_stent(vessel["vessel_id"], "Planned DES", None, "planned", 0.9)

    by_label = {e.label: e for e in build_patient_overview(patients, vessels)}
    assert by_label["No vessel"].monitorable is False
    assert by_label["No vessel"].not_monitorable_reason == NO_VESSEL_REASON
    assert by_label["No vessel"].vessel_id is None
    entry = by_label["Planned stent only"]
    assert entry.monitorable is False
    assert entry.not_monitorable_reason == NO_DEPLOYED_STENT_REASON
    assert entry.stent_deployment_state == "planned"
    assert entry.lesion_severity_pct == 70.0


def test_overview_endpoint_returns_the_seeded_patients(monkeypatch):
    monkeypatch.setattr(db_module, "DB_PATH", Path(":memory:"))
    for reset in (
        db_module.reset_connection,
        reset_patient_repository,
        reset_procedure_repository,
        reset_vessel_repository,
        reset_monitoring_repository,
    ):
        reset()
    try:
        seed.seed_demo_patients(db_module.get_connection())
        with TestClient(app) as client:
            body = client.get("/monitoring/patient-overview").json()
        assert len(body["patients"]) == 4
        assert {p["stent_effectiveness"] for p in body["patients"]} == {0.95, 0.85, 0.60, 0.30}
        assert all(p["monitorable"] for p in body["patients"])
    finally:
        for reset in (
            db_module.reset_connection,
            reset_patient_repository,
            reset_procedure_repository,
            reset_vessel_repository,
            reset_monitoring_repository,
        ):
            reset()
