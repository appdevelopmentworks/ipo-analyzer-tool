"""Application entrypoint for the IPO Analyzer UI mockup."""

from .logging_config import setup_logging
from .ui.main_window import launch


def main() -> None:
    """Run the PySide6 mockup."""
    setup_logging()
    launch()


if __name__ == "__main__":
    main()
