# Live chart, chart timeframes and trade picks: implementation plan

**Goal:** The Analysis chart offers TradingView-style timeframes and moves live; every setup says
whether it is a best pick, a riskier option or not recommended, with plain reasons; a Guide page
explains how to practice trades.

**Architecture:** Chart-only timeframes (1m to 1D) are added to the data layer; scanning and backtests
keep 15m/1h/4h/1d. A small `/api/chart/{symbol}/live` endpoint returns the last few candles with a few
seconds' cache, and the page polls it and updates the last candle in place. A pure `setup_grade.grade()`
labels each setup from numbers the scan already has; the scan sorts by grade.

**Tech stack:** FastAPI, pandas, Binance and Yahoo public candles, Lightweight Charts 5.4.0, plain JS.

## Global constraints
- Paper trading only. Grades never promise profit; every grade lists at least one risk.
- No new paid data. Binance for crypto (real time), Yahoo for the rest (can lag, moves only while the market is open).
- Scanner intervals stay `15m, 1h, 4h, 1d`.

## Review focus
- A market with no candles for a timeframe (Yahoo has no 2h or 4h): build from 1h, else a clear error.
- Live poll returns the same candle again, a newer candle, or nothing: chart must not break or duplicate.
- Setups with no timeframe data (`mtf` is None) still get a grade.
- Unproven or losing strategies must never be a best pick.
- Live polling stops when the page is hidden or another view is open.

### Task 1: chart timeframes in the data layer and `/api/chart`
- `market_data`: `INTERVAL_SECONDS` gains `1m 5m 30m 2h`; Binance map gains them; Yahoo builds 2h/4h from 1h.
- `insights_api.CHART_PERIOD = {1m:1d, 5m:5d, 15m:1mo, 30m:1mo, 1h:6mo, 2h:6mo, 4h:1y, 1d:2y}`.
- Test: `/api/chart/X?interval=5m` and `2h` return candles; `interval=3m` is a 400.

### Task 2: live endpoint
- `market_data.get_recent_candles(symbol, interval, bars=3)`: short cache (5 s Binance, 10 s Yahoo).
- `GET /api/chart/{symbol}/live?interval=` returns `{candles: [...last 3]}`.
- Test: returns at most 3 ascending candles; bad interval is a 400.

### Task 3: grades
- `setup_grade.grade(setup, min_trades) -> {"level": "best"|"riskier"|"avoid", "why": [...], "risks": [...]}`.
- best: proven, avg R >= 0.10, profit factor >= 1.2, data health not BAD, higher timeframes not against the trade.
- riskier: proven and avg R > 0 but misses one of the best rules.
- avoid: unproven, or avg R <= 0, or data health BAD.
- Scanner sorts best, riskier, avoid, then by score. Tests for each rule and for `mtf` None.

### Task 4: front end
- Analysis: timeframe buttons, live polling every 5 s, price header follows the live price, candle countdown,
  analysis numbers refresh after each scan without redrawing the chart.
- Setups: summary line and cards grouped by grade, each with its reasons and risks.
- Guide page in the sidebar and phone More sheet.
- Browser check at desktop and phone sizes, full tests, commit, push.
