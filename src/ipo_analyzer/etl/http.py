"""HTTP client utilities for ETL scraping."""

from __future__ import annotations

import logging
import pathlib
import time
import hashlib
from dataclasses import dataclass
from typing import Optional, Tuple
from urllib.parse import urlparse

import requests

logger = logging.getLogger(__name__)


@dataclass
class HTTPSettings:
    user_agent: str
    timeout: int
    sleep_seconds: float


@dataclass
class HttpResponseMeta:
    """Metadata describing how an HTTP response was obtained."""

    content_hash: str
    snapshot_path: Optional[pathlib.Path]
    from_offline: bool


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
        snapshot_dir: Optional[pathlib.Path] = None,
        require_online: bool = False,
    ) -> None:
        self._settings = settings
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": settings.user_agent})
        self._last_request: float = 0.0
        self._offline_root = offline_root.resolve() if offline_root else None
        self._snapshot_dir = snapshot_dir.resolve() if snapshot_dir else None
        if self._snapshot_dir:
            self._snapshot_dir.mkdir(parents=True, exist_ok=True)
        self._require_online = require_online
        self._offline_hits = 0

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
            self._attach_meta(response, url, response.content, from_offline=False)
            return response
        except requests.exceptions.RequestException:
            if self._require_online:
                raise
            offline_response = self._load_offline(url)
            if offline_response is not None:
                response_obj, snapshot_path = offline_response
                self._last_request = time.monotonic()
                self._offline_hits += 1
                logger.info("Loaded offline snapshot for %s", url)
                self._attach_meta(
                    response_obj,
                    url,
                    response_obj.content,
                    from_offline=True,
                    snapshot_override=snapshot_path,
                )
                return response_obj
            raise

    def close(self) -> None:
        self._session.close()

    def __enter__(self) -> "HTTPClient":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:  # type: ignore[override]
        self.close()

    def _load_offline(self, url: str) -> Optional[Tuple[requests.Response, pathlib.Path]]:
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
        return response, candidate

    def _attach_meta(
        self,
        response: requests.Response,
        url: str,
        content: bytes,
        *,
        from_offline: bool,
        snapshot_override: Optional[pathlib.Path] = None,
    ) -> None:
        content_hash = hashlib.sha256(content).hexdigest()
        snapshot_path = (
            snapshot_override
            if snapshot_override is not None
            else self._store_snapshot(url, content) if not from_offline else None
        )
        meta = HttpResponseMeta(
            content_hash=content_hash,
            snapshot_path=snapshot_path,
            from_offline=from_offline,
        )
        setattr(response, "ipoclient_meta", meta)

    def _store_snapshot(self, url: str, content: bytes) -> Optional[pathlib.Path]:
        if not self._snapshot_dir:
            return None
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            return None
        relative_path = pathlib.Path(parsed.path.lstrip("/"))
        if not relative_path.suffix:
            relative_path = relative_path / "index.html"
        snapshot_path = self._snapshot_dir / parsed.netloc / relative_path
        snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        snapshot_path.write_bytes(content)
        return snapshot_path

    @property
    def offline_hits(self) -> int:
        return self._offline_hits


def build_http_client(
    *,
    user_agent: str,
    timeout: int,
    sleep_seconds: float,
    html_cache_dir: Optional[pathlib.Path],
    require_online: bool,
) -> HTTPClient:
    settings = HTTPSettings(
        user_agent=user_agent,
        timeout=timeout,
        sleep_seconds=sleep_seconds,
    )
    offline_root = pathlib.Path("offline")
    return HTTPClient(
        settings,
        offline_root=offline_root if offline_root.exists() else None,
        snapshot_dir=html_cache_dir,
        require_online=require_online,
    )
