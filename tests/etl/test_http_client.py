"""Tests for the ETL HTTP client wrapper."""

from __future__ import annotations

import hashlib

import pytest
import requests

from ipo_analyzer.etl.http import HTTPClient, HTTPSettings


def _fake_response(url: str, content: bytes) -> requests.Response:
    response = requests.Response()
    response.status_code = 200
    response._content = content  # type: ignore[attr-defined]
    response.url = url
    response.headers["Content-Type"] = "text/html"
    response.encoding = "utf-8"
    return response


def test_http_client_attaches_meta_and_snapshot(monkeypatch, tmp_path):
    html = b"<html><body>Hello</body></html>"

    def fake_get(self, url, params=None, timeout=None, allow_redirects=True):
        return _fake_response(url, html)

    monkeypatch.setattr(requests.Session, "get", fake_get)

    snapshot_dir = tmp_path / "snapshots"
    client = HTTPClient(
        HTTPSettings(user_agent="UA", timeout=5, sleep_seconds=0),
        snapshot_dir=snapshot_dir,
    )

    response = client.get("https://example.com/path")
    meta = getattr(response, "ipoclient_meta", None)

    assert meta is not None
    assert meta.from_offline is False
    assert meta.content_hash == hashlib.sha256(html).hexdigest()
    assert meta.snapshot_path is not None
    assert meta.snapshot_path.exists()


def test_http_client_offline_fallback(monkeypatch, tmp_path):
    offline_root = tmp_path / "offline"
    offline_file = offline_root / "example.com" / "index.html"
    offline_file.parent.mkdir(parents=True, exist_ok=True)
    offline_content = "<html>offline</html>".encode("utf-8")
    offline_file.write_bytes(offline_content)

    def fake_get(self, url, params=None, timeout=None, allow_redirects=True):
        raise requests.exceptions.ConnectionError("network down")

    monkeypatch.setattr(requests.Session, "get", fake_get)

    client = HTTPClient(
        HTTPSettings(user_agent="UA", timeout=5, sleep_seconds=0),
        offline_root=offline_root,
        require_online=False,
    )

    response = client.get("https://example.com/")
    meta = getattr(response, "ipoclient_meta", None)

    assert meta is not None
    assert meta.from_offline is True
    assert meta.content_hash == hashlib.sha256(offline_content).hexdigest()
    assert meta.snapshot_path is not None
    assert meta.snapshot_path == offline_file
    assert client.offline_hits == 1
