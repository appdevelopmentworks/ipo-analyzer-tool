"""Logging configuration helpers."""

from __future__ import annotations

import logging


DEFAULT_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"


def setup_logging(level: int = logging.INFO) -> None:
    """Configure basic logging for the application."""
    if logging.getLogger().handlers:
        # Already configured; skip reconfiguration
        return
    logging.basicConfig(level=level, format=DEFAULT_FORMAT)
