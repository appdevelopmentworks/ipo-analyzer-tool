# Data Model (SQLite)

## Core Tables
### `ipo_issue`
- Stores static and pre-listing IPO attributes per country
- Key fields:
  - `country` (`JP`/`US`), `market`, `ticker`, `name`, `ipo_date`
  - Pricing: `price_range_low`, `price_range_high`, `offer_price`, `first_price`
  - Listing performance: `gap` (first day % change vs offer)
  - Supply/size: `shares_offered`, `gross_proceeds`, `implied_mktcap`, `or_ratio`
  - Governance: `lead_mgr`, `mgr_list_json`, `lockup_term_days`, `lockup_condition`, `vc_ratio`
  - Financials: `revenue_yoy`, `profit_flag`
  - Provenance: `source_url`, `raw_html_hash`
- Indices:
  - `idx_issue_country_date` (speeds timeline queries per market)
  - `idx_issue_ticker` (UI lookups, price joins)

### `market_factors`
- One row per date capturing weekly returns/volatility context
- Required columns: `jp_index_ret_w`, `us_index_ret_w`, `vix`, `jp_realized_vol_20d`

### `prices`
- Daily OHLCV per `(country, ticker)`
- Used for horizon return computations and charting

### `ipo_calendar`
- Aggregated counts of IPO activity per day/week for pacing analysis

### `features_snapshot`
- JSON payload of computed features as of a specific date
- Enables reproducible backtests and historical analyses

### `signals`
- Stores rule/ML scores per issue, horizon, and base price type
- Supports screener sorting and detail view insights

### `backtests`
- Captures metric outputs when running backtests to enable audit trails

## Relationships & Integrity
- Foreign keys from `features_snapshot`, `signals`, and backtest tables reference `ipo_issue(id)`
- Use cascading deletes to purge derived data when an IPO is removed
- Always enable `PRAGMA foreign_keys = ON` at connection time

## Suggested Views / Helpers
- **`vw_issue_latest_features`**: latest snapshot per issue for fast screener hydration
- **`vw_issue_scores_default`**: join `signals` for default horizon (20d) and base price type
- **`vw_issue_calendar_context`**: join `ipo_issue` with same-day/week counts

## Data Lifecycle
- `created_at`/`updated_at` timestamps track ingestion updates
- When refreshing scrapes, update existing records rather than inserting duplicates
- Consider archiving raw JSON payloads for complex data (e.g., multi-line lockup terms)

## Migration Strategy
- Keep schema SQL in `schema.sql`; apply on cold start
- Version schema updates by appending migration blocks and maintaining metadata table (future enhancement)

## Index Tuning Notes
- Monitor query plans for screener filters (sector, market, year) and add composite indices as needed
- For large price history, consider partial indices if storage grows (post-MVP)
