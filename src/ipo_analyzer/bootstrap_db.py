"""Utility to initialize or migrate the IPO Analyzer SQLite database."""

from __future__ import annotations

import argparse
import pathlib
import sys

from .config import AppConfig, load_config
from .logging_config import setup_logging
from .database import DatabaseError, ensure_database


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Initialize the IPO Analyzer database")
    parser.add_argument(
        "--config",
        type=pathlib.Path,
        default=None,
        help="Path to configuration YAML (defaults to ./config.yaml)",
    )
    parser.add_argument(
        "--schema",
        type=pathlib.Path,
        default=None,
        help="Override path to schema SQL (defaults to db/schema.sql)",
    )
    return parser.parse_args(argv)


def initialize(config: AppConfig, schema_path: pathlib.Path | None = None) -> None:
    connection = ensure_database(config.data.db_path, schema_path=schema_path)
    connection.close()


def main(argv: list[str] | None = None) -> int:
    setup_logging()
    args = parse_args(argv)
    try:
        config = load_config(args.config)
    except FileNotFoundError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    try:
        initialize(config, schema_path=args.schema)
    except DatabaseError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2

    print(f"Database ready at {config.data.db_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
