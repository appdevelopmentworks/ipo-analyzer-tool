# Scoring & Analytics

## Targets & Horizons
- Default evaluation horizon: 20 trading days
- Supported horizons: 10, 20, 30, 60, 90 trading days (configurable in YAML)
- Base price: IPO first trade day's opening price; fallback to first day with trading print
- Delay return aggregation by +5 trading days when early pricing data is missing (configurable)

## Rule-Based Score (v1)
- Score range: 0–100, clip after applying additive weights
- Illustrative weights:
  - Low offering ratio (OR) bonus +6 to +12; high OR penalty −4
  - Smaller gross proceeds bonus +10 (country-aware thresholds)
  - Positive market week return bonus: + (20 × weekly return)
  - Lockup ≥180 days bonus +5
  - Excessive gap rate (> +60%) penalty −5
- Store scores in `signals` with horizon/base price context and ranking metadata

## Feature Engineering
- Pre-listing features: all information available at book-building decision point (supply, lockup, management, sector, historical market returns)
- Post-listing features: gap rate, early-day returns, volume, intraday volatility (when accessible)
- Separate feature pipelines to prevent data leakage for BB decision models
- Save feature snapshots as JSON for reproducibility (`features_snapshot`)

## Modeling Approach
- Baseline statistical analyses: correlation matrices, OLS, rank correlation
- ML candidates: Gradient boosting (`lightgbm`, `xgboost`) for regression (predict R(T)) or classification (top quantile)
- Use scikit-learn pipelines for preprocessing (standardization, target encoding) when required
- Keep ML optional until dataset matures; rule-based score is MVP default

## Validation Strategy
- Primary: Walk-forward time-series split (training on past periods, validating on future slices)
- Alternative: GroupKFold based on year or market regime for robustness checks
- Evaluate metrics: mean/median return, win rate, quantiles, max drawdown; optionally Sharpe ratio

## Explainability
- Feature importance via permutation importance for tree-based models
- SHAP summaries for LightGBM/XGBoost when performance warrants deeper insights
- Display key drivers in Backtest or Detail views (post-MVP)

## Backtesting Workflow
1. Select policy (e.g., buy at open, hold for horizon)
2. Filter universe (sector, size, country)
3. Compute performance metrics and stratified slices (OR buckets, lockup tiers, market condition terciles)
4. Persist run metadata and metrics JSON to `backtests`
5. Surface results in UI with export option

## Next Steps / Enhancements
- Introduce parameterized scoring profiles (e.g., conservative vs aggressive)
- Add risk-adjusted metrics (beta-adjusted returns, downside deviation)
- Implement scenario testing for varying delayed aggregation windows
- Explore SHAP clustering or partial dependence plots for interpretability
