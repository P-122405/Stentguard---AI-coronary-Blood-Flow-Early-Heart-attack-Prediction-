"""Core Phase 1: Vessel/Lesion/Stent persistence (SQLite via
`backend.app.core.db`).

One repository for all three tables (rather than three separate
files): a lesion/stent has no independent lifecycle apart from its
owning vessel, and `GET /vessels/{id}/state` (the only vessel-reading
endpoint Phase 1's API design calls for) needs all three together --
splitting them into separate repository classes would not track any
real seam in how this data is used.

`create_vessel`/`add_lesion`/`add_stent` are wired to
`POST /vessels`, `POST /vessels/{id}/lesions`, `POST /vessels/{id}/stents`
(`backend.app.api.vessels`) -- see that module's docstring.
"""
from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone

from backend.app.core.db import get_connection


class VesselNotFoundError(KeyError):
    """Raised when a `vessel_id` does not exist."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class VesselRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._conn = connection

    # -- vessels --------------------------------------------------------

    def create_vessel(
        self,
        patient_id: str,
        procedure_id: str | None,
        name: str,
        vessel_type: str | None,
        baseline_radius_mm: float,
        baseline_length_mm: float,
    ) -> sqlite3.Row:
        vessel_id = str(uuid.uuid4())
        now = _now()
        self._conn.execute(
            "INSERT INTO vessels "
            "(vessel_id, patient_id, procedure_id, name, vessel_type, baseline_radius_mm, baseline_length_mm, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (vessel_id, patient_id, procedure_id, name, vessel_type, baseline_radius_mm, baseline_length_mm, now, now),
        )
        self._conn.commit()
        return self.get_vessel(vessel_id)

    def get_vessel(self, vessel_id: str) -> sqlite3.Row:
        row = self._conn.execute("SELECT * FROM vessels WHERE vessel_id = ?", (vessel_id,)).fetchone()
        if row is None:
            raise VesselNotFoundError(vessel_id)
        return row

    def list_for_procedure(self, procedure_id: str) -> list[sqlite3.Row]:
        """Core Phase 2H: the read side of "a Procedure must identify
        its Vessel" -- `vessels.procedure_id` already exists as a real
        FK (Core Phase 1 schema); this was simply never queryable in
        that direction. Returns `[]` for a procedure with no vessel
        recorded yet -- never an error, exactly like `list_lesions`/
        `list_stents` already treat "none yet" as a normal, empty
        result rather than a failure."""
        return self._conn.execute(
            "SELECT * FROM vessels WHERE procedure_id = ? ORDER BY created_at", (procedure_id,)
        ).fetchall()

    def list_for_patient(self, patient_id: str) -> list[sqlite3.Row]:
        """Monitoring redesign: every vessel recorded for a patient,
        oldest first (`rowid` breaks `created_at` ties, as in
        `list_lesions`). `[]` when none exist."""
        return self._conn.execute(
            "SELECT * FROM vessels WHERE patient_id = ? ORDER BY created_at, rowid", (patient_id,)
        ).fetchall()

    # -- lesions ----------------------------------------------------------

    def add_lesion(
        self, vessel_id: str, location_frac: float | None, severity_pct: float, length_mm: float
    ) -> sqlite3.Row:
        lesion_id = str(uuid.uuid4())
        now = _now()
        self._conn.execute(
            "INSERT INTO lesions (lesion_id, vessel_id, location_frac, severity_pct, length_mm, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (lesion_id, vessel_id, location_frac, severity_pct, length_mm, now, now),
        )
        self._conn.commit()
        return self._conn.execute("SELECT * FROM lesions WHERE lesion_id = ?", (lesion_id,)).fetchone()

    def list_lesions(self, vessel_id: str) -> list[sqlite3.Row]:
        # `rowid` (SQLite's own monotonic insertion-order column) breaks
        # ties on `created_at` -- same fix, same reason, as
        # `MonitoringRepository.list_measurements` (see that method's
        # docstring): `datetime.now()` resolution on the host platform
        # can produce two lesions with an identical `created_at` string,
        # and `backend.app.services.clinical_scenario`'s "select the
        # latest lesion" now depends on this order being unambiguous.
        return self._conn.execute(
            "SELECT * FROM lesions WHERE vessel_id = ? ORDER BY created_at, rowid", (vessel_id,)
        ).fetchall()

    # -- stents -----------------------------------------------------------

    def add_stent(
        self,
        vessel_id: str,
        model_name: str | None,
        location_frac: float | None,
        deployment_state: str,
        effectiveness: float | None,
        *,
        progression_final_effectiveness: float | None = None,
        progression_duration_s: float | None = None,
        progression_shape: str | None = None,
    ) -> sqlite3.Row:
        """The three `progression_*` fields describe an optional simulated
        progression (time-compressed, synthetic): the stent's effectiveness
        declining from `effectiveness` to `progression_final_effectiveness`
        over `progression_duration_s` of monitoring. All `None` (the
        default) means no progression -- the stent behaves exactly as before.
        Validation lives in `StentCreateRequest`."""
        stent_id = str(uuid.uuid4())
        now = _now()
        self._conn.execute(
            "INSERT INTO stents (stent_id, vessel_id, model_name, location_frac, deployment_state, effectiveness, "
            "progression_final_effectiveness, progression_duration_s, progression_shape, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                stent_id,
                vessel_id,
                model_name,
                location_frac,
                deployment_state,
                effectiveness,
                progression_final_effectiveness,
                progression_duration_s,
                progression_shape,
                now,
                now,
            ),
        )
        self._conn.commit()
        return self._conn.execute("SELECT * FROM stents WHERE stent_id = ?", (stent_id,)).fetchone()

    def update_stent_model_name(self, stent_id: str, model_name: str | None) -> sqlite3.Row:
        """Rename a stent's model in place. Used only by
        `scripts/seed_demo_patients.py` to migrate its own earlier stent
        names; no API route exposes it."""
        self._conn.execute(
            "UPDATE stents SET model_name = ?, updated_at = ? WHERE stent_id = ?", (model_name, _now(), stent_id)
        )
        self._conn.commit()
        row = self._conn.execute("SELECT * FROM stents WHERE stent_id = ?", (stent_id,)).fetchone()
        if row is None:
            raise KeyError(stent_id)
        return row

    def update_stent_progression(
        self,
        stent_id: str,
        effectiveness: float | None,
        progression_final_effectiveness: float | None,
        progression_duration_s: float | None,
        progression_shape: str | None,
    ) -> sqlite3.Row:
        """Set a stent's effectiveness and progression fields in place.
        Used only by `scripts/seed_demo_patients.py` to bring its own
        seeded stents up to the current values; no API route exposes it."""
        self._conn.execute(
            "UPDATE stents SET effectiveness = ?, progression_final_effectiveness = ?, progression_duration_s = ?, "
            "progression_shape = ?, updated_at = ? WHERE stent_id = ?",
            (effectiveness, progression_final_effectiveness, progression_duration_s, progression_shape, _now(), stent_id),
        )
        self._conn.commit()
        row = self._conn.execute("SELECT * FROM stents WHERE stent_id = ?", (stent_id,)).fetchone()
        if row is None:
            raise KeyError(stent_id)
        return row

    def list_stents(self, vessel_id: str) -> list[sqlite3.Row]:
        # Same `rowid` tiebreak as `list_lesions` above, for the same
        # reason: `backend.app.services.clinical_scenario`'s "select the
        # latest deployed stent" depends on this order being unambiguous.
        return self._conn.execute(
            "SELECT * FROM stents WHERE vessel_id = ? ORDER BY created_at, rowid", (vessel_id,)
        ).fetchall()


_repository_singleton: VesselRepository | None = None


def get_vessel_repository() -> VesselRepository:
    global _repository_singleton
    if _repository_singleton is None:
        _repository_singleton = VesselRepository(get_connection())
    return _repository_singleton


def reset_vessel_repository() -> None:
    """Test-only hook. Never called from production code."""
    global _repository_singleton
    _repository_singleton = None
