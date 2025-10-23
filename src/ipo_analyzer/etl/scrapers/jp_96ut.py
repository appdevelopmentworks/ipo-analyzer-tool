"""Scraper implementation for 96ut IPO listings."""

from __future__ import annotations

import datetime as dt
import logging
from typing import Dict, Iterable, List, Optional

from selectolax.parser import HTMLParser

from ..common import IPOIssueRecord
from ..http import HttpResponseMeta
from ..parse_utils import (
    clean_text,
    parse_float,
    parse_int,
    percentage_to_ratio,
    yen_to_billion,
)
from .base import BaseIssueScraper

logger = logging.getLogger(__name__)


class JPIssueScraper96ut(BaseIssueScraper):
    """Fetches IPO metadata from https://96ut.com/ipo/."""

    country = "JP"

    def __init__(self, *, base_url: str, http_client) -> None:
        super().__init__(start_year=0, http_client=http_client)
        self.base_url = base_url.rstrip("/") if base_url else ""

    def fetch(self) -> Iterable[IPOIssueRecord]:
        if not self.http or not self.base_url:
            return []

        try:
            response = self.http.get(f"{self.base_url}/")
        except Exception as exc:  # pragma: no cover - network dependent
            logger.warning("Failed to fetch 96ut IPO list: %s", exc)
            return []

        encoding = getattr(response, "apparent_encoding", None) or response.encoding or "utf-8"
        text = response.content.decode(encoding, errors="ignore")
        listing_meta: HttpResponseMeta | None = getattr(
            response, "ipoclient_meta", None
        )
        tree = HTMLParser(text)

        table = self._find_listing_table(tree)
        if table is None:
            logger.debug("No listing table found on 96ut IPO page")
            return []

        headers = [clean_text(th.text(separator=" ")) for th in table.css_first("tr").css("th")]
        rows = [row for row in table.css("tr")[1:] if row.css("td")]

        records: List[IPOIssueRecord] = []
        for row in rows:
            try:
                record = self._build_record(headers, row, listing_meta)
            except Exception as exc:  # pragma: no cover - HTML variance
                logger.debug("Skipping 96ut row due to parsing error: %s", exc, exc_info=True)
                continue
            if record:
                records.append(record)

        logger.info("Collected %s JP issues from 96ut", len(records))
        return records

    def _find_listing_table(self, tree: HTMLParser):
        for table in tree.css("table"):
            header_cells = table.css_first("tr")
            if not header_cells:
                continue
            headers = [cell.text(separator=" ").strip() for cell in header_cells.css("th")]
            if headers and "上場日" in headers and "銘柄名" in headers:
                return table
        return None

    def _build_record(
        self, headers: List[str], row, listing_meta: HttpResponseMeta | None
    ) -> Optional[IPOIssueRecord]:
        cells = row.css("td")
        if len(cells) < len(headers):
            return None

        values = [clean_text(cell.text(separator=" ")) for cell in cells]
        row_data: Dict[str, str] = dict(zip(headers, values))

        detail_url = self._extract_detail_url(row)
        detail_data, detail_meta = self._fetch_detail(detail_url) if detail_url else ({}, None)

        ipo_date = self._parse_listing_date(
            detail_data.get("上場予定日") or detail_data.get("上場日") or row_data.get("上場日")
        )
        if not ipo_date:
            return None

        price_range_low, price_range_high = self._parse_price_band(detail_data.get("仮条件価格"))

        offer_price = self._choose_price(
            detail_data.get("公募価格"),
            detail_data.get("想定価格"),
        )

        gross_proceeds = yen_to_billion(detail_data.get("吸収金額"))
        implied_mktcap = yen_to_billion(detail_data.get("時価総額"))
        shares_offered = self._parse_shares(detail_data.get("公募株式数"))

        bb_label = (
            detail_data.get("BB期間")
            or detail_data.get("ブックビル期間")
            or detail_data.get("ブックビルディング期間")
        )
        bb_start, bb_end = self._parse_bb_period(bb_label)

        raw_payload: Dict[str, object] = {
            "list_row": row_data,
            "detail_fields": detail_data,
        }
        if price_range_low is not None:
            raw_payload["price_range_low"] = price_range_low
        if price_range_high is not None:
            raw_payload["price_range_high"] = price_range_high
        if bb_label:
            raw_payload["bookbuild_period_label"] = bb_label
        if bb_start or bb_end:
            raw_payload["bookbuild_period"] = {
                "start": bb_start.isoformat() if bb_start else None,
                "end": bb_end.isoformat() if bb_end else None,
            }
        if detail_data.get("仮条件更新"):
            raw_payload["price_band_update_status"] = detail_data.get("仮条件更新")
        if price_range_low is not None:
            raw_payload["price_range_low_value"] = price_range_low
        if price_range_high is not None:
            raw_payload["price_range_high_value"] = price_range_high

        if listing_meta:
            raw_payload["listing_html_hash"] = listing_meta.content_hash
            raw_payload["listing_source"] = (
                "offline" if listing_meta.from_offline else "network"
            )
            if listing_meta.snapshot_path:
                raw_payload["listing_snapshot_path"] = str(listing_meta.snapshot_path)

        if detail_meta:
            raw_payload["detail_html_hash"] = detail_meta.content_hash
            if detail_meta.snapshot_path:
                raw_payload["detail_snapshot_path"] = str(detail_meta.snapshot_path)
        raw_html_hash = (
            detail_meta.content_hash if detail_meta else listing_meta.content_hash if listing_meta else None
        )
        if raw_html_hash:
            raw_payload["raw_html_hash"] = raw_html_hash

        return IPOIssueRecord(
            country=self.country,
            market=row_data.get("市場"),
            ticker=row_data.get("code") or row_data.get("銘柄コード"),
            name=row_data.get("銘柄名") or row_data.get("銘柄"),
            ipo_date=ipo_date,
            offer_price=offer_price,
            first_price=self._parse_price(detail_data.get("初値")),
            price_range_low=price_range_low,
            price_range_high=price_range_high,
            shares_offered=shares_offered,
            gross_proceeds=gross_proceeds,
            implied_mktcap=implied_mktcap,
            or_ratio=percentage_to_ratio(detail_data.get("OR")),
            source_url=detail_url,
            raw_payload=raw_payload,
        )

    def _extract_detail_url(self, row) -> Optional[str]:
        link = row.css_first("td:nth-child(3) a[href]") or row.css_first("a[href]")
        if not link:
            return None
        href = link.attributes.get("href")
        if href and href.startswith("//"):
            return f"https:{href}"
        return href

    def _fetch_detail(
        self, url: Optional[str]
    ) -> tuple[Dict[str, str], HttpResponseMeta | None]:
        if not url:
            return {}, None
        try:
            response = self.http.get(url)
        except Exception as exc:  # pragma: no cover - network dependent
            logger.debug("Failed to fetch 96ut detail %s: %s", url, exc)
            return {}, None

        encoding = getattr(response, "apparent_encoding", None) or response.encoding or "utf-8"
        text = response.content.decode(encoding, errors="ignore")
        tree = HTMLParser(text)
        detail_meta: HttpResponseMeta | None = getattr(response, "ipoclient_meta", None)

        data: Dict[str, str] = {}
        for table in tree.css("table"):
            for row in table.css("tr"):
                header = row.css_first("th")
                value_cell = row.css_first("td")
                if not header or not value_cell:
                    continue
                key = clean_text(header.text(separator=" "))
                value = clean_text(value_cell.text(separator=" "))
                if key:
                    data[key] = value
        return data, detail_meta

    def _parse_listing_date(self, value: Optional[str]) -> Optional[dt.date]:
        if not value:
            return None
        text = clean_text(value).replace("(", " ").replace(")", " ")
        token = text.split()[0]
        token = token.replace("年", "/").replace("月", "/").replace("日", "")
        token = token.replace("-", "/")
        parts = [part for part in token.split("/") if part]
        try:
            if len(parts) == 3:
                year, month, day = map(int, parts)
            elif len(parts) == 2:
                month, day = map(int, parts)
                year = dt.date.today().year
                candidate = dt.date(year, month, day)
                if candidate < dt.date.today() - dt.timedelta(days=180):
                    year += 1
                return dt.date(year, month, day)
            else:
                return None
            return dt.date(year, month, day)
        except ValueError:
            return None

    def _parse_price_band(self, value: Optional[str]) -> tuple[Optional[float], Optional[float]]:
        if not value or "未" in value:
            return (None, None)
        text = value.replace("〜", "~").replace("～", "~")
        parts = [part.strip() for part in text.split("~") if part.strip()]
        low = self._parse_price(parts[0]) if parts else None
        high = self._parse_price(parts[1]) if len(parts) > 1 else None
        return (low, high)

    def _choose_price(self, primary: Optional[str], fallback: Optional[str]) -> Optional[float]:
        price = self._parse_price(primary)
        if price is not None:
            return price
        return self._parse_price(fallback)

    def _parse_price(self, value: Optional[str]) -> Optional[float]:
        if not value or "-" in value or "未" in value:
            return None
        return parse_float(value)

    def _parse_shares(self, value: Optional[str]) -> Optional[int]:
        if not value:
            return None
        shares = parse_int(value)
        return shares if shares and shares > 0 else None

    def _parse_bb_period(
        self, value: Optional[str]
    ) -> tuple[Optional[dt.date], Optional[dt.date]]:
        if not value:
            return (None, None)
        text = clean_text(value).replace("〜", "~").replace("～", "~")
        parts = [part.strip() for part in text.split("~") if part.strip()]
        if not parts:
            return (None, None)
        start = self._parse_bb_date_token(parts[0])
        end = self._parse_bb_date_token(parts[1]) if len(parts) > 1 else None
        return (start, end)

    def _parse_bb_date_token(self, token: str) -> Optional[dt.date]:
        cleaned = (
            token.replace("年", "/")
            .replace("月", "/")
            .replace("日", "")
            .replace("-", "/")
        )
        segments = [seg for seg in cleaned.split("/") if seg]
        try:
            if len(segments) == 3:
                year, month, day = map(int, segments)
            elif len(segments) == 2:
                month, day = map(int, segments)
                year = dt.date.today().year
                candidate = dt.date(year, month, day)
                if candidate < dt.date.today() - dt.timedelta(days=200):
                    year += 1
                return dt.date(year, month, day)
            else:
                return None
            return dt.date(year, month, day)
        except ValueError:
            return None
