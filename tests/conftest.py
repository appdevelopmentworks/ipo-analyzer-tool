"""Shared pytest fixtures for IPO Analyzer tests."""

from __future__ import annotations

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC_PATH = ROOT / "src"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from ipo_analyzer.database import get_connection, initialize_database


@pytest.fixture
def temp_db_path(tmp_path):
    """Provide a temporary SQLite database initialised with the project schema."""

    db_path = tmp_path / "test.db"
    connection = get_connection(db_path)
    initialize_database(connection)
    connection.close()
    return db_path
