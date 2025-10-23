"""Implementation for the Japan IPO scraper."""

from __future__ import annotations

from datetime import date
import logging
import re
from typing import Dict, Iterable, List, Optional, Tuple

from selectolax.parser import HTMLParser

from ..common import IPOIssueRecord
from ..http import HttpResponseMeta
from ..parse_utils import (
    clean_text,
    parse_date,
    parse_float,
    parse_int,
    percentage_to_ratio,
    yen_to_billion,
)
from .base import BaseIssueScraper

_COLUMN_MAP = {
    "銘柄名": "name",
    "会社名": "name",
    "市場": "market",
    "上場市場": "market",
    "上場市場名": "market",
    "上場日": "ipo_date",
    "公開価格": "offer_price",
    "公募価格": "offer_price",
    "公募価格(円)": "offer_price",
    "初値": "first_price",
    "初値上昇率": "gap",
    "主幹事": "lead_mgr",
    "幹事証券": "lead_mgr",
    "想定時価総額": "implied_mktcap",
    "想定時価総額(億円)": "implied_mktcap",
    "想定価格": "price_range_low",
    "想定価格(円)": "price_range_low",
    "仮条件": "price_range_band",
    "吸収金額": "gross_proceeds",
    "吸収金額(億円)": "gross_proceeds",
    "ＯＲ": "or_ratio",
    "OR": "or_ratio",
    "ロックアップ": "lockup",
    "売出株数": "shares_offered",
    "公募株数": "shares_offered",
    "公募株数(売出株数)": "shares_offered",
    "公開株数": "shares_offered",
    "当たり本数": "shares_offered",
    "業種": "sector",
    "事業内容": "industry",
}


def _normalize_header(value: str) -> str:
    return clean_text(value).replace(" ", "").replace("/", "").lower()


NORMALIZED_COLUMN_MAP = {
    _normalize_header(key): val for key, val in _COLUMN_MAP.items()
}


class JPIssueScraper(BaseIssueScraper):
    """Scrapes IPO issue information from Japanese sources."""

    country = "JP"

    logger = logging.getLogger(__name__)

    def __init__(self, *, start_year: int, base_url: str, http_client) -> None:
        super().__init__(start_year=start_year, http_client=http_client)
        self.base_url = base_url

    def fetch(self) -> Iterable[IPOIssueRecord]:
        if not self.http or not self.base_url or "<" in self.base_url:
            return []

        current_year = date.today().year
        records: List[IPOIssueRecord] = []
        for year in range(self.start_year, current_year + 1):
            url = self._format_year_url(year)
            try:
                response = self.http.get(url)
            except Exception as exc:  # pragma: no cover - network dependent
                self.logger.warning("Failed to fetch JP IPO list for %s: %s", year, exc)
                continue

            encoding = getattr(response, "apparent_encoding", None) or response.encoding or "utf-8"
            text = response.content.decode(encoding, errors="ignore")
            listing_meta: HttpResponseMeta | None = getattr(
                response, "ipoclient_meta", None
            )
            tree = HTMLParser(text)
            tables = tree.css("table")
            if not tables:
                self.logger.debug("No table found on %s", url)
                continue

            idx = 0
            while idx < len(tables):
                name_table = tables[idx]
                name_headers = self._get_table_headers(name_table)
                if not name_headers or not self._is_name_table(name_headers):
                    idx += 1
                    continue

                names = self._extract_name_entries(name_table)
                detail_idx = idx + 1
                if detail_idx >= len(tables):
                    break

                detail_table = tables[detail_idx]
                detail_headers, detail_labels = self._extract_headers(detail_table)
                if not detail_headers:
                    idx += 1
                    continue

                self.logger.info(
                    "JP detail headers detected (%s): %s", year, detail_labels
                )

                detail_rows = self._iter_data_rows(detail_table)
                mapped_rows: List[Dict[str, str]] = []
                raw_rows: List[Dict[str, str]] = []
                for row in detail_rows:
                    values = [cell.text(separator=" ") for cell in row.css("td")]
                    mapped, raw = self._map_detail_row(detail_headers, detail_labels, values)
                    mapped_rows.append(mapped)
                    raw_rows.append(raw)

                for pos, name_entry in enumerate(names):
                    detail_entry = mapped_rows[pos] if pos < len(mapped_rows) else {}
                    raw_entry = raw_rows[pos] if pos < len(raw_rows) else {}
                    record = self._build_record(
                        year,
                        name_entry,
                        detail_entry,
                        raw_entry,
                        source_url=url,
                        listing_meta=listing_meta,
                    )
                    if record:
                        records.append(record)

                idx = detail_idx + 1

        self.logger.info("Collected %s JP issues", len(records))
        return records

    def _get_table_headers(self, table) -> List[str]:
        header_nodes = table.css("thead tr th")
        if not header_nodes:
            first_row = table.css_first("tr")
            if first_row:
                header_nodes = first_row.css("th")
        return [node.text(separator=" ").strip() for node in header_nodes] if header_nodes else []

    @staticmethod
    def _is_name_table(headers: List[str]) -> bool:
        return any("企業名" in header for header in headers)

    def _extract_name_entries(self, table) -> List[Dict[str, Optional[str]]]:
        entries: List[Dict[str, Optional[str]]] = []
        for row in self._iter_data_rows(table):
            cells = row.css("td")
            if not cells:
                continue
            text = cells[0].text(separator=" ").strip()
            if not text:
                continue
            entries.append(self._parse_name_cell(text))
        return entries

    def _extract_headers(self, table) -> Tuple[List[Optional[str]], List[str]]:
        header_nodes = table.css("thead tr th")
        header_labels: List[str] = []
        if not header_nodes:
            first_row = table.css_first("tr")
            if first_row:
                header_nodes = first_row.css("th")
        if not header_nodes:
            return [], []
        header_labels = [clean_text(node.text(separator=" ")) for node in header_nodes]
        mapped = [self._map_header(label) for label in header_labels]
        return mapped, header_labels

    def _iter_data_rows(self, table):
        tbody_rows = table.css("tbody tr")
        if tbody_rows:
            data_rows = [row for row in tbody_rows if row.css("td")]
            if data_rows:
                return data_rows
        rows = table.css("tr")
        return [row for row in rows if row.css("td")]

    def _map_detail_row(
        self,
        headers: List[Optional[str]],
        header_labels: List[str],
        values: List[str],
    ) -> tuple[Dict[str, str], Dict[str, str]]:
        mapped: Dict[str, str] = {}
        raw: Dict[str, str] = {}
        for idx, value in enumerate(values):
            text = clean_text(value)
            label = header_labels[idx] if idx < len(header_labels) else f"col_{idx}"
            raw[label] = text
            if idx < len(headers):
                key = headers[idx]
                if key:
                    mapped[key] = text
        return mapped, raw

    def _build_record(
        self,
        year: int,
        name_entry: Dict[str, Optional[str]],
        detail_entry: Dict[str, str],
        detail_raw: Dict[str, str],
        *,
        source_url: str,
        listing_meta: HttpResponseMeta | None,
    ) -> Optional[IPOIssueRecord]:
        name = name_entry.get("name")
        if not name:
            return None

        ipo_date_value = self._parse_listing_date(detail_entry.get("ipo_date"), year)
        if not ipo_date_value:
            return None

        price_low = parse_float(detail_entry.get("price_range_low"))
        price_band_low, price_band_high = self._parse_price_band(
            detail_entry.get("price_range_band")
        )
        if price_band_low is not None:
            price_low = price_low or price_band_low

        gap_ratio = percentage_to_ratio(detail_entry.get("gap"))

        raw_payload: Dict[str, object] = {**detail_entry, **detail_raw, **name_entry}
        if price_low is not None:
            raw_payload["price_range_low_value"] = price_low
            raw_payload.setdefault("price_range_low", price_low)
        if price_band_high is not None:
            raw_payload["price_range_high_value"] = price_band_high
            raw_payload.setdefault("price_range_high", price_band_high)
        if gap_ratio is not None:
            raw_payload["gap_ratio"] = gap_ratio

        raw_html_hash: str | None = None
        if listing_meta:
            raw_html_hash = listing_meta.content_hash
            raw_payload["listing_html_hash"] = listing_meta.content_hash
            raw_payload["listing_source"] = (
                "offline" if listing_meta.from_offline else "network"
            )
            if listing_meta.snapshot_path:
                raw_payload["listing_snapshot_path"] = str(listing_meta.snapshot_path)
        if raw_html_hash:
            raw_payload["raw_html_hash"] = raw_html_hash

        return IPOIssueRecord(
            country=self.country,
            market=detail_entry.get("market"),
            ticker=name_entry.get("ticker"),
            name=name,
            ipo_date=ipo_date_value,
            lead_mgr=detail_entry.get("lead_mgr"),
            offer_price=parse_float(detail_entry.get("offer_price")),
            first_price=parse_float(detail_entry.get("first_price")),
            price_range_low=price_low,
            price_range_high=price_band_high,
            gap=gap_ratio,
            shares_offered=parse_int(detail_entry.get("shares_offered")),
            gross_proceeds=yen_to_billion(detail_entry.get("gross_proceeds")),
            implied_mktcap=yen_to_billion(detail_entry.get("implied_mktcap")),
            or_ratio=percentage_to_ratio(detail_entry.get("or_ratio")),
            lockup_term_days=self._parse_lockup_days(detail_entry.get("lockup")),
            lockup_condition=detail_entry.get("lockup"),
            sector=detail_entry.get("sector"),
            source_url=source_url,
            raw_payload=raw_payload,
        )

    def _format_year_url(self, year: int) -> str:
        try:
            return self.base_url.format(year=year)
        except KeyError:
            return f"{self.base_url.rstrip('/')}/{year}"

    def _map_header(self, header: Optional[str]) -> Optional[str]:
        if header is None:
            return None
        normalized = _normalize_header(header)
        return NORMALIZED_COLUMN_MAP.get(normalized)

    @staticmethod
    def _parse_lockup_days(value: Optional[str]) -> Optional[int]:
        if not value:
            return None
        for token in value.split():
            number = parse_int(token)
            if number:
                return number
        return None

    @staticmethod
    def _parse_name_cell(text: str) -> Dict[str, Optional[str]]:
        cleaned = clean_text(text)
        ticker = None
        match = re.search(r"[（(]([0-9A-Za-z]+)[）)]", cleaned)
        if match:
            ticker = match.group(1)
            cleaned = cleaned[: match.start()].strip()
        return {"name": cleaned, "ticker": ticker}

    @staticmethod
    def _parse_price_band(value: Optional[str]) -> Tuple[Optional[float], Optional[float]]:
        if not value:
            return (None, None)
        text = value.replace("〜", "~").replace("～", "~")
        parts = [part.strip() for part in text.split("~") if part.strip()]
        if not parts:
            return (None, None)
        low = parse_float(parts[0]) if parts else None
        high = parse_float(parts[1]) if len(parts) > 1 else None
        return (low, high)

    @staticmethod
    def _parse_listing_date(value: Optional[str], year: int) -> Optional[date]:
        if not value:
            return None
        text = clean_text(value)
        parsed = parse_date(text)
        if parsed:
            return parsed
        match = re.match(r"(\d{1,2})[\./-](\d{1,2})", text)
        if not match:
            return None
        month = int(match.group(1))
        day = int(match.group(2))
        try:
            return date(year, month, day)
        except ValueError:
            return None
