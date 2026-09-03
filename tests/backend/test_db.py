"""Tests for backend/app/core/db.py (Core Phase 1: SQLite connection/
schema lifecycle).
"""
from __future__ import annotations

from pathlib import Path

import pytest

import backend.app.core.db as db_module
from backend.app.core.db import get_connection, init_db, reset_connection


@pytest.fixture(autouse=True)
def _clear_connection():
    reset_connection()
    yield
    reset_connection()


def test_init_db_creates_every_expected_table():
    conn = init_db(Path(":memory:"))
    tables = {
        row["name"]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    }
    assert {
        "patients",
        "procedures",
        "vessels",
        "lesions",
        "stents",
        "monitoring_sessions",
        "measurements",
        "predictions",
        "events",
    } <= tables


def test_init_db_is_safe_to_call_twice_on_the_same_file(tmp_path):
    db_path = tmp_path / "test.sqlite3"
    init_db(db_path).close()
    conn = init_db(db_path)  # must not raise on already-existing tables
    assert conn.execute("SELECT 1").fetchone()[0] == 1


def test_init_db_enables_foreign_keys():
    conn = init_db(Path(":memory:"))
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_init_db_row_factory_supports_key_access():
    conn = init_db(Path(":memory:"))
    conn.execute(
        "INSERT INTO patients (patient_id, label, created_at, updated_at) VALUES ('p1', 'Demo', 't', 't')"
    )
    row = conn.execute("SELECT * FROM patients WHERE patient_id = 'p1'").fetchone()
    assert row["label"] == "Demo"


def test_get_connection_returns_the_same_singleton(monkeypatch):
    monkeypatch.setattr(db_module, "DB_PATH", Path(":memory:"))
    first = get_connection()
    second = get_connection()
    assert first is second


def test_reset_connection_forces_a_fresh_connection(monkeypatch):
    monkeypatch.setattr(db_module, "DB_PATH", Path(":memory:"))
    first = get_connection()
    reset_connection()
    second = get_connection()
    assert first is not second


def test_get_connection_creates_the_db_file_on_disk(tmp_path, monkeypatch):
    db_path = tmp_path / "nested" / "core.sqlite3"
    monkeypatch.setattr(db_module, "DB_PATH", db_path)
    get_connection()
    assert db_path.exists()
