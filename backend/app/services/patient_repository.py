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
