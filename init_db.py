"""Convenience wrapper for initializing the IPO Analyzer database."""

from __future__ import annotations

import pathlib
import sys


def main() -> None:
    repo_root = pathlib.Path(__file__).resolve().parent
    src_path = repo_root / "src"
    if str(src_path) not in sys.path:
        sys.path.insert(0, str(src_path))

    from ipo_analyzer.bootstrap_db import main as bootstrap_main

    raise SystemExit(bootstrap_main())


if __name__ == "__main__":
    main()
