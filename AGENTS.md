# Repository Guidelines

## Project Structure & Module Organization
- `src/ipo_analyzer/` holds application modules (UI, ETL, analytics). Create subpackages (`ui/`, `etl/`, `models/`) as features ship; keep JP-facing UI text under `ui/i18n/` resources.
- `tests/` mirrors `src/` structure; name files `test_<module>.py` and keep fixtures in `tests/conftest.py`.
- `docs/` contains product specs and implementation briefs—consult the relevant document before starting a task and update it when behavior changes.
- `db/` stores SQLite assets (`ipo.db`, migrations, schema.sql); keep generated data out of version control via `.gitignore`.

## Build, Test, and Development Commands
- `python -m pip install -r requirements.txt` — install pinned dependencies in a fresh environment.
- `python -m pytest` — execute the test suite with coverage (run before every push).
- `python -m ipo_analyzer.app` — launch the PySide6 desktop client (ensure JP labels/text remain accurate).
- `python -m ipo_analyzer.etl update` — trigger the end-to-end ETL refresh (wires into the UI "Update" button).
- `python run_ui.py` / `python run_etl_update.py` — repo-local helpers that inject `src/` into `PYTHONPATH` before calling the modules above.

## Coding Style & Naming Conventions
- Follow PEP 8 with 4-space indentation; use descriptive snake_case for functions/variables and CamelCase for Qt widgets/classes.
- Format code with `black --line-length 88` and lint with `ruff` (configure in `pyproject.toml`). Run both before committing.
- Keep docstrings short but informative; cross-reference sections in `/docs` when clarifying complex workflows.

## Testing Guidelines
- Use `pytest` fixtures for database and network isolation; prefer lightweight factories over hard-coded fixtures.
- Name test cases after the behavior under test (e.g., `test_gap_rate_handles_missing_price`).
- Aim for ≥80% statement coverage on core modules; add regression tests when fixing bugs or updating selectors.

## Commit & Pull Request Guidelines
- Write commits in the imperative mood (`Add ETL retry backoff`). Group related changes; avoid mixed refactors and features in one commit.
- PRs must include: summary, testing notes (`pytest`, manual UI steps), screenshot/GIF for JP UI updates, and references to affected `/docs` pages.
- Before submitting, verify the task checklist is complete (code, docs, tests) and confirm `/docs` reflects the delivered behavior.

## Configuration & Security Notes
- Keep `config.yaml` checked in with safe defaults only; never commit API keys or personal data.
- Review upstream site terms before adjusting scrapers, log selector changes in `docs/data_pipeline.md`, and ensure exported assets respect Japanese-language UX requirements.
- When enabling live scraping/price updates, confirm outbound network access is permitted; `requests`, `selectolax`, `yfinance`, `pandas` are required for the ETL.
