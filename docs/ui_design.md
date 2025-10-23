# UI Design

## Global UX Principles
- Desktop-first PySide6 interface sized for 1080p+ displays
- JP/EN language toggle visible in top-level navigation
- Manual update button accessible from any tab (toolbar or header)
- Provide status bar for background job progress and warnings
- Support CSV/Excel export with clear confirmation prompts

## Dashboard
- Sections:
  - **Today / Upcoming IPOs:** aggregated list with BB deadlines and alerts (e.g., multiple listings same day)
  - **Warnings:** highlight large proceeds, weak lockups, or missing data
  - **Market Panel:** latest weekly returns for TOPIX/NASDAQ, VIX level, JP volatility proxy
- Include quick actions: "Run Update", "Open Screener"

## Screener
- Table view with sortable columns (score, R(T), proceeds, OR, lockup length, sector)
- Filter panel for size (shares/proceeds), OR bands, lead manager, industry, year, country
- Column presets (default, risk-focused, supply-focused)
- Bulk export actions (CSV, Excel); include encoding `utf-8-sig`
- Visual cues for positive/negative trends (color-coded returns, scores)

## Detail View
- Header: company name, ticker, market, IPO date, lead manager
- Tabs/sections:
  - **Summary:** key metrics, lockup details, VC ratio, OR, market context on listing week
  - **Price Chart:** listing day onward with markers for horizon endpoints and drawdowns
  - **Peers:** similar IPOs based on sector and size; show quick comparison metrics
  - **Sources:** clickable URLs, raw HTML hash for debugging
- Provide button to open data directory/export raw record (optional future)

## Backtest View
- Inputs: policy selection (open→hold T, BB win→sell at open), horizon choice, filters
- Outputs:
  - Distribution charts (histogram/box) of returns
  - Stratified performance tables (sector, OR, market regime)
  - Optional SHAP summary plot when ML model enabled (post-MVP)
- Allow saving run configurations and displaying metrics fetched from `backtests`

## Localization & Formatting
- Maintain translation dictionary for static strings; dynamic labels read from config/locale files
- Translator実装: `src/ipo_analyzer/ui/i18n/` に `ja.py` を配置し、`get_translator()`
  でキーを解決する。テンプレート文字列は `.format` プレースホルダを利用。
- Currency formatting: JPY (no decimals) vs USD (two decimals); display currency unit per value
- Dates in `YYYY-MM-DD`; localize textual labels (e.g., sector names) when possible

## Accessibility & Feedback
- Keyboard navigation for table/filter controls
- Loading overlays during ETL runs; disable conflicting actions until completion
- Snackbar/toast notifications for update successes or skipped items

## Future Enhancements
- Themes (light/dark)
- User-customizable filter presets saved to config
- Inline chart annotations (lockup expiry markers)

## モックアップ実装
- `src/ipo_analyzer/app.py` から起動できる PySide6 モックアップを用意。
- モダンなダークテーマとカード型レイアウトでダッシュボード/スクリーナー/詳細/バックテストを配置。
- 日本語UIテキストは `src/ipo_analyzer/ui/i18n/ja.py` の辞書で管理し、`get_translator()`
  経由で読み出す。追加言語は同パッケージへモジュール追加する。
- 「データ更新」ボタンは `run_update` を呼び出し、完了時にダッシュボード／スクリーン
  ／バックテスト表示を再描画する。実データ連携時はローディング表示の改善と
  ワーカースレッド化を検討する。
- ルートの `run_ui.py` を使えば `python run_ui.py` でモックが起動するように `src/` をパスへ追加しています。
