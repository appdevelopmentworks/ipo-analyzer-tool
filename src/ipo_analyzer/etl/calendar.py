"""Aggregation utilities for IPO calendar metrics."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date
from typing import Iterable, Tuple

from ..database import get_connection


@dataclass
class CalendarUpdateResult:
    """Outcome of a calendar aggregation run."""

    rows: int = 0


class CalendarAggregator:
    """Compute same日/同週カウントを `ipo_calendar` へ集計する。"""

    def __init__(self, db_path) -> None:
        self._db_path = db_path

    def run(self) -> CalendarUpdateResult:
        day_counter: Counter[Tuple[str, date]] = Counter()
        week_counter: Counter[Tuple[str, Tuple[int, int]]] = Counter()

        with get_connection(self._db_path, readonly=True) as connection:
            rows = list(connection.execute("SELECT country, ipo_date FROM ipo_issue"))

        if not rows:
            # テーブルを空にして終了。
            with get_connection(self._db_path) as connection:
                connection.execute("DELETE FROM ipo_calendar")
            return CalendarUpdateResult(rows=0)

        for row in rows:
            country = row["country"]
            ipo_date = row["ipo_date"]
            if not country or not ipo_date:
                continue
            try:
                ipo_day = date.fromisoformat(ipo_date)
            except ValueError:
                continue
            day_counter[(country, ipo_day)] += 1
            iso = ipo_day.isocalendar()
            week_counter[(country, (iso.year, iso.week))] += 1

        payload = []
        for (country, iso_date), day_count in day_counter.items():
            iso = iso_date.isocalendar()
            week_key = (country, (iso.year, iso.week))
            payload.append(
                {
                    "country": country,
                    "ipo_date": iso_date.isoformat(),
                    "num_same_day": day_count,
                    "num_same_week": week_counter.get(week_key, day_count),
                }
            )

        with get_connection(self._db_path) as connection:
            connection.execute("DELETE FROM ipo_calendar")
            connection.executemany(
                (
                    "INSERT INTO ipo_calendar (country, ipo_date, num_same_day, num_same_week) "
                    "VALUES (:country, :ipo_date, :num_same_day, :num_same_week)"
                ),
                payload,
            )

        return CalendarUpdateResult(rows=len(payload))
