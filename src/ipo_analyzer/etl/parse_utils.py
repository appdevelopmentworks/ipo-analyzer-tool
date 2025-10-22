"""Utility functions for parsing scraped values."""

from __future__ import annotations

import datetime as _dt
import re
from typing import Optional

_CLEAN_RE = re.compile(r"\s+")
_DATE_VARIANTS = ["%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y年%m月%d日"]
_NUMBER_RE = re.compile(r"[-+]?[0-9]*[\.,]?[0-9]+")


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    text = value.strip()
    text = text.replace("\u3000", " ")
    return _CLEAN_RE.sub(" ", text)


def parse_date(value: str | None) -> Optional[_dt.date]:
    text = clean_text(value)
    if not text:
        return None
    text = text.replace("年", "-").replace("月", "-").replace("日", "")
    text = text.replace("/", "-").replace(".", "-")
    parts = text.split("-")
    if len(parts) >= 3:
        year, month, day = parts[:3]
        try:
            return _dt.date(int(year), int(month), int(day))
        except ValueError:
            return None
    for fmt in _DATE_VARIANTS:
        try:
            return _dt.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def parse_float(value: str | None) -> Optional[float]:
    text = clean_text(value)
    if not text:
        return None
    match = _NUMBER_RE.search(text.replace(",", ""))
    if not match:
        return None
    try:
        return float(match.group().replace(",", ""))
    except ValueError:
        return None


def parse_int(value: str | None) -> Optional[int]:
    number = parse_float(value)
    if number is None:
        return None
    return int(number)


def parse_millions(value: str | None) -> Optional[float]:
    """Parse a number expressed in millions (e.g., '5.5', '3.2M')."""
    text = clean_text(value)
    if not text:
        return None
    if text.lower().endswith("m"):
        text = text[:-1]
    number = parse_float(text)
    if number is None:
        return None
    return number


def parse_shares_from_millions(value: str | None) -> Optional[int]:
    millions = parse_millions(value)
    if millions is None:
        return None
    return int(millions * 1_000_000)


def yen_to_billion(value: str | None) -> Optional[float]:
    text = clean_text(value)
    if not text:
        return None
    multiplier = 1.0
    if "億" in text:
        multiplier = 1.0
    elif "千" in text and "万" in text:
        multiplier = 0.01  # 千万円→0.01億円換算
    elif "万" in text:
        multiplier = 0.0001
    base = parse_float(text)
    if base is None:
        return None
    return round(base * multiplier, 4)


def percentage_to_ratio(value: str | None) -> Optional[float]:
    text = clean_text(value)
    if not text:
        return None
    normalized = text.replace("％", "%")
    has_percent = "%" in normalized
    numbers = [match.replace(",", "") for match in _NUMBER_RE.findall(normalized)]
    if has_percent and numbers:
        try:
            return float(numbers[-1]) / 100.0
        except ValueError:
            return None
    number = parse_float(normalized)
    if number is None:
        return None
    return number
