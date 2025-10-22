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
  gap REAL,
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
CREATE UNIQUE INDEX IF NOT EXISTS idx_issue_country_name_date ON ipo_issue(country, name, ipo_date);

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
