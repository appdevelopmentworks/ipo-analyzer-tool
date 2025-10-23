"""Feature engine tests."""

from __future__ import annotations

import datetime as dt

from ipo_analyzer.database import get_connection
from ipo_analyzer.etl.features import FeatureEngine


def test_feature_engine_generates_horizon_returns(temp_db_path):
    ipo_date = dt.date(2024, 1, 10)
    with get_connection(temp_db_path) as connection:
        connection.execute(
            "INSERT INTO ipo_issue (id, country, name, ticker, ipo_date, gross_proceeds, or_ratio, lockup_term_days, gap) "
            "VALUES (1, 'JP', 'テスト', '1234.T', ?, 4.0, 0.25, 180, 0.2)",
            (ipo_date.isoformat(),),
        )
        for offset in range(8):
            day = ipo_date + dt.timedelta(days=offset)
            connection.execute(
                "INSERT INTO prices (country, ticker, date, open, adj_close, close, high, low, volume) "
                "VALUES ('JP', '1234.T', ?, ?, ?, ?, ?, ?, ?)",
                (
                    day.isoformat(),
                    1000 + offset,
                    1000 + offset,
                    1000 + offset,
                    1000 + offset,
                    1000 + offset,
                    10_000 + offset,
                ),
            )

    engine = FeatureEngine(
        temp_db_path,
        [5],
        delayed_days=2,
        base_price_type="first_trade_open",
    )
    result = engine.run(asof_date=dt.date(2024, 1, 31))

    assert result.snapshots_written == 1
    issue_feature = result.issues[0]
    horizon = issue_feature.horizons[5]
    assert horizon.available is True
    assert horizon.return_ratio is not None

    with get_connection(temp_db_path, readonly=True) as connection:
        row = connection.execute(
            "SELECT feature_json FROM features_snapshot WHERE issue_id = 1"
        ).fetchone()

    assert row is not None
    assert '"5"' in row["feature_json"]
