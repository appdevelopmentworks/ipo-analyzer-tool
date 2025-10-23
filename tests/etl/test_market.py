"""Tests for market factor caching behaviour."""

from __future__ import annotations

import datetime as dt

import pandas as pd

from ipo_analyzer.database import get_connection
from ipo_analyzer.etl.market import MarketFactorsUpdater


def _raise_market_download(_self, _start):
    raise RuntimeError("download blocked")


def test_market_updater_uses_cache_when_download_fails(temp_db_path, tmp_path, monkeypatch):
    cache_dir = tmp_path / "market-cache"
    updater = MarketFactorsUpdater(
        temp_db_path,
        jp_index="^N225",
        us_index="^IXIC",
        vix_symbol="^VIX",
        cache_dir=cache_dir,
    )

    index = pd.date_range("2024-01-15", periods=2, freq="D").date
    df = pd.DataFrame(
        {
            "jp_index_ret_w": [0.01, 0.015],
            "us_index_ret_w": [0.02, 0.005],
            "vix": [17.2, 16.8],
            "jp_realized_vol_20d": [18.5, 19.1],
        },
        index=index,
    )
    updater._store_in_cache(df)

    monkeypatch.setattr(
        MarketFactorsUpdater,
        "_download_market_data",
        _raise_market_download,
    )

    result = updater.update()

    assert result.rows == 2
    assert any("cached" in note for note in result.notes)

    with get_connection(temp_db_path, readonly=True) as connection:
        row = connection.execute("SELECT COUNT(*) AS cnt FROM market_factors").fetchone()
        assert row["cnt"] == 2
