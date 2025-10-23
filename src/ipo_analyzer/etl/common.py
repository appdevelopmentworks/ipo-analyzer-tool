"""Shared dataclasses and helpers for ETL modules."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date
from typing import Iterable, List, Mapping, MutableMapping


@dataclass
class IPOIssueRecord:
    """Normalized IPO issue data."""

    country: str
    market: str | None
    ticker: str | None
    name: str
    ipo_date: date
    lead_mgr: str | None = None
    offer_price: float | None = None
    first_price: float | None = None
    price_range_low: float | None = None
    price_range_high: float | None = None
    gap: float | None = None
    shares_offered: int | None = None
    gross_proceeds: float | None = None
    implied_mktcap: float | None = None
    or_ratio: float | None = None
    lockup_term_days: int | None = None
    lockup_condition: str | None = None
    vc_ratio: float | None = None
    sector: str | None = None
    industry: str | None = None
    source_url: str | None = None
    raw_payload: MutableMapping[str, object] = field(default_factory=dict)

    def to_row(self) -> Mapping[str, object | None]:
        """Return a dict representation aligned with the database column names."""
        return {
            "country": self.country,
            "market": self.market,
            "ticker": self.ticker,
            "name": self.name,
            "ipo_date": self.ipo_date.isoformat(),
            "lead_mgr": self.lead_mgr,
            "mgr_list_json": self.raw_payload.get("mgr_list_json"),
            "price_range_low": self.price_range_low
            if self.price_range_low is not None
            else self.raw_payload.get("price_range_low"),
            "price_range_high": self.price_range_high
            if self.price_range_high is not None
            else self.raw_payload.get("price_range_high"),
            "offer_price": self.offer_price,
            "first_price": self.first_price,
            "gap": self.gap,
            "shares_offered": self.shares_offered,
            "gross_proceeds": self.gross_proceeds,
            "implied_mktcap": self.implied_mktcap,
            "or_ratio": self.or_ratio,
            "lockup_term_days": self.lockup_term_days,
            "lockup_condition": self.lockup_condition,
            "vc_ratio": self.vc_ratio,
            "sector": self.sector,
            "industry": self.industry,
            "revenue_yoy": self.raw_payload.get("revenue_yoy"),
            "profit_flag": self.raw_payload.get("profit_flag"),
            "source_url": self.source_url,
            "raw_html_hash": self.raw_payload.get("raw_html_hash"),
        }


@dataclass
class UpdateSummary:
    """Simple ETL run summary."""

    jp_issues: int = 0
    us_issues: int = 0
    price_updates: int = 0
    market_updates: int = 0
    calendar_updates: int = 0
    feature_snapshots: int = 0
    signal_updates: int = 0
    notes: List[str] = field(default_factory=list)

    def add_note(self, note: str) -> None:
        self.notes.append(note)
        logging.getLogger(__name__).debug("Summary note added: %s", note)

    def as_lines(self) -> Iterable[str]:
        yield f"JP issues processed: {self.jp_issues}"
        yield f"US issues processed: {self.us_issues}"
        yield f"Price rows updated: {self.price_updates}"
        yield f"Market rows updated: {self.market_updates}"
        yield f"Calendar rows updated: {self.calendar_updates}"
        yield f"Feature snapshots written: {self.feature_snapshots}"
        yield f"Signals updated: {self.signal_updates}"
        if self.notes:
            yield "Notes:"
            yield from (f"  - {note}" for note in self.notes)
