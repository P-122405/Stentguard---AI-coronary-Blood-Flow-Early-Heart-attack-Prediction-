"""Core Phase 1: Patient persistence (SQLite via `backend.app.core.db`).

Mirrors `backend.app.services.simulation_session.SimulationSessionStore`'s
shape exactly: a plain class wrapping a connection/dict, directly
instantiable and testable on its own (see that module's own tests),
plus a process-wide `get_patient_repository()`/`reset_patient_repository()`
singleton pair for production use via FastAPI `Depends()`.

Owns SQL for the `patients` table only -- no HTTP concerns, no
knowledge of procedures/vessels/sessions.
"""
from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone

from backend.app.core.db import get_connection


class PatientNotFoundError(KeyError):
    """Raised when a `patient_id` does not exist."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class PatientRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._conn = connection

    def create(self, label: str, age_years: int | None, sex: str | None, notes: str | None) -> sqlite3.Row:
        patient_id = str(uuid.uuid4())
        now = _now()
        self._conn.execute(
            "INSERT INTO patients (patient_id, label, age_years, sex, notes, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (patient_id, label, age_years, sex, notes, now, now),
        )
        self._conn.commit()
        return self.get(patient_id)

    def get(self, patient_id: str) -> sqlite3.Row:
        row = self._conn.execute("SELECT * FROM patients WHERE patient_id = ?", (patient_id,)).fetchone()
        if row is None:
            raise PatientNotFoundError(patient_id)
        return row

    def exists(self, patient_id: str) -> bool:
        row = self._conn.execute("SELECT 1 FROM patients WHERE patient_id = ?", (patient_id,)).fetchone()
        return row is not None

    def list_all(self) -> list[sqlite3.Row]:
        return self._conn.execute("SELECT * FROM patients ORDER BY created_at").fetchall()

    def list_by_notes(self, notes: str) -> list[sqlite3.Row]:
        """Patients whose `notes` field equals `notes` exactly -- used by
        scripts/seed_demo_patients.py to find its own demo patients."""
        return self._conn.execute(
            "SELECT * FROM patients WHERE notes = ? ORDER BY created_at, rowid", (notes,)
        ).fetchall()

    def update_label(self, patient_id: str, label: str) -> sqlite3.Row:
        """Rename a patient in place (same `patient_id`, so every linked
        record stays attached). Used only by
        `scripts/seed_demo_patients.py` to migrate its own earlier labels;
        no API route exposes it."""
        self.get(patient_id)  # raises PatientNotFoundError for an unknown id
        self._conn.execute(
            "UPDATE patients SET label = ?, updated_at = ? WHERE patient_id = ?", (label, _now(), patient_id)
        )
        self._conn.commit()
        return self.get(patient_id)

    def delete_with_records(self, patient_id: str) -> None:
        """Delete a patient and every row that belongs to them --
        monitoring sessions (with their measurements, predictions and
        events), stents, lesions, vessels and procedures -- in one
        transaction, children first. Used only by
        `scripts/seed_demo_patients.py --reset` for its own demo patients;
        no API route exposes it."""
        self.get(patient_id)  # raises PatientNotFoundError for an unknown id
        sessions = "SELECT session_id FROM monitoring_sessions WHERE patient_id = ?"
        vessels = "SELECT vessel_id FROM vessels WHERE patient_id = ?"
        with self._conn:
            for table in ("measurements", "predictions", "events"):
                self._conn.execute(f"DELETE FROM {table} WHERE session_id IN ({sessions})", (patient_id,))
            self._conn.execute("DELETE FROM monitoring_sessions WHERE patient_id = ?", (patient_id,))
            for table in ("stents", "lesions"):
                self._conn.execute(f"DELETE FROM {table} WHERE vessel_id IN ({vessels})", (patient_id,))
            self._conn.execute("DELETE FROM vessels WHERE patient_id = ?", (patient_id,))
            self._conn.execute("DELETE FROM procedures WHERE patient_id = ?", (patient_id,))
            self._conn.execute("DELETE FROM patients WHERE patient_id = ?", (patient_id,))


_repository_singleton: PatientRepository | None = None


def get_patient_repository() -> PatientRepository:
    """Process-wide singleton over the shared `get_connection()`
    connection -- matches every other service's `get_x()` pattern."""
    global _repository_singleton
    if _repository_singleton is None:
        _repository_singleton = PatientRepository(get_connection())
    return _repository_singleton


def reset_patient_repository() -> None:
    """Test-only hook. Never called from production code."""
    global _repository_singleton
    _repository_singleton = None
