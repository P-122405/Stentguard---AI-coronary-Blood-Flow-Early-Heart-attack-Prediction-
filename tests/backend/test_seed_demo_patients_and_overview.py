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


def test_seed_creates_seven_stented_patients_with_the_documented_effectiveness(connection):
    created = seed.seed_demo_patients(connection)
    assert len(created) == 7
    overview = build_patient_overview(PatientRepository(connection), VesselRepository(connection))
    by_label = {entry.label: entry for entry in overview}
    assert sorted(e.stent_effectiveness for e in overview) == [0.30, 0.60, 0.85, 0.88, 0.90, 0.95, 0.95]
    # Patients A-D have no progression; E declines 0.90 -> 0.25 over 120 s (sigmoid);
    # F declines 0.95 -> 0.45 over 300 s (linear); G declines 0.88 -> 0.20 over 90 s (sigmoid).
    expected = {
        "Patient E": (0.25, 120.0, "sigmoid"),
        "Patient F": (0.45, 300.0, "linear"),
        "Patient G": (0.20, 90.0, "sigmoid"),
    }
    for label, entry in by_label.items():
        progression = (entry.progression_final_effectiveness, entry.progression_duration_s, entry.progression_shape)
        prefix = label[:9]
        assert progression == expected.get(prefix, (None, None, None))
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
    assert _counts(connection)["patients"] == 7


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

    assert seed.reset_demo_patients(connection) == 7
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
        assert len(body["patients"]) == 7
        assert {p["stent_effectiveness"] for p in body["patients"]} == {0.95, 0.90, 0.88, 0.85, 0.60, 0.30}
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


def _make_legacy(conn) -> None:
    """Turn freshly seeded rows back into what the earlier version of the
    script wrote: Patients A-D only (E, F and G were added later), with
    "Demo X - ..." labels and "Demo DES ..." stent names."""
    patients = PatientRepository(conn)
    for row in patients.list_by_notes(seed.DEMO_MARKER):
        if row["label"][:9] in ("Patient E", "Patient F", "Patient G"):
            patients.delete_with_records(row["patient_id"])
    conn.execute(
        "UPDATE patients SET label = 'Demo ' || substr(label, length('Patient ') + 1) WHERE notes = ?",
        (seed.DEMO_MARKER,),
    )
    conn.execute("UPDATE stents SET model_name = 'Demo ' || model_name")
    conn.commit()


def test_seed_renames_patients_seeded_under_the_old_demo_names_in_place(connection):
    seed.seed_demo_patients(connection)
    _make_legacy(connection)
    patients = PatientRepository(connection)
    legacy = {row["label"]: row["patient_id"] for row in patients.list_by_notes(seed.DEMO_MARKER)}
    assert sorted(legacy) == [
        "Demo A - well-deployed stent",
        "Demo B - typical stent result",
        "Demo C - under-expanded stent",
        "Demo D - failing stent",
    ]
    before = _counts(connection)

    # A-D are renamed in place; E, F and G, which the old script never wrote, are created.
    assert seed.seed_demo_patients(connection) == [
        "Patient E - progressive restenosis",
        "Patient F - slow restenosis",
        "Patient G - rapid failure",
    ]

    after = _counts(connection)
    assert after["patients"] == before["patients"] + 3  # no duplicates of A-D
    rows = {row["label"]: row["patient_id"] for row in patients.list_by_notes(seed.DEMO_MARKER)}
    assert sorted(rows) == sorted(p.label for p in seed.DEMO_PATIENTS)
    # Same patient ids: renamed in place, so linked records stay attached.
    assert sorted(v for k, v in rows.items() if not k.startswith(("Patient E", "Patient F", "Patient G"))) == sorted(legacy.values())
    assert rows["Patient C - under-expanded stent"] == legacy["Demo C - under-expanded stent"]
    stent_names = sorted(r[0] for r in connection.execute("SELECT model_name FROM stents"))
    assert stent_names == sorted(p.stent_model for p in seed.DEMO_PATIENTS)
    # A further run is a no-op.
    assert seed.rename_legacy_patients(connection) == []
    assert seed.seed_demo_patients(connection) == []


def test_rename_never_touches_unmarked_patients_or_creates_a_second_patient_x(connection):
    seed.seed_demo_patients(connection)
    patients = PatientRepository(connection)
    # An unmarked patient that happens to use an old name is left alone.
    other = patients.create(label="Demo A - well-deployed stent", age_years=None, sex=None, notes=None)
    # A marked legacy row whose current-name twin already exists is not renamed.
    twin = patients.create(label="Demo B - typical stent result", age_years=None, sex=None, notes=seed.DEMO_MARKER)

    assert seed.rename_legacy_patients(connection) == []
    assert patients.get(other["patient_id"])["label"] == "Demo A - well-deployed stent"
    assert patients.get(twin["patient_id"])["label"] == "Demo B - typical stent result"
    labels = [row["label"] for row in patients.list_by_notes(seed.DEMO_MARKER)]
    assert labels.count("Patient B - typical stent result") == 1


def test_seed_cli_reports_the_rename(tmp_path, capsys):
    db_file = tmp_path / "legacy.sqlite3"
    conn = init_db(db_file)
    seed.seed_demo_patients(conn)
    _make_legacy(conn)
    conn.close()

    assert seed.main(["--db", str(db_file)]) == 0
    out = capsys.readouterr().out
    assert out.count("Renamed earlier seeded patient to:") == 4
    assert "Created 3 patient(s)" in out
    assert "Patient E - progressive restenosis" in out
    assert "Patient F - slow restenosis" in out
    assert "Patient G - rapid failure" in out


# --------------------------------------------------------------------------
# Narrowing after stent (residual_stenosis_pct) on the patient list.
# --------------------------------------------------------------------------


def test_overview_reports_the_narrowing_left_after_the_stent_for_each_seeded_patient(connection):
    seed.seed_demo_patients(connection)
    overview = build_patient_overview(PatientRepository(connection), VesselRepository(connection))
    by_effectiveness = {e.stent_effectiveness: e.residual_stenosis_pct for e in overview}
    assert by_effectiveness == {
        0.95: pytest.approx(4.0),
        0.90: pytest.approx(8.0),
        0.88: pytest.approx(9.6),
        0.85: pytest.approx(12.0),
        0.60: pytest.approx(32.0),
        0.30: pytest.approx(56.0),
    }


def test_overview_narrowing_after_stent_equals_what_monitoring_actually_simulates(connection):
    from backend.app.services.clinical_scenario import build_clinical_scenario_config
    from backend.app.services.simulation_session import _run_scenario

    seed.seed_demo_patients(connection)
    vessels = VesselRepository(connection)
    for entry in build_patient_overview(PatientRepository(connection), vessels):
        config = build_clinical_scenario_config(
            vessel_id=entry.vessel_id, patient_id=entry.patient_id, procedure_id=entry.procedure_id, vessels=vessels
        ).scenario_config
        simulated = _run_scenario(config).summary_metrics["stenosis_percentage"]
        assert entry.residual_stenosis_pct == pytest.approx(simulated), entry.label


def test_overview_narrowing_uses_the_same_fallback_as_monitoring_and_is_null_when_not_monitorable(connection):
    patients = PatientRepository(connection)
    vessels = VesselRepository(connection)
    no_effectiveness = patients.create(label="Stent without effectiveness", age_years=None, sex=None, notes=None)
    vessel = vessels.create_vessel(no_effectiveness["patient_id"], None, "LCx", None, 2.0, 40.0)
    vessels.add_lesion(vessel["vessel_id"], None, 80.0, 6.0)
    vessels.add_stent(vessel["vessel_id"], "DES", None, "deployed", None)
    planned = patients.create(label="Planned stent only", age_years=None, sex=None, notes=None)
    planned_vessel = vessels.create_vessel(planned["patient_id"], None, "RCA", None, 2.0, 40.0)
    vessels.add_lesion(planned_vessel["vessel_id"], None, 70.0, 6.0)
    vessels.add_stent(planned_vessel["vessel_id"], "Planned DES", None, "planned", 0.9)
    patients.create(label="No vessel", age_years=None, sex=None, notes=None)

    by_label = {e.label: e for e in build_patient_overview(patients, vessels)}
    # No recorded effectiveness -> the simulation's DEFAULT_STENT_EFFECTIVENESS (0.85): 80 * 0.15 = 12.
    assert by_label["Stent without effectiveness"].residual_stenosis_pct == pytest.approx(12.0)
    assert by_label["Planned stent only"].residual_stenosis_pct is None
    assert by_label["No vessel"].residual_stenosis_pct is None


def test_overview_reports_the_physics_status_for_each_seeded_patient(connection):
    seed.seed_demo_patients(connection)
    overview = build_patient_overview(PatientRepository(connection), VesselRepository(connection))
    by_effectiveness = {e.stent_effectiveness: (e.comparison_status, e.pressure_drop_ratio) for e in overview}
    assert by_effectiveness[0.95] == ("within healthy range", pytest.approx(1.0266, abs=1e-4))
    # Patient E starts inside the healthy range, so both status changes happen live.
    assert by_effectiveness[0.90] == ("within healthy range", pytest.approx(1.0594, abs=1e-4))
    assert by_effectiveness[0.85] == ("deviating", pytest.approx(1.1001, abs=1e-4))
    assert by_effectiveness[0.60] == ("deviating", pytest.approx(1.5515, abs=1e-4))
    assert by_effectiveness[0.30] == ("significantly deviating", pytest.approx(4.8520, abs=1e-4))


def test_overview_status_equals_the_status_monitoring_streams(connection):
    import backend.app.services.simulation_stream as stream_module
    from backend.app.services.clinical_scenario import build_clinical_scenario_config
    from backend.app.services.simulation_session import SimulationSessionStore

    seed.seed_demo_patients(connection)
    vessels = VesselRepository(connection)
    for entry in build_patient_overview(PatientRepository(connection), vessels):
        config = build_clinical_scenario_config(
            vessel_id=entry.vessel_id, patient_id=entry.patient_id, procedure_id=entry.procedure_id, vessels=vessels
        ).scenario_config
        session = SimulationSessionStore().start(config)
        frame = stream_module._build_frame(session, 250, session.result.time[250], (None, True), None)
        assert entry.comparison_status == frame.comparison.status, entry.label
        assert entry.pressure_drop_ratio == pytest.approx(frame.comparison.pressure_drop_ratio), entry.label


def test_overview_status_is_null_when_not_monitorable(connection):
    patients = PatientRepository(connection)
    no_vessel = patients.create(label="No vessel", age_years=None, sex=None, notes=None)
    overview = build_patient_overview(patients, VesselRepository(connection))
    entry = next(e for e in overview if e.patient_id == no_vessel["patient_id"])
    assert entry.comparison_status is None
    assert entry.pressure_drop_ratio is None


# --------------------------------------------------------------------------
# Seeded stents with earlier values are updated in place.
# --------------------------------------------------------------------------


def _patient_e_stent(conn):
    return conn.execute(
        "SELECT s.stent_id, s.effectiveness, s.progression_final_effectiveness, s.progression_duration_s, "
        "s.progression_shape FROM stents s JOIN vessels v ON v.vessel_id = s.vessel_id "
        "JOIN patients p ON p.patient_id = v.patient_id WHERE p.label LIKE 'Patient E%'"
    ).fetchall()


def _make_old_patient_e(conn) -> None:
    """Put Patient E's stent back to the values first seeded: 0.85 -> 0.25 over 180 s."""
    conn.execute(
        "UPDATE stents SET effectiveness = 0.85, progression_duration_s = 180.0 WHERE model_name = ?",
        ("DES 3.0x18mm (simulated progression)",),
    )
    conn.commit()


def test_seed_updates_an_existing_patient_e_in_place_without_a_duplicate(connection):
    seed.seed_demo_patients(connection)
    _make_old_patient_e(connection)
    (old,) = _patient_e_stent(connection)
    assert (old["effectiveness"], old["progression_duration_s"]) == (0.85, 180.0)
    before = _counts(connection)
    patient_ids = sorted(r["patient_id"] for r in PatientRepository(connection).list_by_notes(seed.DEMO_MARKER))

    assert seed.seed_demo_patients(connection) == []

    assert _counts(connection) == before  # nothing created
    assert sorted(r["patient_id"] for r in PatientRepository(connection).list_by_notes(seed.DEMO_MARKER)) == patient_ids
    (new,) = _patient_e_stent(connection)
    assert new["stent_id"] == old["stent_id"]  # same row, updated in place
    assert tuple(new)[1:] == (0.90, 0.25, 120.0, "sigmoid")
    # A further run changes nothing.
    assert seed.update_demo_stents(connection) == []


def test_update_leaves_patients_a_to_d_and_unmarked_patients_alone(connection):
    seed.seed_demo_patients(connection)
    patients = PatientRepository(connection)
    vessels = VesselRepository(connection)
    _make_old_patient_e(connection)
    other = patients.create(label="Patient E - progressive restenosis", age_years=None, sex=None, notes=None)
    vessel = vessels.create_vessel(other["patient_id"], None, "RCA", None, 2.0, 40.0)
    vessels.add_stent(vessel["vessel_id"], "DES 3.0x18mm (simulated progression)", None, "deployed", 0.5)
    before = {r[0]: tuple(r) for r in connection.execute("SELECT * FROM stents")}

    assert seed.update_demo_stents(connection) == ["Patient E - progressive restenosis"]

    after = {r[0]: tuple(r) for r in connection.execute("SELECT * FROM stents")}
    changed = [sid for sid in before if before[sid] != after[sid]]
    assert len(changed) == 1
    assert after[changed[0]][0] == _patient_e_stent(connection)[0]["stent_id"]
    unmarked = vessels.list_stents(vessel["vessel_id"])[0]
    assert unmarked["effectiveness"] == 0.5  # the unmarked look-alike is untouched


def test_seed_cli_reports_the_in_place_update(tmp_path, capsys):
    db_file = tmp_path / "old_e.sqlite3"
    conn = init_db(db_file)
    seed.seed_demo_patients(conn)
    _make_old_patient_e(conn)
    conn.close()

    assert seed.main(["--db", str(db_file)]) == 0
    out = capsys.readouterr().out
    assert "Updated stent values in place for: Patient E - progressive restenosis" in out
    assert "nothing created" in out
