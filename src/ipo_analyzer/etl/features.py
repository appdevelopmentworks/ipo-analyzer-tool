"""Feature generation for IPO issues."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import date, datetime
from typing import Dict, List, Optional

from ..database import get_connection


@dataclass
class HorizonSnapshot:
    horizon_days: int
    available: bool
    return_ratio: Optional[float]
    target_date: Optional[str]


@dataclass
class IssueFeature:
    issue_id: int
    country: str
    ipo_date: date
    gross_proceeds: Optional[float]
    or_ratio: Optional[float]
    lockup_term_days: Optional[int]
    gap: Optional[float]
    horizons: Dict[int, HorizonSnapshot]


@dataclass
class FeatureEngineResult:
    """Outcome summary for feature generation."""

    snapshots_written: int
    issues: List[IssueFeature]


class FeatureEngine:
    """Compute保有期間リターンとスナップショットJSONを `features_snapshot` に書き込む。"""

    def __init__(
        self,
        db_path,
        horizons: List[int],
        *,
        delayed_days: int,
        base_price_type: str,
    ) -> None:
        self._db_path = db_path
        self._horizons = sorted({int(h) for h in horizons})
        self._delayed_days = max(0, int(delayed_days))
        self._base_price_type = base_price_type

    def run(self, *, asof_date: Optional[date] = None) -> FeatureEngineResult:
        today = asof_date or date.today()
        issues = self._load_issues()
        payloads: List[tuple[int, Dict[int, HorizonSnapshot], dict]] = []
        issue_features: List[IssueFeature] = []

        for issue in issues:
            price_rows = self._load_prices(issue)
            horizons, snapshot_json = self._build_snapshot(issue, price_rows)
            if not horizons:
                continue
            payloads.append((issue["id"], horizons, snapshot_json))

            issue_features.append(
                IssueFeature(
                    issue_id=issue["id"],
                    country=issue["country"],
                    ipo_date=date.fromisoformat(issue["ipo_date"]),
                    gross_proceeds=issue["gross_proceeds"],
                    or_ratio=issue["or_ratio"],
                    lockup_term_days=issue["lockup_term_days"],
                    gap=issue["gap"],
                    horizons={h: horizons[h] for h in self._horizons if h in horizons},
                )
            )

        if not payloads:
            return FeatureEngineResult(snapshots_written=0, issues=issue_features)

        with get_connection(self._db_path) as connection:
            for issue_id, horizon_map, snapshot in payloads:
                record = {
                    "issue_id": issue_id,
                    "asof_date": today.isoformat(),
                    "feature_json": json.dumps(snapshot, ensure_ascii=False),
                }
                connection.execute(
                    "INSERT OR REPLACE INTO features_snapshot (issue_id, asof_date, feature_json) "
                    "VALUES (:issue_id, :asof_date, :feature_json)",
                    record,
                )

        return FeatureEngineResult(
            snapshots_written=len(payloads),
            issues=issue_features,
        )

    # ------------------------------------------------------------------
    # internal helpers

    def _load_issues(self) -> List[dict]:
        sql = (
            "SELECT id, country, ticker, ipo_date, gross_proceeds, or_ratio, "
            "lockup_term_days, gap FROM ipo_issue ORDER BY ipo_date ASC"
        )
        with get_connection(self._db_path, readonly=True) as connection:
            connection.row_factory = None
            cursor = connection.execute(sql)
            columns = [col[0] for col in cursor.description]
            rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
        return rows

    def _load_prices(self, issue: dict) -> List[dict]:
        ticker = (issue.get("ticker") or "").strip()
        if not ticker:
            return []
        sql = (
            "SELECT date, open, close, adj_close FROM prices "
            "WHERE country = ? AND ticker = ? ORDER BY date ASC"
        )
        with get_connection(self._db_path, readonly=True) as connection:
            rows = connection.execute(sql, (issue["country"], ticker)).fetchall()
        series: List[dict] = []
        for row in rows:
            date_value = row["date"]
            try:
                date_obj = date.fromisoformat(date_value)
            except (TypeError, ValueError):
                continue
            series.append(
                {
                    "date": date_obj,
                    "open": row["open"],
                    "close": row["close"],
                    "adj_close": row["adj_close"],
                }
            )
        return series

    def _build_snapshot(
        self,
        issue: dict,
        prices: List[dict],
    ) -> tuple[Dict[int, HorizonSnapshot], dict]:
        if not prices:
            return {}, {}

        base_idx, base_price = self._find_base_price(prices)
        if (
            base_idx is None
            or base_price is None
            or math.isnan(base_price)
            or base_price <= 0
        ):
            return {}, {}

        horizons: Dict[int, HorizonSnapshot] = {}
        horizons_payload: Dict[str, dict] = {}

        for horizon in self._horizons:
            target_idx = base_idx + self._delayed_days + horizon - 1
            if target_idx >= len(prices):
                snapshot = HorizonSnapshot(
                    horizon_days=horizon,
                    available=False,
                    return_ratio=None,
                    target_date=None,
                )
                horizons[horizon] = snapshot
                horizons_payload[str(horizon)] = {
                    "available": False,
                    "return": None,
                    "target_date": None,
                }
                continue

            target_row = prices[target_idx]
            adj_close = target_row.get("adj_close")
            close_price = target_row.get("close")
            if adj_close in (None, 0) or (isinstance(adj_close, float) and math.isnan(adj_close)):
                adj_close = close_price
            if adj_close in (None, 0) or (isinstance(adj_close, float) and math.isnan(adj_close)):
                snapshot = HorizonSnapshot(
                    horizon_days=horizon,
                    available=False,
                    return_ratio=None,
                    target_date=target_row["date"].isoformat(),
                )
                horizons[horizon] = snapshot
                horizons_payload[str(horizon)] = {
                    "available": False,
                    "return": None,
                    "target_date": snapshot.target_date,
                }
                continue
            try:
                adj_close = float(adj_close)
            except (TypeError, ValueError):
                snapshot = HorizonSnapshot(
                    horizon_days=horizon,
                    available=False,
                    return_ratio=None,
                    target_date=target_row["date"].isoformat(),
                )
                horizons[horizon] = snapshot
                horizons_payload[str(horizon)] = {
                    "available": False,
                    "return": None,
                    "target_date": snapshot.target_date,
                }
                continue
            horizon_return = adj_close / base_price - 1
            snapshot = HorizonSnapshot(
                horizon_days=horizon,
                available=True,
                return_ratio=horizon_return,
                target_date=target_row["date"].isoformat(),
            )
            horizons[horizon] = snapshot
            horizons_payload[str(horizon)] = {
                "available": True,
                "return": horizon_return,
                "target_date": snapshot.target_date,
            }

        first_row = prices[base_idx]
        snapshot_payload = {
            "base_price_type": self._base_price_type,
            "base_price": base_price,
            "base_date": first_row["date"].isoformat(),
            "delayed_days": self._delayed_days,
            "generated_at": datetime.utcnow().isoformat(timespec="seconds"),
            "horizons": horizons_payload,
        }

        return horizons, snapshot_payload

    @staticmethod
    def _find_base_price(prices: List[dict]) -> tuple[Optional[int], Optional[float]]:
        for idx, row in enumerate(prices):
            open_price = row.get("open")
            close_price = row.get("close")
            candidate = open_price
            if candidate in (None, 0) or (
                isinstance(candidate, float) and math.isnan(candidate)
            ):
                candidate = close_price
            if candidate in (None, 0) or (
                isinstance(candidate, float) and math.isnan(candidate)
            ):
                continue
            try:
                return idx, float(candidate)
            except (TypeError, ValueError):
                continue
        return None, None
