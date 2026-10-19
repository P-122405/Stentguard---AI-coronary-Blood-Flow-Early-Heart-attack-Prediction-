"""Prints how many patients the local database holds: 0 when there is no database yet.

start.bat uses this to decide whether the demonstration patients need seeding. Read-only: it never
creates the database or a table."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.app.core.db import DB_PATH  # noqa: E402


def main() -> int:
    if not DB_PATH.exists():
        print(0)
        return 0
    connection = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    try:
        print(connection.execute("SELECT COUNT(*) FROM patients").fetchone()[0])
    except sqlite3.OperationalError:
        # The database exists but has no patients table yet.
        print(0)
    finally:
        connection.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
