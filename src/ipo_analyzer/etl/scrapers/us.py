"""Implementation outline for the US IPO scraper."""

from __future__ import annotations

from typing import Iterable, List, Optional
import logging

from selectolax.parser import HTMLParser

from ..common import IPOIssueRecord
from ..parse_utils import (
    clean_text,
    parse_date,
    parse_float,
    parse_int,
    parse_shares_from_millions,
    percentage_to_ratio,
)
from .base import BaseIssueScraper

_COLUMN_MAP = {
    "company": "name",
    "name": "name",
    "symbol": "ticker",
    "ticker": "ticker",
    "symbolproposed": "ticker",
    "exchange": "market",
    "market": "market",
    "ipo date": "ipo_date",
    "expectedtotrade": "ipo_date",
    "offer price": "offer_price",
    "price": "offer_price",
    "pricelow": "price_range_low",
    "pricehigh": "price_range_high",
    "first trade": "first_price",
    "shares": "shares_offered",
    "shares offered": "shares_offered",
    "shares(millions)": "shares_offered",
    "sharesmillions": "shares_offered",
    "deal size": "gross_proceeds",
    "gross proceeds": "gross_proceeds",
    "est.$volume": "gross_proceeds",
    "lead managers": "lead_mgr",
    "underwriter": "lead_mgr",
    "sector": "sector",
    "industry": "industry",
    "offering ratio": "or_ratio",
    "or": "or_ratio",
}


def _normalize_header(value: str) -> str:
    return clean_text(value).replace(" ", "").replace("/", "").lower()


NORMALIZED_COLUMN_MAP = { _normalize_header(key): val for key, val in _COLUMN_MAP.items() }


class USIssueScraper(BaseIssueScraper):
    """Scrapes IPO issue information from US sources."""

    country = "US"

    logger = logging.getLogger(__name__)

    def __init__(self, *, start_year: int, base_url: str, http_client) -> None:
        super().__init__(start_year=start_year, http_client=http_client)
        self.base_url = base_url

    def fetch(self) -> Iterable[IPOIssueRecord]:
        if not self.http or not self.base_url:
            return []

        try:
            response = self.http.get(self.base_url)
        except Exception as exc:  # pragma: no cover - network dependent
            self.logger.warning("Failed to fetch US IPO calendar: %s", exc)
            return []

        tree = HTMLParser(response.text)
        tables = tree.css("table")
        if not tables:
            self.logger.debug("No table found on %s", self.base_url)
            return []

        records: List[IPOIssueRecord] = []
        for table in tables:
            headers, header_labels = self._extract_headers(table)
            if not headers:
                continue
            self.logger.info("US headers detected: %s", header_labels)
            for row in self._iter_data_rows(table):
                values = [cell.text(separator=" ") for cell in row.css("td")]
                if not values:
                    continue
                record = self._build_record(headers, values)
                if record:
                    records.append(record)
        self.logger.info("Collected %s US issues", len(records))
        return records

    def _extract_headers(self, table) -> tuple[List[Optional[str]], List[str]]:
        header_nodes = table.css("thead tr th")
        if not header_nodes:
            first_row = table.css_first("tr")
            if first_row:
                header_nodes = first_row.css("th")
        if not header_nodes:
            return [], []
        header_labels = [clean_text(node.text(separator=" ")) for node in header_nodes]
        headers = [self._map_header(label) for label in header_labels]
        return headers, header_labels

    @staticmethod
    def _iter_data_rows(table):
        tbody_rows = table.css("tbody tr")
        if tbody_rows:
            data_rows = [row for row in tbody_rows if row.css("td")]
            if data_rows:
                return data_rows
        return [row for row in table.css("tr") if row.css("td")]

    def _map_header(self, header: Optional[str]) -> Optional[str]:
        if header is None:
            return None
        normalized = _normalize_header(header)
        return NORMALIZED_COLUMN_MAP.get(normalized)

    def _build_record(
        self,
        headers: List[Optional[str]],
        values: List[str],
    ) -> Optional[IPOIssueRecord]:
        data: dict[str, str] = {}
        for header, value in zip(headers, values):
            if header:
                data[header] = clean_text(value)

        name = data.get("name")
        ipo_day = parse_date(data.get("ipo_date"))
        if not name or not ipo_day:
            return None

        shares_value = data.get("shares_offered")
        shares = parse_shares_from_millions(shares_value)
        if shares is None:
            shares = parse_int(shares_value)

        price_low = parse_float(data.get("price_range_low"))
        price_high = parse_float(data.get("price_range_high"))

        return IPOIssueRecord(
            country=self.country,
            market=data.get("market"),
            ticker=data.get("ticker"),
            name=name,
            ipo_date=ipo_day,
            lead_mgr=data.get("lead_mgr"),
            offer_price=parse_float(data.get("offer_price")),
            first_price=parse_float(data.get("first_price")),
            price_range_low=price_low,
            price_range_high=price_high,
            shares_offered=shares,
            gross_proceeds=parse_float(data.get("gross_proceeds")),
            implied_mktcap=None,
            or_ratio=percentage_to_ratio(data.get("or_ratio")),
            sector=data.get("sector"),
            industry=data.get("industry"),
            source_url=self.base_url,
            raw_payload={
                **data,
                "price_range_low": price_low,
                "price_range_high": price_high,
            },
        )
