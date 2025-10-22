
# IPO Secondary Analysis Desktop App — Requirements & Specs (MVP v0.1)
*Generated:* 2025-10-21 13:19:45

This document consolidates the decisions and requirements to date for building a **cross‑market (JP+US) IPO secondary analysis** desktop application. It is structured for rapid implementation via Code/Agent tools (e.g., “バイブコーディング / Codex”) and serves as the single source of truth for the MVP.

---

## 0. Goals & Scope

### Primary Goals
1. Analyze post‑IPO performance over configurable horizons (default **20 trading days**, up to **90 trading days**).
2. Discover **“upward‑prone”** patterns via feature analysis (supply/demand, lockups, OR, market context, etc.).
3. Provide **BB participation** (book‑building) **decision aids**.

### Secondary Goals
- Generate heuristic **scores/rankings**.
- Export results to **CSV/Excel** for further research.

### Out of Scope (MVP)
- Paid data sources (free only).
- Automatic scheduling (manual update via UI button in MVP).

---

## 1. Target Markets & Users
- **Markets:** Japan + U.S. IPOs
- **Historical Coverage:** **2010–present**
- **User:** Single power user (local desktop; personal research)

---

## 2. KPI & Return Definitions

### Return Target
- **Horizon T:** Default **20 trading days**; selectable: 10/20/30/60/90.
- **Base Price (Default):** **IPO first trade day’s opening price**; if **no print on listing day**, use **first day when price prints** and its **opening price**.
- **Formula:** \( R(T) = \frac{\text{AdjClose}(t_0 + T)}{\text{BasePrice}} - 1 \)

### Aggregation Metrics (standard)
- Mean, Median, Win Rate, Quantiles (P25/50/75/90), Max Drawdown (within horizon). (Optional: Sharpe)

### Stratifications
- By **shares offered**, **gross proceeds**, **offering ratio (OR = gross proceeds / implied mktcap)**, **lead manager**, **industry/sector**, **week’s market return**, **same‑day/weekly IPO count**, **gap rate** (first price / offer − 1).

### Leak‑Prevention
- **Participation/BB models** use only **information public at price‑decision time** (offer price decided). Post‑listing features are **excluded** from pre‑listing models and used only for **ex‑post** analyses.

---

## 3. Features (Initial Set)

### Core
- Listing date, market, country, ticker (US; JP if available), company name
- Lead manager / syndicate, indicative price range, **offer price**, **first price**
- **Shares offered**, **gross proceeds**, **implied market cap**, **OR**
- Lockup terms (days), lockup conditions (early release triggers), **VC ratio**
- Sector / industry, revenue YoY, profitability flag (profit/deficit)
- Source URL + raw HTML hash (reproducibility)

### Market & Context
- **Weekly returns** of TOPIX/NASDAQ proxies
- **VIX** (US); **Japan realized 20D vol** using **N225** as **free proxy**

### Post‑listing (ex‑post analysis)
- 1–5 day returns, volume, intraday vol (if feasible)
- **Gap rate** = first price / offer − 1

### Notes
- **SaaS KPIs** (GRR/NRR) are **optional**; if difficult to obtain, leave **NULL**; future extension via **EDGAR/TDnet** parsing.

---

## 4. Data Sources & Update Policy

### Sources (Free Only)
- **Japan:** “庶民のIPO（カブスル）” — list & detail pages (plus exchange/IR for gaps)
- **U.S.:** **IPOScoop** — calendar/size/underwriters
- **Prices:** **yfinance** (Yahoo Finance)

### Update Frequency
- **Manual** via in‑app “Update” button (MVP).

### Scraping Policy
- Use **static HTML** tables where possible; **requests + selectolax/bs4**.
- Respect **robots.txt**/**ToS**; add **sleep** (default 1.2s) & caching.
- Normalize units/currencies/labels; **upsert** to SQLite (dedupe).

### Missing Data & Early Listing Days
- Early post‑listing price gaps (Yahoo delays) ⇒ **Delayed aggregation**: start counting T **after +5 trading days** (configurable).

---

## 5. Validation & Modeling

### Validation
- **Time‑series split (walk‑forward)** as default.
- Optional: GroupKFold by **year/market regime** for robustness.

### Methods
- **Statistics:** correlation, OLS, rank correlation.
- **ML (lightweight):** **LightGBM/XGBoost** for (a) regression on R(T), (b) classification to top quantile.
- **Explainability:** feature importance (permutation), **SHAP** (post‑hoc).

### Targets
- **BB decision model:** only **pre‑listing** features.
- **Ex‑post pattern mining:** includes post‑listing features.

---

## 6. App Architecture (PySide6 / Qt)

### Screens
1. **Dashboard**
   - Today’s IPOs, BB deadlines, **warnings** (large proceeds, multiple IPOs same day, weak lockups)
   - Market panel (weekly TOPIX/NASDAQ moves, VIX level)
2. **Screener**
   - Filters (size, OR, lead, industry, market context, year, etc.)
   - Sort by **score**, **R(T)**, **win rate**; column presets; **CSV/Excel export**
3. **Detail**
   - Feature summary, source links
   - Price chart from listing to horizon with markers
   - Peer/“similar IPO” comparison
4. **Backtest**
   - Policies: **open→hold T**, **BB win→sell at open**
   - Outputs: distributions, stratified charts, (optional) SHAP summary

### UX Defaults
- **Lang:** Japanese + English (toggle)
- **Manual Update** button
- **Export:** CSV/Excel

---

## 7. Tech Stack & Packaging
- **Python 3.11**, **PySide6/Qt** (UI)
- ETL: `requests`, `selectolax` or `bs4`, `pandas`, `yfinance`
- Modeling: `scikit-learn`, (optional) `lightgbm`, `shap`
- **DB:** **SQLite** (local file) — reproducible & portable
- **Packaging:** **Nuitka** for Windows EXE (PyInstaller optional fallback)

---

## 8. Config (YAML)
```yaml
data:
  db_path: "db/ipo.db"
  start_year: 2010
  horizons_trading_days: [20, 30, 60, 90]
  default_horizon: 20
  base_price: "first_trade_open"   # Use first day w/ print; open price
  delayed_aggregation_days: 5

sources:
  jp:
    base_url: "<JP_LIST_URL>"
  us:
    base_url: "https://www.iposcoop.com/ipo-calendar/"

market:
  jp_index: "^N225"
  us_index: "^IXIC"
  vix: "^VIX"

scrape:
  sleep_seconds: 1.2
  user_agent: "Mozilla/5.0 (IPO-Analyzer/0.1)"
  timeout: 20

export:
  out_dir: "export"
  csv_encoding: "utf-8-sig"
```

---

## 9. Database Schema (SQLite DDL)

```sql
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS ipo_issue (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  country TEXT NOT NULL CHECK(country IN ('JP','US')),
  market TEXT,
  ticker TEXT,
  name TEXT NOT NULL,
  ipo_date DATE NOT NULL,
  lead_mgr TEXT,
  mgr_list_json TEXT,
  price_range_low REAL,
  price_range_high REAL,
  offer_price REAL,
  first_price REAL,
  shares_offered INTEGER,
  gross_proceeds REAL,
  implied_mktcap REAL,
  or_ratio REAL,
  lockup_term_days INTEGER,
  lockup_condition TEXT,
  vc_ratio REAL,
  sector TEXT,
  industry TEXT,
  revenue_yoy REAL,
  profit_flag INTEGER,
  source_url TEXT,
  raw_html_hash TEXT,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_issue_country_date ON ipo_issue(country, ipo_date);
CREATE INDEX IF NOT EXISTS idx_issue_ticker ON ipo_issue(ticker);

CREATE TABLE IF NOT EXISTS market_factors (
  date DATE PRIMARY KEY,
  jp_index_ret_w REAL,
  us_index_ret_w REAL,
  vix REAL,
  jp_realized_vol_20d REAL
);

CREATE TABLE IF NOT EXISTS prices (
  country TEXT NOT NULL,
  ticker TEXT NOT NULL,
  date DATE NOT NULL,
  adj_close REAL,
  close REAL,
  open REAL,
  high REAL,
  low REAL,
  volume INTEGER,
  PRIMARY KEY (country, ticker, date)
);

CREATE TABLE IF NOT EXISTS ipo_calendar (
  country TEXT NOT NULL,
  ipo_date DATE NOT NULL,
  num_same_day INTEGER,
  num_same_week INTEGER,
  PRIMARY KEY (country, ipo_date)
);

CREATE TABLE IF NOT EXISTS features_snapshot (
  issue_id INTEGER NOT NULL,
  asof_date DATE NOT NULL,
  feature_json TEXT NOT NULL,
  PRIMARY KEY (issue_id, asof_date),
  FOREIGN KEY (issue_id) REFERENCES ipo_issue(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS signals (
  issue_id INTEGER NOT NULL,
  asof_date DATE NOT NULL,
  horizon_days INTEGER NOT NULL,
  base_price_type TEXT NOT NULL,
  score_0_100 REAL,
  rank INTEGER,
  PRIMARY KEY (issue_id, asof_date, horizon_days, base_price_type),
  FOREIGN KEY (issue_id) REFERENCES ipo_issue(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS backtests (
  run_id TEXT NOT NULL,
  policy TEXT NOT NULL,
  horizon_days INTEGER NOT NULL,
  universe_filter_json TEXT,
  metrics_json TEXT,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (run_id)
);
```

---

## 10. ETL & Feature Engineering (Outlines)

### JP Scraper (庶民のIPO)
- Iterate year pages (2010→today).
- Extract: name, ipo_date, offer_price, first_price, lead_mgr (+detail for shares, proceeds, etc.).
- **Normalize** currency (JPY), numeric fields; compute **OR** if implied mktcap available.

### US Scraper (IPOScoop)
- Parse **calendar table**: name, ticker, market, price range, shares, ipo_date.
- (Optional) Follow detail page for **underwriters** & **proceeds** when available.

### Prices (yfinance)
- Download from **IPO date** onward.
- **Base price rule**: first trading day **with print** → **open**.
- **Delayed aggregation**: start horizon calculation after **+5 trading days** to avoid early missing data.
- Compute **R(T)** and store.

### Market Factors
- Fetch (^N225, ^IXIC, ^VIX); weekly returns (5‑day %chg), **N225 20D realized vol** as JP VI proxy.

### Same‑Day/Week Counts
- Count per (country, ipo_date) and (country, year, week).

---

## 11. Scoring (Rule‑based v1)

Heuristic **0–100** score (clip):
- **OR low** → +6~+12; **higher OR** → −4
- **Smaller proceeds** → +10 (country‑aware thresholds)
- **Positive market week return** → + (20 × weekly return)
- **Lockup ≥180d** → +5
- **Excessive gap rate (> +60%)** → −5  
(Weights configurable; ML model optional once data matures.)

---

## 12. UI Skeleton (PySide6)

### Tabs
- **Dashboard** (status, update button, warnings)
- **Screener** (table with filters; export CSV/Excel)
- **Detail** (feature panel + chart + peers)
- **Backtest** (policy selection; distributions/stratified results)

### Internationalization
- JP/EN toggle; country‑specific currency displays (aggregation kept separate).

---

## 13. Packaging & Delivery
- Build **Windows EXE** via **Nuitka** (preferred); PyInstaller fallback.
- Distribute as zipped folder with `README.md`, `config.yaml`, `schema.sql`, and initial scripts.
- All data stays **local**; no external keys stored.

---

## 14. Legal & Compliance
- Respect **robots.txt** and **site ToS**.
- Add **source attribution** inside the app (Help/About).
- Throttle requests; cache HTML; avoid heavy crawling.

---

## 15. Roadmap (Short)
1. Finalize CSS selectors for JP/US list pages.
2. Implement ETL (issues + prices + market factors) → SQLite.
3. Compute horizons & rule‑scores; show in Screener.
4. Add exports; minimal Backtest plots.
5. (Optional) LightGBM model + SHAP view when data stabilizes.

---

## 16. Open Items / Assumptions
- SaaS KPIs: kept **NULL** unless parsable later from filings.
- Intraday metrics: optional for later due to free data limits.
- Currency unification: analyze **per‑country**; cross‑country aggregation optional later.
