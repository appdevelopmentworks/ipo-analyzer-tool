"""Calendar aggregation tests."""

from __future__ import annotations

import datetime as dt

from ipo_analyzer.database import get_connection
from ipo_analyzer.etl.calendar import CalendarAggregator


def test_calendar_aggregator_counts_same_day_and_week(temp_db_path):
    with get_connection(temp_db_path) as connection:
        connection.executemany(
            "INSERT INTO ipo_issue (country, name, ipo_date) VALUES (?, ?, ?)",
            [
                ("JP", "A", "2024-01-10"),
                ("JP", "B", "2024-01-10"),
                ("JP", "C", "2024-01-11"),
                ("US", "D", "2024-01-12"),
            ],
        )

    result = CalendarAggregator(temp_db_path).run()

    assert result.rows == 3  # JP-10th, JP-11th, US-12th

    with get_connection(temp_db_path, readonly=True) as connection:
        rows = connection.execute(
            "SELECT country, ipo_date, num_same_day, num_same_week FROM ipo_calendar"
        ).fetchall()

    calendar = { (row["country"], row["ipo_date"]): row for row in rows }

    assert calendar[("JP", "2024-01-10")]["num_same_day"] == 2
    # 10th and 11th fall in same ISO week
    assert calendar[("JP", "2024-01-10")]["num_same_week"] == 3
    assert calendar[("US", "2024-01-12")]["num_same_day"] == 1
