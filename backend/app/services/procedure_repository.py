"""Core Phase 1: Procedure persistence (SQLite via `backend.app.core.db`).

Same shape as `backend.app.services.patient_repository` -- see that
module's docstring for the pattern this mirrors. Owns SQL for the
`procedures` table only.
"""
from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone

from backend.app.core.db import get_connection


class ProcedureNotFoundError(KeyError):
    """Raised when a `procedure_id` does not exist."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ProcedureRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._conn = connection

    def create(
        self,
        patient_id: str,
        procedure_type: str,
        performed_at: str,
        target_vessel: str,
        status: str,
        notes: str | None,
    ) -> sqlite3.Row:
        procedure_id = str(uuid.uuid4())
        now = _now()
        self._conn.execute(
            "INSERT INTO procedures "
            "(procedure_id, patient_id, procedure_type, performed_at, target_vessel, status, notes, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (procedure_id, patient_id, procedure_type, performed_at, target_vessel, status, notes, now, now),
        )
        self._conn.commit()
        return self.get(procedure_id)

    def get(self, procedure_id: str) -> sqlite3.Row:
        row = self._conn.execute("SELECT * FROM procedures WHERE procedure_id = ?", (procedure_id,)).fetchone()
        if row is None:
            raise ProcedureNotFoundError(procedure_id)
        return row

    def list_for_patient(self, patient_id: str) -> list[sqlite3.Row]:
        return self._conn.execute(
            "SELECT * FROM procedures WHERE patient_id = ? ORDER BY performed_at", (patient_id,)
        ).fetchall()


_repository_singleton: ProcedureRepository | None = None


def get_procedure_repository() -> ProcedureRepository:
    global _repository_singleton
    if _repository_singleton is None:
        _repository_singleton = ProcedureRepository(get_connection())
    return _repository_singleton


def reset_procedure_repository() -> None:
    """Test-only hook. Never called from production code."""
    global _repository_singleton
    _repository_singleton = None
