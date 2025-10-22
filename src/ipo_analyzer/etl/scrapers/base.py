"""Base classes for issue scrapers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from typing import Iterable, Optional

from ..common import IPOIssueRecord
from ..http import HTTPClient


class BaseIssueScraper(ABC):
    """Abstract base for IPO issue scrapers."""

    country: str

    def __init__(self, *, start_year: int, http_client: Optional[HTTPClient] = None) -> None:
        self.start_year = start_year
        self.http = http_client

    @abstractmethod
    def fetch(self) -> Iterable[IPOIssueRecord]:
        """Yield normalized IPO issue records."""

    @staticmethod
    def _to_date(year: int, month: int, day: int) -> date:
        return date(year, month, day)
