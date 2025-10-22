"""Run the IPO Analyzer ETL update command."""

from __future__ import annotations

import pathlib
import sys


def main() -> None:
    repo_root = pathlib.Path(__file__).resolve().parent
    src_path = repo_root / "src"
    if str(src_path) not in sys.path:
        sys.path.insert(0, str(src_path))

    from ipo_analyzer.etl.__main__ import main as etl_main

    raise SystemExit(etl_main(["update"]))


if __name__ == "__main__":
    main()
