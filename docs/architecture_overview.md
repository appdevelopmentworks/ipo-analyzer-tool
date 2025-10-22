# Architecture Overview

## Runtime Stack
- **Language / Core:** Python 3.11
- **UI:** PySide6 (Qt) desktop app packaged for Windows
- **Data Storage:** Local SQLite database (`db/ipo.db`) accessed via lightweight repository/DAO layer
- **ETL:** `requests`, `selectolax` or `beautifulsoup4`, `pandas`, `yfinance`
- **Modeling & Analytics:** `scikit-learn` (baseline), optional `lightgbm`, `shap`

## High-Level Components
1. **Data Ingestion Layer**
   - Scrapers for Japan (庶民のIPO) and US (IPOScoop)
   - Market data and price fetchers (Yahoo Finance via `yfinance`)
   - Shared utilities: throttling, caching, normalization, error handling
2. **Data Persistence Layer**
   - SQLite schema with upsert logic
   - Migration bootstraps: create tables, seed indices, apply vacuum when necessary
3. **Feature & Signal Engine**
   - Horizon return calculations, delayed aggregation (+5 trading days default)
   - Rule-based scoring (0–100) and optional ML pipelines
   - Snapshot storage for reproducible backtests
4. **Application Services**
   - Domain services that orchestrate ETL runs, feature generation, and backtests
   - Config loader (YAML) and environment utilities
5. **UI Layer**
   - Tabs: Dashboard, Screener, Detail, Backtest
   - Shared state management (models, filters, translations)
   - Export utilities (CSV/Excel)

## Data Flow
```
[Sources] -> [Scrapers] -> [Normalization & Validation] -> [SQLite Storage]
             ^                                             |
             |---- Update job (manual trigger) ------------|

[SQLite] -> [Feature Engine] -> [Scores/Backtests] -> [UI + Exports]
```

## Config & Dependency Handling
- Single YAML config (`config.yaml`) read on startup; provide sane defaults.
- Keep secrets out of scope (no paid APIs).
- External services are accessed synchronously; consider wrapping heavy calls in worker threads to keep UI responsive.

## Internationalization Strategy
- Resource bundle for JP/EN strings stored alongside the UI layer.
- Currency and number formatting delegated to helper module with country-aware settings.

## Future Considerations
- Introduce caching layer (local JSON/HTML) if repeated scraping becomes heavy.
- Consider modularizing ETL into CLI scripts for headless updates (future automation).
- Evaluate plugin-style loaders for new data sources as roadmap expands.
