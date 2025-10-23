"""Rule-based scoring for IPO issues."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Dict, Iterable, List, Optional

from ..database import get_connection
from .features import IssueFeature


@dataclass
class SignalUpdateResult:
    rows: int


class RuleScorer:
    """Applyルールベースのスコアを `signals` テーブルへ保存する。"""

    def __init__(self, db_path, *, base_price_type: str) -> None:
        self._db_path = db_path
        self._base_price_type = base_price_type
        self._market_rows = self._load_market_rows()

    def run(
        self,
        features: Iterable[IssueFeature],
        *,
        asof_date: Optional[date] = None,
    ) -> SignalUpdateResult:
        today = asof_date or date.today()
        horizon_scores: Dict[int, List[tuple[int, float]]] = {}
        for feature in features:
            score = self._score_issue(feature)
            if score is None:
                continue
            for horizon, horizon_snapshot in feature.horizons.items():
                if not horizon_snapshot.available:
                    continue
                horizon_scores.setdefault(horizon, []).append((feature.issue_id, score))

        if not horizon_scores:
            return SignalUpdateResult(rows=0)

        records: List[dict] = []
        for horizon, items in horizon_scores.items():
            ranked = sorted(items, key=lambda item: (-item[1], item[0]))
            for rank_idx, (issue_id, score) in enumerate(ranked, start=1):
                records.append(
                    {
                        "issue_id": issue_id,
                        "asof_date": today.isoformat(),
                        "horizon_days": horizon,
                        "base_price_type": self._base_price_type,
                        "score_0_100": round(score, 2),
                        "rank": rank_idx,
                    }
                )

        with get_connection(self._db_path) as connection:
            connection.execute(
                "DELETE FROM signals WHERE asof_date = ? AND base_price_type = ?",
                (today.isoformat(), self._base_price_type),
            )
            connection.executemany(
                (
                    "INSERT INTO signals (issue_id, asof_date, horizon_days, base_price_type, score_0_100, rank) "
                    "VALUES (:issue_id, :asof_date, :horizon_days, :base_price_type, :score_0_100, :rank)"
                ),
                records,
            )

        return SignalUpdateResult(rows=len(records))

    # ------------------------------------------------------------------
    # Scoring helpers

    def _score_issue(self, feature: IssueFeature) -> Optional[float]:
        score = 50.0

        or_ratio = feature.or_ratio
        if or_ratio is not None:
            if or_ratio <= 0.2:
                score += 12
            elif or_ratio <= 0.3:
                score += 8
            elif or_ratio >= 0.6:
                score -= 4

        gross = feature.gross_proceeds
        if gross is not None:
            score += self._gross_proceeds_adjustment(feature.country, gross)

        lockup_days = feature.lockup_term_days or 0
        if lockup_days >= 180:
            score += 5

        gap = feature.gap
        if gap is not None and gap > 0.6:
            score -= 5

        market_adj = self._market_adjustment(feature.country, feature.ipo_date)
        if market_adj is not None:
            score += market_adj

        return float(min(100.0, max(0.0, score)))

    @staticmethod
    def _gross_proceeds_adjustment(country: str, gross: float) -> float:
        if country.upper() == "JP":
            if gross <= 5:
                return 10.0
            if gross <= 15:
                return 6.0
            if gross >= 50:
                return -3.0
        else:
            if gross <= 200:
                return 10.0
            if gross <= 400:
                return 6.0
            if gross >= 1000:
                return -3.0
        return 0.0

    def _market_adjustment(self, country: str, ipo_date: date) -> Optional[float]:
        if not self._market_rows:
            return None
        target = None
        for row in self._market_rows:
            if row["date"] <= ipo_date:
                target = row
            else:
                break
        if target is None:
            return None
        if country.upper() == "JP":
            weekly = target.get("jp_index_ret_w")
        else:
            weekly = target.get("us_index_ret_w")
        if weekly is None:
            return None
        return 20 * weekly

    def _load_market_rows(self) -> List[dict]:
        sql = (
            "SELECT date, jp_index_ret_w, us_index_ret_w FROM market_factors ORDER BY date ASC"
        )
        with get_connection(self._db_path, readonly=True) as connection:
            rows = connection.execute(sql).fetchall()
        result: List[dict] = []
        for row in rows:
            try:
                market_date = date.fromisoformat(row["date"])
            except (TypeError, ValueError):
                continue
            result.append(
                {
                    "date": market_date,
                    "jp_index_ret_w": row["jp_index_ret_w"],
                    "us_index_ret_w": row["us_index_ret_w"],
                }
            )
        return result
