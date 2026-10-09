"""Seed four synthetic, stented demo patients for the monitoring dashboard.

Usage (from the repository root, venv active):

    python scripts/seed_demo_patients.py           # create (idempotent)
    python scripts/seed_demo_patients.py --reset   # remove only the demo patients

Each demo patient gets a procedure, one vessel (2.0 mm radius, 40 mm --
the simulator's defaults), an 80% / 6 mm lesion and a *deployed* stent.
They differ only in stent effectiveness, so the monitor shows visibly
different results against the healthy reference:

    0.95  well deployed       ->  4% residual narrowing
    0.85  typical             -> 12% residual narrowing
    0.60  under-expanded      -> 32% residual narrowing
    0.30  failing             -> 56% residual narrowing

All rows are created through the existing repositories. Demo patients
are marked with `DEMO_MARKER` in `patients.notes`; that marker is how a
second run recognises them (no duplicates are created) and how
`--reset` finds them (no other patient is ever touched). Synthetic
records only -- not real patients, not clinical data.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from dataclasses import dataclass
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


DEMO_PATIENTS: tuple[DemoPatient, ...] = (
    DemoPatient("Demo A - well-deployed stent", "Demo DES 3.0x18mm (well deployed)", 0.95),
    DemoPatient("Demo B - typical stent result", "Demo DES 3.0x18mm", 0.85),
    DemoPatient("Demo C - under-expanded stent", "Demo DES 3.0x18mm (under-expanded)", 0.60),
    DemoPatient("Demo D - failing stent", "Demo DES 3.0x18mm (failing)", 0.30),
)


def seed_demo_patients(connection: sqlite3.Connection) -> list[str]:
    """Create any demo patient that does not exist yet (matched by label
    and `DEMO_MARKER`). Returns the labels created on this call -- empty
    on a second run."""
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--reset", action="store_true", help="remove only the demo patients, then exit")
    parser.add_argument("--db", type=Path, default=DB_PATH, help=f"SQLite database (default: {DB_PATH})")
    args = parser.parse_args(argv)

    connection = init_db(args.db)
    try:
        if args.reset:
            removed = reset_demo_patients(connection)
            print(f"Removed {removed} demo patient(s) from {args.db}")
            return 0
        created = seed_demo_patients(connection)
        if created:
            print(f"Created {len(created)} demo patient(s) in {args.db}:")
            for label in created:
                print(f"  - {label}")
        else:
            print(f"All {len(DEMO_PATIENTS)} demo patients already exist in {args.db}; nothing created.")
        return 0
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
