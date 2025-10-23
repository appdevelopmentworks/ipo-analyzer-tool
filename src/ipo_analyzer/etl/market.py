"""Market factor loader using yfinance."""

from __future__ import annotations

import datetime as dt
import logging
import pathlib
from dataclasses import dataclass, field
from typing import Dict, List

import pandas as pd
import yfinance as yf

from ..database import get_connection

logger = logging.getLogger(__name__)


@dataclass
class MarketUpdateResult:
    rows: int = 0
    notes: List[str] = field(default_factory=list)

    def add_note(self, note: str) -> None:
        self.notes.append(note)


class MarketFactorsUpdater:
    """Fetches index/VIX data and stores derived metrics."""

    def __init__(
        self,
        db_path,
        jp_index: str,
        us_index: str,
        vix_symbol: str,
        *,
        cache_dir: pathlib.Path | None = None,
    ) -> None:
        self._db_path = db_path
        self._jp_index = jp_index
        self._us_index = us_index
        self._vix_symbol = vix_symbol
        self._cache_dir = cache_dir
        if self._cache_dir:
            self._cache_dir.mkdir(parents=True, exist_ok=True)

    def update(self, start_date: dt.date | None = None) -> MarketUpdateResult:
        result = MarketUpdateResult()
        start = self._determine_start_date(start_date)
        logger.info(
            "Updating market factors from %s for %s, %s, %s",
            start,
            self._jp_index,
            self._us_index,
            self._vix_symbol,
        )
        df = None
        try:
            data = self._download_market_data(start)
        except Exception as exc:  # pragma: no cover - network dependent
            cached = self._load_from_cache()
            if cached is None:
                result.add_note(f"Market data download failed: {exc}")
                logger.exception("Market data download failed")
                return result
            df = cached
            result.add_note("Market data download failed; used cached snapshot.")
            logger.warning("Using cached market factors due to download failure")

        if df is None:
            df = self._compute_metrics(data)
            if df.empty:
                cached = self._load_from_cache()
                if cached is not None:
                    result.add_note(
                        "Market data frame empty after processing; used cached snapshot."
                    )
                    logger.warning("Computed market data empty; falling back to cache")
                    df = cached
                else:
                    result.add_note("Market data frame empty after processing")
                    logger.warning("Market data frame empty after processing")
                    return result
            else:
                self._store_in_cache(df)

        rows_written = self._persist(df)
        result.rows += rows_written
        logger.debug("%s market rows written", rows_written)
        return result

    def _determine_start_date(self, start_date: dt.date | None) -> dt.date:
        if start_date:
            return start_date
        with get_connection(self._db_path) as connection:
            row = connection.execute(
                "SELECT MIN(date) AS min_date FROM market_factors"
            ).fetchone()
        if row and row["min_date"]:
            return dt.date.fromisoformat(row["min_date"])
        fallback = dt.date.today() - dt.timedelta(days=365 * 3)
        logger.debug("No existing market data found; using fallback start %s", fallback)
        return fallback

    def _download_market_data(self, start_date: dt.date) -> pd.DataFrame:
        tickers = [self._jp_index, self._us_index, self._vix_symbol]
        data = yf.download(
            tickers,
            start=start_date.isoformat(),
            auto_adjust=False,
            progress=False,
        )
        if isinstance(data.columns, pd.MultiIndex):
            data = data.swaplevel(axis=1)
        return data

    def _compute_metrics(self, data: pd.DataFrame) -> pd.DataFrame:
        closes: Dict[str, pd.Series] = {}
        for symbol in [self._jp_index, self._us_index]:
            column = self._get_close_column(data, symbol)
            closes[symbol] = column

        vix_series = self._get_close_column(data, self._vix_symbol)

        df = pd.DataFrame(index=next(iter(closes.values())).index)
        df["jp_index_ret_w"] = closes[self._jp_index].pct_change(periods=5, fill_method=None)
        df["us_index_ret_w"] = closes[self._us_index].pct_change(periods=5, fill_method=None)
        daily_ret = closes[self._jp_index].pct_change(fill_method=None)
        df["jp_realized_vol_20d"] = daily_ret.rolling(window=20).std() * (252 ** 0.5)
        df["vix"] = vix_series
        df = df.dropna(how="all")
        df.index = pd.to_datetime(df.index).date
        return df

    @staticmethod
    def _get_close_column(data: pd.DataFrame, symbol: str) -> pd.Series:
        if isinstance(data.columns, pd.MultiIndex):
            try:
                return data[(symbol, "Adj Close")]
            except KeyError:
                return data[(symbol, "Close")]
        adj_close = data.get("Adj Close")
        if isinstance(adj_close, pd.DataFrame) and symbol in adj_close.columns:
            return adj_close[symbol]
        close = data.get("Close")
        if isinstance(close, pd.DataFrame) and symbol in close.columns:
            return close[symbol]
        if symbol in data.columns:
            return data[symbol]
        raise KeyError(f"Close column not found for {symbol}")

    def _persist(self, df: pd.DataFrame) -> int:
        rows: List[dict] = []
        for idx, row in df.iterrows():
            rows.append(
                {
                    "date": idx.isoformat() if isinstance(idx, dt.date) else str(idx),
                    "jp_index_ret_w": float(row.get("jp_index_ret_w", 0.0)),
                    "us_index_ret_w": float(row.get("us_index_ret_w", 0.0)),
                    "vix": float(row.get("vix", 0.0)),
                    "jp_realized_vol_20d": float(row.get("jp_realized_vol_20d", 0.0)),
                }
            )
        if not rows:
            return 0

        sql = (
            "INSERT INTO market_factors (date, jp_index_ret_w, us_index_ret_w, vix, jp_realized_vol_20d) "
            "VALUES (:date, :jp_index_ret_w, :us_index_ret_w, :vix, :jp_realized_vol_20d) "
            "ON CONFLICT(date) DO UPDATE SET "
            "jp_index_ret_w=excluded.jp_index_ret_w, us_index_ret_w=excluded.us_index_ret_w, "
            "vix=excluded.vix, jp_realized_vol_20d=excluded.jp_realized_vol_20d"
        )
        with get_connection(self._db_path) as connection:
            connection.executemany(sql, rows)
        return len(rows)

    def _cache_path(self) -> pathlib.Path | None:
        if not self._cache_dir:
            return None
        parts = [self._jp_index, self._us_index, self._vix_symbol]
        safe = "_".join(part.replace("/", "_").replace("^", "") or "idx" for part in parts)
        return self._cache_dir / f"market_{safe}.csv"

    def _load_from_cache(self) -> pd.DataFrame | None:
        path = self._cache_path()
        if not path or not path.exists():
            return None
        try:
            df = pd.read_csv(path, index_col=0, parse_dates=True)
            if df.empty:
                return None
            df.index = pd.to_datetime(df.index).date
            return df
        except Exception:  # pragma: no cover - depends on local file state
            logger.exception("Failed to load cached market factors")
            return None

    def _store_in_cache(self, df: pd.DataFrame) -> None:
        path = self._cache_path()
        if not path:
            return
        try:
            temp = df.copy()
            temp.index.name = "date"
            temp.to_csv(path)
        except Exception:  # pragma: no cover - depends on filesystem state
            logger.exception("Failed to store cached market factors")
