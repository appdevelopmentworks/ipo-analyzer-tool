"""Tests for price update caching behaviour."""

from __future__ import annotations

import datetime as dt

import pandas as pd
import pytest

from ipo_analyzer.etl.prices import PriceTarget, PriceUpdater
from ipo_analyzer.database import get_connection


def _raise_download(_target):
    raise RuntimeError("download blocked")


def test_price_updater_uses_cache_when_download_fails(temp_db_path, tmp_path, monkeypatch):
    cache_dir = tmp_path / "price-cache"
    updater = PriceUpdater(temp_db_path, cache_dir=cache_dir)

    ticker = "1234.T"
    ipo_date = dt.date(2024, 1, 15)
    with get_connection(temp_db_path) as connection:
        connection.execute(
            "INSERT INTO ipo_issue (country, name, ticker, ipo_date) VALUES (?, ?, ?, ?)",
            ("JP", "テスト銘柄", ticker, ipo_date.isoformat()),
        )

    target = PriceTarget("JP", ticker, ipo_date)
    df = pd.DataFrame(
        {
            "Open": [1000.0, 1010.0],
            "High": [1020.0, 1030.0],
            "Low": [990.0, 995.0],
            "Close": [1015.0, 1025.0],
            "Adj Close": [1010.0, 1020.0],
            "Volume": [100_000, 120_000],
        },
        index=pd.to_datetime(["2024-01-15", "2024-01-16"]),
    )
    updater._store_in_cache(target, df)

    monkeypatch.setattr(updater, "_download_prices", _raise_download)

    result = updater.update()

    assert result.rows == 2
    assert any("cached" in note for note in result.notes)

    with get_connection(temp_db_path, readonly=True) as connection:
        row = connection.execute(
            "SELECT COUNT(*) AS cnt FROM prices WHERE ticker = ?", (ticker,)
        ).fetchone()
        assert row["cnt"] == 2


def test_price_updater_appends_suffix_for_jp(monkeypatch, temp_db_path, tmp_path):
    cache_dir = tmp_path / "price-cache"
    updater = PriceUpdater(temp_db_path, cache_dir=cache_dir)

    ticker = "1234"
    ipo_date = dt.date(2024, 1, 10)
    with get_connection(temp_db_path) as connection:
        connection.execute(
            "INSERT INTO ipo_issue (country, name, ticker, ipo_date) VALUES (?, ?, ?, ?)",
            ("JP", "テスト", ticker, ipo_date.isoformat()),
        )

    calls: list[str] = []

    def fake_download(symbol, start, auto_adjust, progress):
        calls.append(symbol)
        if symbol.endswith(".T"):
            return pd.DataFrame(
                {
                    "Open": [1000.0],
                    "High": [1010.0],
                    "Low": [990.0],
                    "Close": [1005.0],
                    "Adj Close": [1002.0],
                    "Volume": [100000],
                },
                index=pd.to_datetime(["2024-01-10"]),
            )
        return pd.DataFrame()

    monkeypatch.setattr("ipo_analyzer.etl.prices.yf.download", fake_download)
    monkeypatch.setattr(PriceUpdater, "_store_in_cache", lambda *args, **kwargs: None)
    monkeypatch.setattr(PriceUpdater, "_persist_prices", lambda self, target, df: 1)

    result = updater.update()

    assert result.rows == 1
    assert any(symbol.endswith(".T") for symbol in calls)
