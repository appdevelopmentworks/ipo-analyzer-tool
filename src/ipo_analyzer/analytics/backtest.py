"""Backtest execution utilities."""

from __future__ import annotations

import json
import math
import statistics
import uuid
from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Optional

from ..database import get_connection


@dataclass
class BacktestRunResult:
    run_id: str
    horizon_days: int
    metrics: Dict[str, float]
    sample_size: int


class BacktestService:
    """Simple horizonリターンを用いたバックテスト集計。"""

    def __init__(self, db_path, *, base_price_type: str) -> None:
        self._db_path = db_path
        self._base_price_type = base_price_type

    def run(
        self,
        *,
        horizon_days: int,
        filters: Optional[Dict[str, str]] = None,
    ) -> BacktestRunResult:
        filters = filters or {}
        returns = self._load_returns(horizon_days=horizon_days, filters=filters)
        if not returns:
            metrics = {
                "avg_return": 0.0,
                "median_return": 0.0,
                "win_rate": 0.0,
                "max_drawdown": 0.0,
            }
            return BacktestRunResult(
                run_id="",
                horizon_days=horizon_days,
                metrics=metrics,
                sample_size=0,
            )

        avg_return = statistics.fmean(returns)
        median_return = statistics.median(returns)
        win_rate = sum(1 for r in returns if r > 0) / len(returns)
        max_drawdown = min(returns)

        metrics = {
            "avg_return": avg_return,
            "median_return": median_return,
            "win_rate": win_rate,
            "max_drawdown": max_drawdown,
        }

        run_id = uuid.uuid4().hex
        payload = {
            "horizon_days": horizon_days,
            "filters": filters,
            "metrics": metrics,
            "sample_size": len(returns),
        }

        with get_connection(self._db_path) as connection:
            connection.execute(
                "INSERT INTO backtests (run_id, policy, horizon_days, universe_filter_json, metrics_json) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    run_id,
                    "buy_open_hold",
                    horizon_days,
                    json.dumps(filters, ensure_ascii=False),
                    json.dumps(payload, ensure_ascii=False),
                ),
            )

        return BacktestRunResult(
            run_id=run_id,
            horizon_days=horizon_days,
            metrics=metrics,
            sample_size=len(returns),
        )

    # ------------------------------------------------------------------

    def _load_returns(
        self,
        *,
        horizon_days: int,
        filters: Dict[str, str],
    ) -> List[float]:
        sql = (
            """
            SELECT fs.feature_json
            FROM features_snapshot fs
            INNER JOIN (
                SELECT issue_id, MAX(asof_date) AS latest
                FROM features_snapshot
                GROUP BY issue_id
            ) latest ON fs.issue_id = latest.issue_id AND fs.asof_date = latest.latest
            INNER JOIN ipo_issue issue ON issue.id = fs.issue_id
            """
        )

        params: List[str] = []
        where_clauses: List[str] = []
        country = filters.get("country")
        if country:
            where_clauses.append("issue.country = ?")
            params.append(country)
        issue_id = filters.get("issue_id")
        if issue_id:
            where_clauses.append("issue.id = ?")
            try:
                params.append(int(issue_id))
            except (TypeError, ValueError):
                params.append(issue_id)
        ticker = filters.get("ticker")
        if ticker:
            where_clauses.append("issue.ticker = ?")
            params.append(ticker)
        if where_clauses:
            sql += " WHERE " + " AND ".join(where_clauses)

        returns: List[float] = []
        horizon_key = str(int(horizon_days))
        with get_connection(self._db_path, readonly=True) as connection:
            rows = connection.execute(sql, params).fetchall()

        for row in rows:
            try:
                data = json.loads(row["feature_json"])
            except (TypeError, json.JSONDecodeError):
                continue
            horizons = data.get("horizons", {})
            horizon_data = horizons.get(horizon_key)
            if not horizon_data:
                continue
            if not horizon_data.get("available"):
                continue
            value = horizon_data.get("return")
            if value is None:
                continue
            try:
                numeric_value = float(value)
            except (TypeError, ValueError):
                continue
            if math.isnan(numeric_value):
                continue
            try:
                returns.append(numeric_value)
            except (TypeError, ValueError):
                continue
        return returns
