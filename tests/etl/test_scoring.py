"""Rule scorer tests."""

from __future__ import annotations

import datetime as dt

from ipo_analyzer.database import get_connection
from ipo_analyzer.etl.features import FeatureEngine
from ipo_analyzer.etl.scoring import RuleScorer


def test_rule_scorer_writes_signals(temp_db_path):
    ipo_date = dt.date(2024, 1, 10)
    with get_connection(temp_db_path) as connection:
        connection.execute(
            "INSERT INTO ipo_issue (id, country, name, ticker, ipo_date, gross_proceeds, or_ratio, lockup_term_days, gap) "
            "VALUES (1, 'JP', 'テスト', '5678.T', ?, 4.0, 0.25, 180, 0.5)",
            (ipo_date.isoformat(),),
        )
        for offset in range(8):
            day = ipo_date + dt.timedelta(days=offset)
            price = 1000 + offset
            connection.execute(
                "INSERT INTO prices (country, ticker, date, open, adj_close, close, high, low, volume) "
                "VALUES ('JP', '5678.T', ?, ?, ?, ?, ?, ?, ?)",
                (
                    day.isoformat(),
                    price,
                    price,
                    price,
                    price,
                    price,
                    10_000 + offset,
                ),
            )
        connection.execute(
            "INSERT INTO market_factors (date, jp_index_ret_w, us_index_ret_w, vix, jp_realized_vol_20d) "
            "VALUES (?, 0.02, 0.01, 15.0, 18.0)",
            (ipo_date.isoformat(),),
        )

    engine = FeatureEngine(
        temp_db_path,
        [5],
        delayed_days=1,
        base_price_type="first_trade_open",
    )
    feature_result = engine.run(asof_date=dt.date(2024, 1, 20))

    scorer = RuleScorer(temp_db_path, base_price_type="first_trade_open")
    result = scorer.run(feature_result.issues, asof_date=dt.date(2024, 1, 20))

    assert result.rows == 1

    with get_connection(temp_db_path, readonly=True) as connection:
        row = connection.execute(
            "SELECT score_0_100, rank FROM signals WHERE issue_id = 1"
        ).fetchone()

    assert row is not None
    assert row["rank"] == 1
    assert row["score_0_100"] > 50
