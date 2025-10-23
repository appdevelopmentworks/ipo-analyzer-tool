"""Price update utilities using yfinance."""

from __future__ import annotations

import datetime as dt
import logging
import pathlib
from dataclasses import dataclass, field
from typing import List
import numbers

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

    def __init__(self, db_path, cache_dir: pathlib.Path | None = None) -> None:
        self._db_path = db_path
        self._cache_dir = cache_dir
        if self._cache_dir:
            self._cache_dir.mkdir(parents=True, exist_ok=True)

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
            cache_used = False
            try:
                df = self._download_prices(target)
            except Exception as exc:  # pragma: no cover - network dependent
                cached = self._load_from_cache(target)
                if cached is None:
                    result.add_note(f"Price download failed for {target.ticker}: {exc}")
                    logger.exception("Price download failed for %s", target.ticker)
                    continue
                df = cached
                cache_used = True
                result.add_note(
                    f"Price download failed for {target.ticker}; used cached snapshot."
                )
                logger.warning(
                    "Using cached prices for %s due to download failure", target.ticker
                )
            if not cache_used:
                self._store_in_cache(target, df)
            rows_written = self._persist_prices(target, df)
            result.rows += rows_written
            logger.debug("%s rows written for %s", rows_written, target.ticker)
        return result

    def _download_prices(self, target: PriceTarget) -> pd.DataFrame:
        start = target.start_date.isoformat()
        attempts = []
        for symbol in self._candidate_symbols(target):
            try:
                data = yf.download(
                    symbol,
                    start=start,
                    auto_adjust=False,
                    progress=False,
                )
            except Exception as exc:  # pragma: no cover - network dependent
                attempts.append(f"{symbol} ({exc})")
                continue
            if not data.empty:
                if symbol != target.ticker:
                    logger.info(
                        "Price download for %s succeeded using symbol %s",
                        target.ticker,
                        symbol,
                    )
                return data
            attempts.append(f"{symbol} (empty)")
        raise RuntimeError(
            "Empty price dataset"
            + (f"; tried: {', '.join(attempts)}" if attempts else "")
        )

    def _candidate_symbols(self, target: PriceTarget) -> List[str]:
        ticker = (target.ticker or "").strip()
        symbols: List[str] = []

        if not ticker:
            return symbols

        if target.country.upper() == "JP":
            base = ticker.replace(".T", "").replace(".JP", "")
            symbols.extend([f"{base}.T", f"{base}.JP"])
        elif target.country.upper() == "US":
            symbols.append(ticker.upper())
        symbols.append(ticker)

        unique: List[str] = []
        seen: set[str] = set()
        for symbol in symbols:
            normalized = symbol.strip()
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)
            unique.append(normalized)
        return unique

    def _cache_path(self, target: PriceTarget) -> pathlib.Path | None:
        if not self._cache_dir:
            return None
        safe_ticker = target.ticker.replace("/", "_").replace("\\", "_")
        return self._cache_dir / f"{target.country}_{safe_ticker}.csv"

    def _load_from_cache(self, target: PriceTarget) -> pd.DataFrame | None:
        path = self._cache_path(target)
        if not path or not path.exists():
            return None
        try:
            df = pd.read_csv(path, index_col=0, parse_dates=True)
            if df.empty:
                return None
            if not df.index.name:
                df.index.name = "Date"
            return df
        except Exception:  # pragma: no cover - depends on local file state
            logger.exception("Failed to load cached prices for %s", target.ticker)
            return None

    def _store_in_cache(self, target: PriceTarget, df: pd.DataFrame) -> None:
        path = self._cache_path(target)
        if not path:
            return
        try:
            if not df.index.name:
                df = df.copy()
                df.index.name = "Date"
            df.to_csv(path)
        except Exception:  # pragma: no cover - depends on filesystem state
            logger.exception("Failed to store cached prices for %s", target.ticker)

    def _persist_prices(self, target: PriceTarget, df: pd.DataFrame) -> int:
        df = df.reset_index()
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = [
                "_".join([part for part in col if part]).strip("_") or "value"
                for col in df.columns
            ]
        base_columns = ["Adj Close", "Close", "Open", "High", "Low", "Volume"]
        normalized_columns = {col.lower(): col for col in df.columns}
        for base in base_columns:
            if base in df.columns:
                continue
            matches = [
                col
                for col in df.columns
                if col.lower().startswith(base.lower())
            ]
            if matches:
                df[base] = df[matches[0]]
        date_column = next((col for col in df.columns if "date" in str(col).lower()), df.columns[0])
        df["Date"] = pd.to_datetime(df[date_column]).dt.date

        rows: List[dict] = []
        for _, row in df.iterrows():
            close_value = row.get("Close")
            if pd.isna(close_value):
                continue
            open_value = row.get("Open")
            high_value = row.get("High")
            low_value = row.get("Low")
            adj_close_value = row.get("Adj Close", close_value)
            volume_value = row.get("Volume", 0)

            if pd.isna(open_value) or (isinstance(open_value, numbers.Real) and open_value == 0):
                open_value = close_value
            if pd.isna(high_value) or (isinstance(high_value, numbers.Real) and high_value == 0):
                high_value = close_value
            if pd.isna(low_value) or (isinstance(low_value, numbers.Real) and low_value == 0):
                low_value = close_value
            if pd.isna(adj_close_value) or (
                isinstance(adj_close_value, numbers.Real) and adj_close_value == 0
            ):
                adj_close_value = close_value
            if pd.isna(volume_value):
                volume_value = 0

            rows.append(
                {
                    "country": target.country,
                    "ticker": target.ticker,
                    "date": row["Date"].isoformat(),
                    "adj_close": float(adj_close_value),
                    "close": float(close_value),
                    "open": float(open_value),
                    "high": float(high_value),
                    "low": float(low_value),
                    "volume": int(volume_value),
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
