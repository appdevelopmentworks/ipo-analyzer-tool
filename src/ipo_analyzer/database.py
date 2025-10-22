"""SQLite helpers for the IPO Analyzer."""

from __future__ import annotations

import pathlib
import sqlite3
from typing import Optional

SCHEMA_PATH_DEFAULT = pathlib.Path("db/schema.sql")


class DatabaseError(RuntimeError):
    """Raised when database initialization fails."""


def get_connection(db_path: pathlib.Path, *, readonly: bool = False) -> sqlite3.Connection:
    """Open a SQLite connection with foreign keys enabled."""
    if readonly:
        uri = f"file:{db_path}?mode=ro"
        connection = sqlite3.connect(uri, uri=True)
    else:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(db_path)

    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON;")
    return connection


def initialize_database(
    connection: sqlite3.Connection,
    schema_path: Optional[pathlib.Path] = None,
) -> None:
    """Execute the schema SQL against the provided connection."""
    target_schema = schema_path or SCHEMA_PATH_DEFAULT
    if not target_schema.exists():
        raise DatabaseError(f"Schema file not found: {target_schema}")

    sql = target_schema.read_text(encoding="utf-8")
    with connection:
        connection.executescript(sql)
        _ensure_column(connection, "ipo_issue", "gap", "REAL")


def ensure_database(
    db_path: pathlib.Path,
    schema_path: Optional[pathlib.Path] = None,
) -> sqlite3.Connection:
    """Ensure the SQLite database exists and is initialized, returning a connection."""
    connection = get_connection(db_path)
    initialize_database(connection, schema_path=schema_path)
    return connection


def _ensure_column(
    connection: sqlite3.Connection,
    table: str,
    column: str,
    definition: str,
) -> None:
    existing = {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}
    if column in existing:
        return
    connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
