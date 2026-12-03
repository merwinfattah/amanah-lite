"""SQLite connection helpers."""
import os
import sqlite3
from contextlib import closing
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "amanah.db"
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def get_connection(db_path=None) -> sqlite3.Connection:
    """Open a connection. Rows behave like dicts; foreign keys are enforced."""
    # Priority: explicit argument > AMANAH_DB_PATH environment variable > default data/amanah.db
    path = Path(db_path or os.getenv("AMANAH_DB_PATH") or DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path=None) -> None:
    """Create tables if they don't exist yet. Safe to call on every app start."""
    with closing(get_connection(db_path)) as conn:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        conn.commit()
