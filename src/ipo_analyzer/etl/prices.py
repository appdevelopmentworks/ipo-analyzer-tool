"""Price update utilities using yfinance."""

from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass, field
from typing import Iterable, List

import pandas as pd
import yfinance as yf

from ..database import get_connection

logger = logging.getLogger(__name__)


@dataclass
class PriceTarget:
    country: str
    ticker: str
    start_date: dt.date


@dataclass
class PriceUpdateResult:
    rows: int = 0
    notes: List[str] = field(default_factory=list)

    def add_note(self, note: str) -> None:
        self.notes.append(note)


class PriceUpdater:
    """Downloads and stores IPO price history."""

    def __init__(self, db_path) -> None:
        self._db_path = db_path

    def load_targets(self) -> List[PriceTarget]:
        sql = (
            "SELECT country, ticker, MIN(ipo_date) AS ipo_date "
            "FROM ipo_issue "
            "WHERE ticker IS NOT NULL AND ticker != '' "
            "GROUP BY country, ticker"
        )
        targets: List[PriceTarget] = []
        with get_connection(self._db_path) as connection:
            for row in connection.execute(sql):
                start_date = dt.date.fromisoformat(row["ipo_date"])
                targets.append(PriceTarget(row["country"], row["ticker"], start_date))
        return targets

    def update(self) -> PriceUpdateResult:
        result = PriceUpdateResult()
        targets = self.load_targets()
        if not targets:
            result.add_note("No tickers available for price update.")
            logger.info("No price targets found; skipping price download.")
            return result
        for target in targets:
            try:
                df = self._download_prices(target)
            except Exception as exc:  # pragma: no cover - network dependent
                result.add_note(f"Price download failed for {target.ticker}: {exc}")
                logger.exception("Price download failed for %s", target.ticker)
                continue
            rows_written = self._persist_prices(target, df)
            result.rows += rows_written
            logger.debug("%s rows written for %s", rows_written, target.ticker)
        return result

    def _download_prices(self, target: PriceTarget) -> pd.DataFrame:
        start = target.start_date.isoformat()
        data = yf.download(target.ticker, start=start, auto_adjust=False, progress=False)
        if data.empty:
            raise RuntimeError("Empty price dataset")
        return data

    def _persist_prices(self, target: PriceTarget, df: pd.DataFrame) -> int:
        df = df.reset_index()
        df["Date"] = pd.to_datetime(df["Date"]).dt.date

        rows: List[dict] = []
        for _, row in df.iterrows():
            rows.append(
                {
                    "country": target.country,
                    "ticker": target.ticker,
                    "date": row["Date"].isoformat(),
                    "adj_close": float(row.get("Adj Close", row["Close"])),
                    "close": float(row["Close"]),
                    "open": float(row["Open"]),
                    "high": float(row["High"]),
                    "low": float(row["Low"]),
                    "volume": int(row.get("Volume", 0)),
                }
            )

        if not rows:
            return 0

        sql = (
            "INSERT INTO prices (country, ticker, date, adj_close, close, open, high, low, volume) "
            "VALUES (:country, :ticker, :date, :adj_close, :close, :open, :high, :low, :volume) "
            "ON CONFLICT(country, ticker, date) DO UPDATE SET "
            "adj_close=excluded.adj_close, close=excluded.close, open=excluded.open, "
            "high=excluded.high, low=excluded.low, volume=excluded.volume"
        )

        with get_connection(self._db_path) as connection:
            connection.executemany(sql, rows)
        return len(rows)
