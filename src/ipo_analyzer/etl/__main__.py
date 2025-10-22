"""CLI entrypoint for ETL operations."""

from __future__ import annotations

import argparse
import pathlib
import sys

from ..config import load_config
from ..logging_config import setup_logging
from .update import run_update


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="IPO Analyzer ETL utilities")
    parser.add_argument(
        "command",
        choices=["update"],
        help="Command to execute (update)",
    )
    parser.add_argument(
        "--config",
        type=pathlib.Path,
        default=None,
        help="Path to configuration YAML (defaults to ./config.yaml)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    setup_logging()
    args = parse_args(argv)
    config = load_config(args.config)

    if args.command == "update":
        summary = run_update(config)
        for line in summary.as_lines():
            print(line)
        return 0

    print(f"Unknown command: {args.command}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
