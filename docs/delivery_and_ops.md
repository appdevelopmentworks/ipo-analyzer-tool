# Delivery & Operations

## Packaging
- Preferred: Nuitka to generate Windows executable bundle
- Fallback: PyInstaller when Nuitka build is impractical
- Bundle contents:
  - Executable (`ipo-analyzer.exe`)
  - `config.yaml` with default settings
  - `schema.sql` for database bootstrapping
  - `README.md` (user-facing run guide)
  - `licenses/` for third-party dependencies when required

## Configuration Management
- Default config path: `config.yaml` alongside executable
- Key settings:
  - `data.db_path`: default `db/ipo.db`
  - `data.start_year`: 2010 (historical coverage)
  - `data.horizons_trading_days`: `[20, 30, 60, 90]`
  - `data.default_horizon`: 20
  - `data.base_price`: `first_trade_open`
  - `data.delayed_aggregation_days`: 5
  - `sources` block for JP/US base URLs
  - `market` proxies (`^N225`, `^IXIC`, `^VIX`)
  - `scrape` throttling parameters (sleep 1.2s, user agent, timeout)
  - `export` directory and encoding (`utf-8-sig`)
- Allow override via CLI flag or environment variable if needed (future enhancement)

## Deployment Checklist
1. Run ETL locally to populate SQLite with baseline data
2. Validate UI flows (Update, Screener filters, Detail charts, exports)
3. Execute backtest sample to ensure analytics tables populate
4. Package with Nuitka; smoke test generated executable
5. Verify start-up with fresh config and empty database

## Logging & Diagnostics
- Central log file (e.g., `logs/app.log`) with ETL events, warnings, and errors
- UI should expose a diagnostics panel or link to log file
- Include summary of last update run (timestamp, counts, failures)

## Data Storage & Backups
- SQLite file stored under `db/`
- Provide manual backup instructions (copy file, export CSV)
- Consider periodic snapshot exports to CSV/Excel for user archival

## Maintenance Tasks
- Monitor upstream site changes (selectors, layout) using stored HTML hashes
- Refresh dependencies quarterly; ensure reproducible environment via `requirements.txt`
- Document schema changes and update `schema.sql` accordingly

## Future Enhancements
- Automate build pipeline (CI) to produce signed installers
- Add CLI utilities (`python -m ipo_analyzer.etl update`) for unattended refreshes
- Explore incremental update scheduling with Windows Task Scheduler once automation is desired

## 初期セットアップ
- `python -m pip install -r requirements.txt`
- `python init_db.py` で `config.yaml` の `data.db_path` に SQLite を作成し、必要テーブルを展開。
- UI確認は `python run_ui.py` でモックを起動。
- ETL フローの雛形は `python run_etl_update.py` で実行でき、最初はスクレイピング先URLを `config.yaml` に設定してから試す（依存ライブラリとして `requests`, `selectolax`, `yfinance`, `pandas` が必要）。
- ログは `src/ipo_analyzer/logging_config.py` で一元設定しており、CLI/UIともに INFO ログが標準出力へ出る。
