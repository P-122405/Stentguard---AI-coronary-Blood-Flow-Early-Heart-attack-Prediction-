"""Seed seven synthetic, stented demo patients for the monitoring dashboard and the ward.

Usage (from the repository root, venv active):

    python scripts/seed_demo_patients.py           # create (idempotent)
    python scripts/seed_demo_patients.py --reset   # remove only the demo patients
    python scripts/seed_demo_patients.py --clean-history
        # back up the database to backups/, then remove every monitoring session,
        # measurement, prediction and event; patients, procedures, vessels, lesions
        # and stents are kept

Each demo patient gets a procedure, one vessel (2.0 mm radius, 40 mm --
the simulator's defaults), an 80% / 6 mm lesion and a *deployed* stent.
They differ only in stent effectiveness, so the monitor shows visibly
different results against the healthy reference:

    0.95  well deployed       ->  4% residual narrowing
    0.85  typical             -> 12% residual narrowing
    0.60  under-expanded      -> 32% residual narrowing
    0.30  failing             -> 56% residual narrowing

Patient E has a simulated progression (time-compressed, synthetic): its
stent's effectiveness declines from 0.90 to 0.25 over 120 seconds of
monitoring along a sigmoid, so its residual narrowing climbs from 8% to
60% while it is watched -- starting within the healthy range, then
deviating, then significantly deviating. A prescribed schedule standing in for in-stent
restenosis -- not a biological model, and not how fast it really happens.

Patient F declines 0.95 -> 0.45 over 300 seconds, linear: it starts in the
healthy range and drifts into deviating later (slow restenosis). Patient G
declines 0.88 -> 0.20 over 90 seconds, sigmoid: it goes from a warning to a
critical alarm quickly (rapid failure). Both are synthetic and time-compressed.

All rows are created through the existing repositories. Seeded
patients are marked with `DEMO_MARKER` in `patients.notes`; that marker
is how a second run recognises them (no duplicates are created) and how
`--reset` finds them (no other patient is ever touched). Synthetic
records only -- not real patients, not clinical data.

Earlier versions of this script named the patients "Demo A - ..." to
"Demo D - ..." and the stents "Demo DES ...". A run without `--reset`
renames those records in place (same ids, so sessions and history stay
attached) instead of adding four new patients next to them. Likewise, a
seeded patient whose stent still carries earlier effectiveness or
progression values (Patient E was first seeded at 0.85 -> 0.25 over
180 s) is updated in place to the values below.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

if __package__ in (None, ""):
    # Running as `python scripts/seed_demo_patients.py` puts scripts/ --
    # not the repo root -- at sys.path[0]; same fix as train_baseline.py.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.app.core.db import DB_PATH, init_db  # noqa: E402
from backend.app.services.patient_repository import PatientRepository  # noqa: E402
from backend.app.services.procedure_repository import ProcedureRepository  # noqa: E402
from backend.app.services.vessel_repository import VesselRepository  # noqa: E402

DEMO_MARKER = "stentguard-demo-seed"

LESION_SEVERITY_PCT = 80.0
LESION_LENGTH_MM = 6.0
VESSEL_NAME = "LAD segment 1"
VESSEL_RADIUS_MM = 2.0
VESSEL_LENGTH_MM = 40.0
PROCEDURE_TYPE = "PCI"
PROCEDURE_PERFORMED_AT = "2026-10-01T09:00:00+00:00"
TARGET_VESSEL = "LAD"


@dataclass(frozen=True)
class DemoPatient:
    label: str
    stent_model: str
    stent_effectiveness: float
    progression_final_effectiveness: float | None = None
    progression_duration_s: float | None = None
    progression_shape: str | None = None


DEMO_PATIENTS: tuple[DemoPatient, ...] = (
    DemoPatient("Patient A - well-deployed stent", "DES 3.0x18mm (well deployed)", 0.95),
    DemoPatient("Patient B - typical stent result", "DES 3.0x18mm", 0.85),
    DemoPatient("Patient C - under-expanded stent", "DES 3.0x18mm (under-expanded)", 0.60),
    DemoPatient("Patient D - failing stent", "DES 3.0x18mm (failing)", 0.30),
    DemoPatient(
        "Patient E - progressive restenosis",
        "DES 3.0x18mm (simulated progression)",
        0.90,
        progression_final_effectiveness=0.25,
        progression_duration_s=120.0,
        progression_shape="sigmoid",
    ),
    DemoPatient(
        "Patient F - slow restenosis",
        "DES 3.0x18mm (slow restenosis)",
        0.95,
        progression_final_effectiveness=0.45,
        progression_duration_s=300.0,
        progression_shape="linear",
    ),
    DemoPatient(
        "Patient G - rapid failure",
        "DES 3.0x18mm (rapid failure)",
        0.88,
        progression_final_effectiveness=0.20,
        progression_duration_s=90.0,
        progression_shape="sigmoid",
    ),
)

# The names earlier versions of this script used, for the in-place rename.
LEGACY_LABEL_PREFIX = "Demo "
LEGACY_STENT_PREFIX = "Demo "


def _legacy_label(label: str) -> str:
    """'Patient A - ...' -> 'Demo A - ...'."""
    return LEGACY_LABEL_PREFIX + label.removeprefix("Patient ")


def rename_legacy_patients(connection: sqlite3.Connection) -> list[str]:
    """Rename seeded patients that still carry an earlier "Demo X" label
    (and their "Demo DES" stent names) to the current names, in place.
    Only rows marked with `DEMO_MARKER` are considered, and a legacy
    patient is skipped if the current label already exists (so this never
    creates a second "Patient X"). Returns the new labels applied."""
    patients = PatientRepository(connection)
    vessels = VesselRepository(connection)
    rows = patients.list_by_notes(DEMO_MARKER)
    labels = {row["label"] for row in rows}

    renamed: list[str] = []
    for demo in DEMO_PATIENTS:
        if demo.label in labels:
            continue
        legacy = next((row for row in rows if row["label"] == _legacy_label(demo.label)), None)
        if legacy is None:
            continue
        patients.update_label(legacy["patient_id"], demo.label)
        for vessel in vessels.list_for_patient(legacy["patient_id"]):
            for stent in vessels.list_stents(vessel["vessel_id"]):
                name = stent["model_name"]
                if name and name.startswith(LEGACY_STENT_PREFIX):
                    vessels.update_stent_model_name(stent["stent_id"], name.removeprefix(LEGACY_STENT_PREFIX))
        renamed.append(demo.label)
    return renamed


def _stent_values(demo: DemoPatient) -> tuple:
    return (
        demo.stent_effectiveness,
        demo.progression_final_effectiveness,
        demo.progression_duration_s,
        demo.progression_shape,
    )


def update_demo_stents(connection: sqlite3.Connection) -> list[str]:
    """Bring the stents of already-seeded demo patients up to the current
    effectiveness and progression values, in place (same ids, so sessions
    and history stay attached). Only rows marked with `DEMO_MARKER` and
    carrying a current label are considered, and only the stent named
    after that patient's `stent_model`. Returns the labels updated --
    empty when every seeded stent already matches."""
    patients = PatientRepository(connection)
    vessels = VesselRepository(connection)
    by_label = {demo.label: demo for demo in DEMO_PATIENTS}

    updated: list[str] = []
    for row in patients.list_by_notes(DEMO_MARKER):
        demo = by_label.get(row["label"])
        if demo is None:
            continue
        wanted = _stent_values(demo)
        changed = False
        for vessel in vessels.list_for_patient(row["patient_id"]):
            for stent in vessels.list_stents(vessel["vessel_id"]):
                if stent["model_name"] != demo.stent_model:
                    continue
                current = (
                    stent["effectiveness"],
                    stent["progression_final_effectiveness"],
                    stent["progression_duration_s"],
                    stent["progression_shape"],
                )
                if current != wanted:
                    vessels.update_stent_progression(stent["stent_id"], *wanted)
                    changed = True
        if changed:
            updated.append(demo.label)
    return updated


def seed_demo_patients(connection: sqlite3.Connection) -> list[str]:
    """Create any demo patient that does not exist yet (matched by label
    and `DEMO_MARKER`). Patients seeded under the earlier "Demo X" names
    are renamed in place first (`rename_legacy_patients`), so they count
    as existing, and seeded stents with earlier values are updated in
    place (`update_demo_stents`). Returns the labels created on this call
    -- empty on a second run."""
    rename_legacy_patients(connection)
    update_demo_stents(connection)
    patients = PatientRepository(connection)
    procedures = ProcedureRepository(connection)
    vessels = VesselRepository(connection)
    existing = {row["label"] for row in patients.list_by_notes(DEMO_MARKER)}

    created: list[str] = []
    for demo in DEMO_PATIENTS:
        if demo.label in existing:
            continue
        patient = patients.create(label=demo.label, age_years=None, sex=None, notes=DEMO_MARKER)
        procedure = procedures.create(
            patient_id=patient["patient_id"],
            procedure_type=PROCEDURE_TYPE,
            performed_at=PROCEDURE_PERFORMED_AT,
            target_vessel=TARGET_VESSEL,
            status="completed",
            notes=DEMO_MARKER,
        )
        vessel = vessels.create_vessel(
            patient_id=patient["patient_id"],
            procedure_id=procedure["procedure_id"],
            name=VESSEL_NAME,
            vessel_type=None,
            baseline_radius_mm=VESSEL_RADIUS_MM,
            baseline_length_mm=VESSEL_LENGTH_MM,
        )
        vessels.add_lesion(
            vessel["vessel_id"], location_frac=None, severity_pct=LESION_SEVERITY_PCT, length_mm=LESION_LENGTH_MM
        )
        vessels.add_stent(
            vessel["vessel_id"],
            model_name=demo.stent_model,
            location_frac=None,
            deployment_state="deployed",
            effectiveness=demo.stent_effectiveness,
            progression_final_effectiveness=demo.progression_final_effectiveness,
            progression_duration_s=demo.progression_duration_s,
            progression_shape=demo.progression_shape,
        )
        created.append(demo.label)
    return created


def reset_demo_patients(connection: sqlite3.Connection) -> int:
    """Delete every demo patient (and all of their records). Patients
    without `DEMO_MARKER` are never touched. Returns how many were
    removed."""
    patients = PatientRepository(connection)
    demo_rows = patients.list_by_notes(DEMO_MARKER)
    for row in demo_rows:
        patients.delete_with_records(row["patient_id"])
    return len(demo_rows)


# Monitoring history, children first so every delete respects the foreign keys.
HISTORY_TABLES: tuple[str, ...] = ("events", "predictions", "measurements", "monitoring_sessions")
# Every table --clean-history reports on: the patient records it keeps, then the history it removes.
REPORTED_TABLES: tuple[str, ...] = ("patients", "procedures", "vessels", "lesions", "stents") + HISTORY_TABLES
BACKUP_DIR = Path(__file__).resolve().parent.parent / "backups"


def count_rows(connection: sqlite3.Connection) -> dict[str, int]:
    return {table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in REPORTED_TABLES}


def clean_history(connection: sqlite3.Connection) -> dict[str, int]:
    """Delete every monitoring session and its measurements, predictions and
    events. Patients, procedures, vessels, lesions and stents are not touched.
    Returns the number of rows removed from each history table."""
    removed: dict[str, int] = {}
    with connection:
        for table in HISTORY_TABLES:
            removed[table] = connection.execute(f"DELETE FROM {table}").rowcount
    return removed


def backup_database(db_path: Path, backup_dir: Path = BACKUP_DIR) -> Path:
    """Copy the database to `backup_dir` with SQLite's own backup API (safe while it is in use).
    The copy is named after the database and the time, so earlier backups are never overwritten."""
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = backup_dir / f"{db_path.stem}-before-clean-history-{stamp}{db_path.suffix}"
    source = sqlite3.connect(db_path)
    try:
        destination = sqlite3.connect(target)
        try:
            source.backup(destination)
        finally:
            destination.close()
    finally:
        source.close()
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--reset", action="store_true", help="remove only the seeded patients, then exit")
    parser.add_argument(
        "--clean-history",
        action="store_true",
        help="back up the database, then remove all monitoring sessions, measurements, predictions and events",
    )
    parser.add_argument("--db", type=Path, default=DB_PATH, help=f"SQLite database (default: {DB_PATH})")
    args = parser.parse_args(argv)
    if args.reset and args.clean_history:
        parser.error("--reset and --clean-history cannot be combined")

    if args.clean_history:
        backup = backup_database(args.db)
        print(f"Backed up {args.db} to {backup}")
        connection = init_db(args.db)
        try:
            before = count_rows(connection)
            removed = clean_history(connection)
            after = count_rows(connection)
        finally:
            connection.close()
        print("Row counts (before -> after):")
        for table in REPORTED_TABLES:
            print(f"  {table:<20} {before[table]:>7} -> {after[table]}")
        print("Removed history: " + ", ".join(f"{table} {removed[table]}" for table in HISTORY_TABLES))
        return 0

    connection = init_db(args.db)
    try:
        if args.reset:
            removed = reset_demo_patients(connection)
            print(f"Removed {removed} patient(s) from {args.db}")
            return 0
        renamed = rename_legacy_patients(connection)
        for label in renamed:
            print(f"Renamed earlier seeded patient to: {label}")
        for label in update_demo_stents(connection):
            print(f"Updated stent values in place for: {label}")
        created = seed_demo_patients(connection)
        if created:
            print(f"Created {len(created)} patient(s) in {args.db}:")
            for label in created:
                print(f"  - {label}")
        else:
            print(f"All {len(DEMO_PATIENTS)} patients already exist in {args.db}; nothing created.")
        return 0
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
