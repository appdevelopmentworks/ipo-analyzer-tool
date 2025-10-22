"""HTTP client utilities for ETL scraping."""

from __future__ import annotations

import logging
import pathlib
import time
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlparse

import requests

logger = logging.getLogger(__name__)


@dataclass
class HTTPSettings:
    user_agent: str
    timeout: int
    sleep_seconds: float


class HTTPClient:
    """Thin wrapper around `requests` with throttling.

    When HTTP access is unavailable (e.g. offline development), the client
    optionally falls back to an ``offline`` directory that mirrors the remote
    host/path structure. This enables local HTML snapshots to drive the ETL.
    """

    def __init__(
        self,
        settings: HTTPSettings,
        *,
        offline_root: Optional[pathlib.Path] = None,
    ) -> None:
        self._settings = settings
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": settings.user_agent})
        self._last_request: float = 0.0
        self._offline_root = offline_root.resolve() if offline_root else None

    def get(self, url: str, *, params: Optional[dict] = None, allow_redirects: bool = True) -> requests.Response:
        now = time.monotonic()
        elapsed = now - self._last_request
        wait = max(0.0, self._settings.sleep_seconds - elapsed)
        if wait:
            time.sleep(wait)

        try:
            response = self._session.get(
                url,
                params=params,
                timeout=self._settings.timeout,
                allow_redirects=allow_redirects,
            )
            self._last_request = time.monotonic()
            response.raise_for_status()
            return response
        except requests.exceptions.RequestException:
            offline_response = self._load_offline(url)
            if offline_response is not None:
                self._last_request = time.monotonic()
                logger.info("Loaded offline snapshot for %s", url)
                return offline_response
            raise

    def close(self) -> None:
        self._session.close()

    def __enter__(self) -> "HTTPClient":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:  # type: ignore[override]
        self.close()

    def _load_offline(self, url: str) -> Optional[requests.Response]:
        if not self._offline_root:
            return None
        parsed = urlparse(url)
        if parsed.scheme in {"http", "https"}:
            relative_path = pathlib.Path(parsed.path.lstrip("/"))
            if not relative_path.suffix:
                relative_path = relative_path / "index.html"
            candidate = self._offline_root / parsed.netloc / relative_path
        else:
            candidate = self._offline_root / url.lstrip("/")
        if not candidate.exists():
            logger.debug("Offline snapshot not found for %s", url)
            return None
        response = requests.Response()
        response.status_code = 200
        response._content = candidate.read_bytes()  # type: ignore[attr-defined]
        response.url = url
        response.headers["Content-Type"] = "text/html"
        response.encoding = "utf-8"
        return response


def build_http_client(*, user_agent: str, timeout: int, sleep_seconds: float) -> HTTPClient:
    settings = HTTPSettings(
        user_agent=user_agent,
        timeout=timeout,
        sleep_seconds=sleep_seconds,
    )
    offline_root = pathlib.Path("offline")
    return HTTPClient(settings, offline_root=offline_root if offline_root.exists() else None)
