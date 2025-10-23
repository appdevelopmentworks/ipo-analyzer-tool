"""Backtest service tests."""

from __future__ import annotations

import datetime as dt
import json

from ipo_analyzer.analytics import BacktestService
from ipo_analyzer.database import get_connection
from ipo_analyzer.etl.features import FeatureEngine


def test_backtest_service_persists_metrics(temp_db_path):
    ipo_date = dt.date(2024, 1, 10)
    with get_connection(temp_db_path) as connection:
        connection.execute(
            "INSERT INTO ipo_issue (id, country, name, ticker, ipo_date, gross_proceeds, or_ratio, lockup_term_days, gap) "
            "VALUES (1, 'US', 'TestCo', 'TEST', ?, 150.0, 0.3, 90, 0.1)",
            (ipo_date.isoformat(),),
        )
        for offset in range(7):
            day = ipo_date + dt.timedelta(days=offset)
            price = 20 + offset
            connection.execute(
                "INSERT INTO prices (country, ticker, date, open, adj_close, close, high, low, volume) "
                "VALUES ('US', 'TEST', ?, ?, ?, ?, ?, ?, ?)",
                (
                    day.isoformat(),
                    price,
                    price,
                    price,
                    price,
                    price,
                    5_000 + offset,
                ),
            )

    engine = FeatureEngine(
        temp_db_path,
        [5],
        delayed_days=1,
        base_price_type="first_trade_open",
    )
    engine.run(asof_date=dt.date(2024, 1, 25))

    service = BacktestService(temp_db_path, base_price_type="first_trade_open")
    result = service.run(horizon_days=5)

    assert result.sample_size == 1
    assert result.metrics["avg_return"] != 0

    with get_connection(temp_db_path, readonly=True) as connection:
        row = connection.execute("SELECT metrics_json FROM backtests").fetchone()

    assert row is not None
    data = json.loads(row["metrics_json"])
    assert data["sample_size"] == 1
