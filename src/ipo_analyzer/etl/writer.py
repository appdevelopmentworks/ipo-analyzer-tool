"""Persistence helpers for ETL results."""

from __future__ import annotations

from typing import Iterable

from ..database import get_connection
from .common import IPOIssueRecord


class IssueWriter:
    """Writes IPO issue records into SQLite."""

    def __init__(self, db_path) -> None:
        self._db_path = db_path

    def persist(self, records: Iterable[IPOIssueRecord]) -> int:
        rows = list(records)
        if not rows:
            return 0
        first_row = rows[0].to_row()
        columns = list(first_row.keys())
        placeholders = ", ".join(f":{key}" for key in columns)
        assignments = ", ".join(f"{key}=excluded.{key}" for key in columns if key not in {"country", "name", "ipo_date"})

        sql = (
            "INSERT INTO ipo_issue ("
            f"{', '.join(columns)}"
            ") VALUES ("
            f"{placeholders}"
            ") ON CONFLICT(country, name, ipo_date) DO UPDATE SET "
            f"{assignments}"
        )

        with get_connection(self._db_path) as connection:
            for row in rows:
                connection.execute(sql, row.to_row())
        return len(rows)
