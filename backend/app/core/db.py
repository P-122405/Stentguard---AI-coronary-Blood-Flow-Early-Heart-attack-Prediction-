"""Core Phase 1: local SQLite persistence for the patient/procedure/
vessel/monitoring-session domain (docs/STENTGUARD_ARCHITECTURE_DRAFT.md
Section 29: "Run/session history ... Core scope: SQLite (single file,
zero server)").

Python's built-in ``sqlite3`` module only -- no new dependency, no
server process, no ORM. Matches the project's existing "simplest thing
that can evolve cleanly" bias (Section 43 explicitly names SQLite as
the Core persistence choice, contingent on it "becoming useful," which
Phase 1's patient/monitoring-session domain now makes true).

This module owns only the connection/schema lifecycle. It has no
knowledge of patients, procedures, vessels, or sessions -- those live
in ``backend.app.services.*_repository``, each of which is handed a
connection and does its own SQL. Mirrors every other service's
"process-wide singleton, loaded once and reused" pattern
(``backend.app.services.inference``/``scenario_registry``/
``simulation_session``'s own ``get_x()``/``reset_x()`` pair) --
``get_connection()``/``reset_connection()`` here follow the identical
shape.

MVP boundary: the existing ``backend.app.services.simulation_session``
in-memory store is intentionally left untouched by this module -- Core
Phase 1 does not migrate simulation-session storage to SQLite, does
not change the simulation/ML request-response contracts, and does not
auto-link a ``MonitoringSession`` to a running simulation session (see
``backend.app.schemas.monitoring``'s own docstring for that boundary).
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
DB_PATH = _REPO_ROOT / "data" / "core" / "stentguard_core.sqlite3"

# One statement per table, executed with `executescript` -- plain DDL,
# no migration framework (Section 43 scopes this to "if persistence
# becomes useful," not "build a migration system"). `IF NOT EXISTS`
# makes `init_db` safe to call on every process start and from every
# test, matching `scenario_registry.load_scenario_registry`'s own
# "safe to call repeatedly" character.
_SCHEMA = """
CREATE TABLE IF NOT EXISTS patients (
    patient_id  TEXT PRIMARY KEY,
    label       TEXT NOT NULL,
    age_years   INTEGER,
    sex         TEXT,
    notes       TEXT,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS procedures (
    procedure_id    TEXT PRIMARY KEY,
    patient_id      TEXT NOT NULL REFERENCES patients(patient_id),
    procedure_type  TEXT NOT NULL,
    performed_at    TEXT NOT NULL,
    target_vessel   TEXT NOT NULL,
    status          TEXT NOT NULL,
    notes           TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_procedures_patient ON procedures(patient_id);

CREATE TABLE IF NOT EXISTS vessels (
    vessel_id           TEXT PRIMARY KEY,
    patient_id          TEXT NOT NULL REFERENCES patients(patient_id),
    procedure_id        TEXT REFERENCES procedures(procedure_id),
    name                TEXT NOT NULL,
    vessel_type         TEXT,
    baseline_radius_mm  REAL NOT NULL,
    baseline_length_mm  REAL NOT NULL,
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_vessels_patient ON vessels(patient_id);

CREATE TABLE IF NOT EXISTS lesions (
    lesion_id      TEXT PRIMARY KEY,
    vessel_id      TEXT NOT NULL REFERENCES vessels(vessel_id),
    location_frac  REAL,
    severity_pct   REAL NOT NULL,
    length_mm      REAL NOT NULL,
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_lesions_vessel ON lesions(vessel_id);

CREATE TABLE IF NOT EXISTS stents (
    stent_id          TEXT PRIMARY KEY,
    vessel_id         TEXT NOT NULL REFERENCES vessels(vessel_id),
    model_name        TEXT,
    location_frac     REAL,
    deployment_state  TEXT NOT NULL,
    effectiveness     REAL,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_stents_vessel ON stents(vessel_id);

CREATE TABLE IF NOT EXISTS monitoring_sessions (
    session_id             TEXT PRIMARY KEY,
    patient_id             TEXT NOT NULL REFERENCES patients(patient_id),
    procedure_id           TEXT REFERENCES procedures(procedure_id),
    vessel_id              TEXT REFERENCES vessels(vessel_id),
    simulation_session_id  TEXT,
    scenario_id            TEXT,
    status                 TEXT NOT NULL,
    started_at             TEXT,
    ended_at               TEXT,
    created_at             TEXT NOT NULL,
    updated_at             TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_monitoring_sessions_patient ON monitoring_sessions(patient_id);
CREATE INDEX IF NOT EXISTS idx_monitoring_sessions_simulation ON monitoring_sessions(simulation_session_id);

CREATE TABLE IF NOT EXISTS measurements (
    measurement_id  TEXT PRIMARY KEY,
    session_id      TEXT NOT NULL REFERENCES monitoring_sessions(session_id),
    recorded_at     TEXT NOT NULL,
    sim_time_s      REAL,
    pressure_mmhg   REAL,
    flow_ml_s       REAL,
    velocity_m_s    REAL,
    geometry_json   TEXT
);
CREATE INDEX IF NOT EXISTS idx_measurements_session ON measurements(session_id, recorded_at);

CREATE TABLE IF NOT EXISTS predictions (
    prediction_id  TEXT PRIMARY KEY,
    session_id     TEXT NOT NULL REFERENCES monitoring_sessions(session_id),
    recorded_at    TEXT NOT NULL,
    flow_state     TEXT NOT NULL,
    confidence     REAL NOT NULL,
    model_version  TEXT,
    disclaimer     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_predictions_session ON predictions(session_id, recorded_at);

CREATE TABLE IF NOT EXISTS events (
    event_id     TEXT PRIMARY KEY,
    session_id   TEXT NOT NULL REFERENCES monitoring_sessions(session_id),
    recorded_at  TEXT NOT NULL,
    event_type   TEXT NOT NULL,
    severity     TEXT NOT NULL,
    message      TEXT NOT NULL,
    resolved     INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_events_session ON events(session_id, recorded_at);
"""

# Core Phase 2I: `monitoring_sessions.vessel_id` is a new column on a
# table that may already exist on disk (`data/core/stentguard_core.sqlite3`)
# from before this change -- `CREATE TABLE IF NOT EXISTS` above only
# covers a fresh database, it does not retrofit an existing table.
# `ALTER TABLE ... ADD COLUMN`, guarded by `PRAGMA table_info` so it is
# safe to run on every `init_db` call (matching `_SCHEMA`'s own
# `IF NOT EXISTS` "safe to call repeatedly" character), is the smallest
# fix consistent with this module's explicit "no migration framework"
# scope.
_MONITORING_SESSIONS_MIGRATIONS: list[tuple[str, str]] = [
    ("vessel_id", "ALTER TABLE monitoring_sessions ADD COLUMN vessel_id TEXT REFERENCES vessels(vessel_id)"),
]


# Simulated progression (time-compressed, synthetic): optional per-stent
# schedule along which the stent's effectiveness declines during a
# monitoring session. Added the same guarded way, so an existing database
# gains the columns (all NULL -- "no progression") on the next start, and a
# fresh one gets them from the same statements.
_STENTS_MIGRATIONS: list[tuple[str, str]] = [
    ("progression_final_effectiveness", "ALTER TABLE stents ADD COLUMN progression_final_effectiveness REAL"),
    ("progression_duration_s", "ALTER TABLE stents ADD COLUMN progression_duration_s REAL"),
    ("progression_shape", "ALTER TABLE stents ADD COLUMN progression_shape TEXT"),
]


def _apply_table_migrations(
    connection: sqlite3.Connection, table: str, migrations: list[tuple[str, str]]
) -> None:
    existing_columns = {row["name"] for row in connection.execute(f"PRAGMA table_info({table})").fetchall()}
    for column_name, statement in migrations:
        if column_name not in existing_columns:
            connection.execute(statement)


def _apply_migrations(connection: sqlite3.Connection) -> None:
    _apply_table_migrations(connection, "monitoring_sessions", _MONITORING_SESSIONS_MIGRATIONS)
    _apply_table_migrations(connection, "stents", _STENTS_MIGRATIONS)
    connection.execute("CREATE INDEX IF NOT EXISTS idx_monitoring_sessions_vessel ON monitoring_sessions(vessel_id)")
    connection.commit()


def init_db(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """Open (creating the file/directory if needed) and schema-init a
    connection to `db_path`. Explicit-path, no-singleton entry point --
    every repository test uses this directly (typically with
    `Path(":memory:")`) rather than the process-wide singleton below,
    mirroring `scenario_registry.load_scenario_registry(scenarios_dir)`
    being the test-facing function and `get_scenario_registry()` the
    production-facing singleton wrapper around it."""
    if str(db_path) != ":memory:":
        db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript(_SCHEMA)
    connection.commit()
    _apply_migrations(connection)
    return connection


_connection_singleton: sqlite3.Connection | None = None


def get_connection() -> sqlite3.Connection:
    """Process-wide singleton, opened once and reused -- the same
    pattern `backend.app.services.inference.get_inference_service`/
    `scenario_registry.get_scenario_registry` already establish. Reads
    the module-global `DB_PATH` at call time (not a bound default),
    for the same reason `get_scenario_registry` re-reads `SCENARIOS_DIR`
    live: a test that points `DB_PATH` elsewhere before the first call
    must actually take effect."""
    global _connection_singleton
    if _connection_singleton is None:
        _connection_singleton = init_db(DB_PATH)
    return _connection_singleton


def reset_connection() -> None:
    """Test-only hook to close and clear the process-wide singleton
    between tests. Never called from production code."""
    global _connection_singleton
    if _connection_singleton is not None:
        _connection_singleton.close()
    _connection_singleton = None
