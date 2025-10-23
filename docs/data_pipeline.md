# Data Pipeline

## Overview
The ETL pipeline ingests IPO fundamentals, market context, and pricing data, then normalizes and stores them in SQLite. Updates are triggered manually from the UI ("Update" button) for the MVP.

## Ingestion Jobs
### Japan IPO Scraper (庶民のIPO / カブスル)
- Iterate year index (2010 → present)
- Extract: company name, market, IPO date, offer price, first price, lead manager, shares offered, proceeds, lockup terms, sector, VC ratio when available
- Normalize values to numeric types (JPY for monetary fields)
- Derive implied market cap and offering ratio (OR) when enough detail exists
- Persist to `ipo_issue` via upsert keyed on `country='JP'` and `ipo_date`+`name`
- Secondary source: [96ut IPO](https://96ut.com/ipo/) list + detail pages fill upcoming listings when the primary site is delayed/offline. Parsed fields include planned listing date, total shares, OR, expected proceeds, and implied market cap.
- 96ut detail fetch now captures BB期間ラベルや仮条件レンジを正規化し、仮条件更新
  の有無を `raw_payload` に保持するため差分検知が容易。
- ipokiso/96ut から取得したHTMLは SHA-256 ハッシュとスナップショットパスを
  `raw_payload` に記録。ハッシュ変化でレイアウト崩れを早期検知し、必要に応じて
  `offline/` スナップショットを更新する。

### US IPO Scraper (IPOScoop)
- Parse calendar listings for name, ticker, market, offer range, shares, IPO date
- Optional detail fetch: underwriters, gross proceeds
- Normalize currency to USD, standardize ticker casing
- Upsert into `ipo_issue` with `country='US'`

### Price Loader (Yahoo Finance)
- Fetch daily OHLCV using `yfinance`
- Start at IPO listing date and continue through latest trading day
- Store to `prices` keyed by `(country, ticker, date)`
- Apply base price rule: use first trading day with a print; choose open price
- Handle early data gaps by delaying aggregation start by default +5 trading days
- Persist a CSV snapshot per `(country, ticker)` to `config.data.price_cache_dir` so
  offline runs can reuse the most recent download.

### Market Factors
- Fetch weekly returns for `^N225` (JP) and `^IXIC` (US)
- Capture `^VIX` level and compute N225 20-day realized volatility as JP volatility proxy
- Persist into `market_factors` on date basis
- Cache the computed indicators to `config.data.market_cache_dir` to keep the DB
  current when Yahoo finance endpoints are unreachable.

### Calendar Aggregations
- Compute same-day and same-week IPO counts per country
- Write to `ipo_calendar`

## Processing & Feature Generation
1. Identify base price (`prices.open`) after first valid print
2. Calculate horizon returns for configured windows (10/20/30/60/90 trading days)
3. Record feature snapshots (`features_snapshot`) with JSON payloads for reproducibility
4. Update `signals` table with rule-based scores and rankings (per horizon/base price)

## Operational Policies
- **Throttling:** Default `sleep_seconds=1.2` between requests
- **User Agent:** `Mozilla/5.0 (IPO-Analyzer/0.1)`
- **Timeout:** 20 s for HTTP requests
- **Caching:** Store raw HTML hash to detect content changes; optional local file caching for repeated runs
- **HTML Snapshots:** 成功したHTTP応答は `config.scrape.html_cache_dir` に保存され、
  `offline/` 配下からのフォールバック回数はETLサマリーへ記録する。
- **Error Handling:** Log source URL, response status, and parsing exceptions; skip and continue (retry later)

## Update Workflow
1. User initiates update from UI
2. ETL orchestrator loads config and determines pending symbols/dates
3. Run scrapers sequentially (JP, US) with progress feedback in UI
4. Fetch prices/market factors (skip if data already current)
5. Trigger feature engine and scoring updates
6. Emit summary (records inserted/updated, warnings) to UI log

## Data Quality Checks
- Verify IPO date alignment across sources; flag mismatches for manual review (detail link)
- Ensure price coverage spans the maximum horizon before computing returns (warn if not)
- Recompute OR and gap rate to validate scraped values; reconcile significant differences
- Persist hashed raw HTML to detect upstream content changes requiring parser adjustments

## Future Enhancements
- Incremental diff scraping (per month/week) to reduce load
- Backfill utilities for historical corrections
- Parallel price downloads with rate limiting safeguards
- CLI entry point for headless batch updates (cron ready)

## 実装メモ
- 設定値は `config.yaml` を `src/ipo_analyzer/config.py` で読み込み、ETL各モジュールは `AppConfig` を受け取る形に統一する。
- SQLite 初期化は `src/ipo_analyzer/bootstrap_db.py` の `initialize` を利用すると `db/schema.sql` を適用済みの接続が得られる。
- JP/US のスクレイパーは `src/ipo_analyzer/etl/scrapers/jp.py` / `us.py` に stub 実装があり、実データ取得時はここを書き換える。
- 実装済みのスクレイパーは `requests` + `selectolax` で HTML を解析する。年次ページ引数は `config.sources.*.base_url` を `{year}` でフォーマットする想定（例: `https://www.ipokiso.com/company/{year}.html`。未設定のときは自動スキップ）。
- オーケストレーションは `src/ipo_analyzer/etl/update.py` の `run_update` が担い、`python run_etl_update.py` で全体フローを試走できる。
- 価格取得は `src/ipo_analyzer/etl/prices.py` の `PriceUpdater` が `yfinance` でダウンロードし、`prices` テーブルへ UPSERT する。
- 市場指標は `src/ipo_analyzer/etl/market.py` の `MarketFactorsUpdater` が 5日リターンと20日実現ボラを計算して `market_factors` に保存する。
- すべてのETLコンポーネントは `logging` を利用して進捗を出力するので、長時間処理のトラブルシュート時に参照する。
