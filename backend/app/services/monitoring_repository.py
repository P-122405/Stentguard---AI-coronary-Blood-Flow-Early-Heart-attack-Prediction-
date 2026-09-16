"""Core Phase 1: MonitoringSession/Measurement/Prediction/Event
persistence (SQLite via `backend.app.core.db`).

One repository for all four tables, for the same reason
`backend.app.services.vessel_repository` groups vessel/lesion/stent:
measurements/predictions/events have no lifecycle independent of their
owning monitoring session. See `backend.app.schemas.monitoring`'s
module docstring for the MonitoringSession-vs-MVP-SimulationSession
distinction and for why `record_measurement`/`record_prediction`/
`record_event` are implemented and tested here without a matching
write endpoint yet.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone

from backend.app.core.db import get_connection


class MonitoringSessionNotFoundError(KeyError):
    """Raised when a `session_id` does not exist."""


class InvalidSessionTransitionError(ValueError):
    """Raised by `start`/`stop` when the session isn't in a state that
    transition is valid from (Phase 1 keeps this strict, unlike the
    MVP `SimulationSessionStore.stop`'s idempotent-stop convenience --
    a persisted, patient-facing record benefits more from catching a
    caller's ordering mistake than from silently absorbing it)."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class MonitoringRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._conn = connection

    # -- monitoring sessions ---------------------------------------------

    def create_session(
        self,
        patient_id: str,
        procedure_id: str | None,
        scenario_id: str | None,
        simulation_session_id: str | None,
        vessel_id: str | None = None,
    ) -> sqlite3.Row:
        session_id = str(uuid.uuid4())
        now = _now()
        self._conn.execute(
            "INSERT INTO monitoring_sessions "
            "(session_id, patient_id, procedure_id, vessel_id, simulation_session_id, scenario_id, status, started_at, ended_at, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 'created', NULL, NULL, ?, ?)",
            (session_id, patient_id, procedure_id, vessel_id, simulation_session_id, scenario_id, now, now),
        )
        self._conn.commit()
        return self.get_session(session_id)

    def get_session(self, session_id: str) -> sqlite3.Row:
        row = self._conn.execute(
            "SELECT * FROM monitoring_sessions WHERE session_id = ?", (session_id,)
        ).fetchone()
        if row is None:
            raise MonitoringSessionNotFoundError(session_id)
        return row

    def list_for_patient(self, patient_id: str) -> list[sqlite3.Row]:
        return self._conn.execute(
            "SELECT * FROM monitoring_sessions WHERE patient_id = ? ORDER BY created_at", (patient_id,)
        ).fetchall()

    def get_by_simulation_session_id(self, simulation_session_id: str) -> sqlite3.Row | None:
        """Core Phase 2H: the reverse direction of the clinical/runtime
        bridge -- "given a live simulation session, which patient/
        procedure does it belong to" (requirement 7). Returns `None`,
        never raises, when no `MonitoringSession` references this id --
        a perfectly normal case for the many simulation sessions
        started via the plain, non-clinical `POST /simulation/start`
        path, which never touches this table at all. `simulation_session_id`
        has no uniqueness constraint at the schema level, but in
        practice is set exactly once, by exactly one `.../start` call,
        from a freshly-minted `SimulationSessionStore` UUID (see
        `backend.app.api.monitoring.start_monitoring_session`) -- so
        `ORDER BY created_at DESC LIMIT 1` (most recent) is a defensive
        tie-break, not a claim that duplicates are expected."""
        return self._conn.execute(
            "SELECT * FROM monitoring_sessions WHERE simulation_session_id = ? ORDER BY created_at DESC LIMIT 1",
            (simulation_session_id,),
        ).fetchone()

    def start_session(self, session_id: str, simulation_session_id: str | None = None) -> sqlite3.Row:
        """`simulation_session_id`, when given, is written alongside the
        status transition -- the clinical/simulation integration seam
        (sprint work): the router links a real, already-started
        `SimulationSessionStore` session id here the first time a
        scenario-bearing `MonitoringSession` is started, rather than
        leaving the column permanently unpopulated. Omit (default
        `None`) to only transition status, unchanged from before this
        parameter existed -- an already-linked id (passed to
        `create_session` directly) is never overwritten by this method
        one way or the other; the router only ever passes a value here
        when the row didn't already have one.
        """
        session = self.get_session(session_id)
        if session["status"] != "created":
            raise InvalidSessionTransitionError(f"session {session_id} is {session['status']!r}, not 'created'")
        now = _now()
        if simulation_session_id is not None:
            self._conn.execute(
                "UPDATE monitoring_sessions SET status = 'running', started_at = ?, updated_at = ?, "
                "simulation_session_id = ? WHERE session_id = ?",
                (now, now, simulation_session_id, session_id),
            )
        else:
            self._conn.execute(
                "UPDATE monitoring_sessions SET status = 'running', started_at = ?, updated_at = ? WHERE session_id = ?",
                (now, now, session_id),
            )
        self._conn.commit()
        return self.get_session(session_id)

    def stop_session(self, session_id: str) -> sqlite3.Row:
        session = self.get_session(session_id)
        if session["status"] != "running":
            raise InvalidSessionTransitionError(f"session {session_id} is {session['status']!r}, not 'running'")
        now = _now()
        self._conn.execute(
            "UPDATE monitoring_sessions SET status = 'stopped', ended_at = ?, updated_at = ? WHERE session_id = ?",
            (now, now, session_id),
        )
        self._conn.commit()
        return self.get_session(session_id)

    # -- measurements -------------------------------------------------------

    def record_measurement(
        self,
        session_id: str,
        sim_time_s: float | None,
        pressure_mmhg: float | None,
        flow_ml_s: float | None,
        velocity_m_s: float | None,
        geometry: dict | None,
    ) -> sqlite3.Row:
        measurement_id = str(uuid.uuid4())
        now = _now()
        self._conn.execute(
            "INSERT INTO measurements "
            "(measurement_id, session_id, recorded_at, sim_time_s, pressure_mmhg, flow_ml_s, velocity_m_s, geometry_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (measurement_id, session_id, now, sim_time_s, pressure_mmhg, flow_ml_s, velocity_m_s, json.dumps(geometry) if geometry else None),
        )
        self._conn.commit()
        return self._conn.execute("SELECT * FROM measurements WHERE measurement_id = ?", (measurement_id,)).fetchone()

    def list_measurements(self, session_id: str, limit: int | None = None) -> list[sqlite3.Row]:
        """`rowid` (SQLite's own insertion-order column) is always the
        tiebreaker alongside `recorded_at`: `recorded_at` has only
        whatever resolution `datetime.now()` gives on the host platform,
        and a tight insert loop (e.g. streaming measurements once per
        WS tick) can produce two rows with an identical string value --
        `ORDER BY recorded_at` alone then has no defined order for that
        pair. `rowid` is monotonically assigned on insert and can never
        tie, so it always resolves the order the same way real insertion
        order did."""
        if limit is None:
            query = "SELECT * FROM measurements WHERE session_id = ? ORDER BY recorded_at, rowid"
            return self._conn.execute(query, (session_id,)).fetchall()

        # Select the N most recent by rowid-tiebroken descending order,
        # then reverse in Python -- a derived table (the old
        # `SELECT * FROM (subquery)` wrapping this used) does not carry
        # `rowid` through, so re-ordering ASC in a second SQL pass can't
        # reference it there. Reversing an already-fetched, already-small
        # (`limit`-bounded) list avoids that problem entirely.
        query = "SELECT * FROM measurements WHERE session_id = ? ORDER BY recorded_at DESC, rowid DESC LIMIT ?"
        rows = self._conn.execute(query, (session_id, limit)).fetchall()
        return list(reversed(rows))

    # -- predictions ----------------------------------------------------------

    def record_prediction(
        self, session_id: str, flow_state: str, confidence: float, model_version: str | None, disclaimer: str
    ) -> sqlite3.Row:
        prediction_id = str(uuid.uuid4())
        now = _now()
        self._conn.execute(
            "INSERT INTO predictions (prediction_id, session_id, recorded_at, flow_state, confidence, model_version, disclaimer) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (prediction_id, session_id, now, flow_state, confidence, model_version, disclaimer),
        )
        self._conn.commit()
        return self._conn.execute("SELECT * FROM predictions WHERE prediction_id = ?", (prediction_id,)).fetchone()

    def list_predictions(self, session_id: str) -> list[sqlite3.Row]:
        return self._conn.execute(
            "SELECT * FROM predictions WHERE session_id = ? ORDER BY recorded_at", (session_id,)
        ).fetchall()

    # -- events -----------------------------------------------------------

    def record_event(
        self, session_id: str, event_type: str, severity: str, message: str
    ) -> sqlite3.Row:
        event_id = str(uuid.uuid4())
        now = _now()
        self._conn.execute(
            "INSERT INTO events (event_id, session_id, recorded_at, event_type, severity, message, resolved) "
            "VALUES (?, ?, ?, ?, ?, ?, 0)",
            (event_id, session_id, now, event_type, severity, message),
        )
        self._conn.commit()
        return self._conn.execute("SELECT * FROM events WHERE event_id = ?", (event_id,)).fetchone()

    def list_events(self, session_id: str) -> list[sqlite3.Row]:
        return self._conn.execute(
            "SELECT * FROM events WHERE session_id = ? ORDER BY recorded_at", (session_id,)
        ).fetchall()


_repository_singleton: MonitoringRepository | None = None


def get_monitoring_repository() -> MonitoringRepository:
    global _repository_singleton
    if _repository_singleton is None:
        _repository_singleton = MonitoringRepository(get_connection())
    return _repository_singleton


def reset_monitoring_repository() -> None:
    """Test-only hook. Never called from production code."""
    global _repository_singleton
    _repository_singleton = None
