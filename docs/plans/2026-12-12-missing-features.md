# Missing Features Implementation Plan

> **For agentic workers:** carried out natively in the build session (the owner asked for building without stops). Steps use checkbox (`- [ ]`) syntax.

**Goal:** Add the eight features RUTE lacked next to large open-source trading projects, without paid data or real money.

**Architecture:** Each feature is a small module with pure functions that tests can call directly, plus a thin FastAPI router and a front-end card in a new `static/insights.js`. Settings go through `rute_db.DEFAULT_SETTINGS` and `trading_api.clean_settings`. New safety rules are trade-checker checks, so manual trades and auto mode both obey them.

**Tech Stack:** Python 3.12, FastAPI, pandas/numpy, SQLite, pytest; TradingView lightweight-charts 5 (Apache-2.0, CDN) in the browser.

**Spec:** gap list given to the owner on 2026-12-12 (items 1-8 below).

## Global Constraints

- Free data and tools only. No paid API.
- Practice money only. Nothing may switch on real-money trading.
- A new check must fail safe: an exception in a check counts as BLOCK (already true in `trade_checker.check_trade`).
- Tuned parameters are used only when they beat the defaults **out of sample**. In-sample wins alone never count.
- Every new setting has a default in `DEFAULT_SETTINGS` and a range in `clean_settings`.
- Tests never touch the internet (the `tests/conftest.py` `_offline` fixture).

## Review Focus

1. A user with no closed trades: protections, performance and the brief must not crash (`test_protections_no_history`, `test_summary_empty`, `test_brief_empty_account`).
2. A symbol typed with odd characters or in lower case in the watchlist or blacklist: reject junk, upper-case the rest (`test_clean_symbol_list`).
3. A CSV cell that starts with `=`, `+`, `-` or `@` opens as a formula in Excel: the export must neutralise it (`test_csv_formula_injection`).
4. Telegram messages from a chat not linked to any user must not show any account data (`test_unknown_chat_gets_only_its_id`).
5. US market holidays and early-close days, including the New Year falling on a Saturday (`test_nyse_holidays_2026_2027`, `test_new_year_saturday_not_observed`).

---

### Task 1: Strategy tuning with walk-forward testing, and custom strategies

**Files:** Modify `strategies.py`, `scanner.py`. Create `strategy_tuning.py`, `custom_strategy.py`, `lab_api.py`. Test `tests/test_f1_tuning.py`.

**Interfaces (produces):**
- Each strategy class: `strategy_id: str`, `DEFAULT_PARAMS = {"rr_ratio": float, "atr_multiplier": float}`, `signals(df) -> pd.Series`, `run(df, cost_pct=0.0, params=None) -> dict`. `run` output is unchanged except for new keys `params` and `tuned`.
- `strategy_tuning.PARAM_GRID = {"rr_ratio": [1.0, 1.5, 2.0, 2.5, 3.0], "atr_multiplier": [1.0, 1.5, 2.0, 2.5]}`
- `strategy_tuning.walk_forward_tune(df, strat, cost_pct, n_folds=4, min_in_sample_trades=10) -> dict` with keys `folds`, `tuned_oos_trades`, `tuned_oos_avg_r`, `default_oos_trades`, `default_oos_avg_r`, `recommended_params`, `verdict` (`"BETTER"` or `"KEEP_DEFAULT"`).
- `BETTER` only when the tuned out-of-sample average beats the default by at least 0.05R, is above 0, and has at least `MIN_BACKTEST_TRADES` trades.
- `strategy_tuning.get_params(symbol, strategy_id) -> dict | None`, `apply(symbol, strategy_id, report)` (raises `ValueError` unless `BETTER`), `clear(symbol, strategy_id)`, `list_overrides() -> dict`.
- `custom_strategy.CONDITIONS` (names below), `validate_spec(spec) -> dict` (raises `ValueError`), `CustomStrategy(spec)` with the same interface as the built-in classes, `load_all() -> list`, `save(spec)`, `delete(strategy_id)`. At most 10 custom strategies. Condition names: `ema_cross_up`, `ema_cross_down`, `close_above_ema`, `close_below_ema`, `rsi_below`, `rsi_above`, `close_below_lower_bb`, `close_above_upper_bb`, `macd_cross_up`, `macd_cross_down`, `bullish_candle`, `bearish_candle`.

- [ ] Write the tests: the refactor keeps old `run()` numbers; walk-forward on random noise returns `KEEP_DEFAULT`; `apply` refuses `KEEP_DEFAULT`; the custom-spec validator rejects unknown conditions; a custom strategy produces signals and a backtest; the scanner uses an override.
- [ ] Watch them fail, implement, watch them pass, run the full suite, commit, push.

### Task 2: Protections (losing streak, cooldown, max drawdown)

**Files:** Create `protections.py`. Modify `trade_checker.py` (add to `CHECKS`), `rute_db.py`, `trading_api.py`. Test `tests/test_f2_protections.py`.

**Settings:** `loss_streak_limit` 3 (int 0-20, 0 = off), `loss_streak_pause_hours` 12 (float 1-168), `symbol_cooldown_hours` 4 (float 0-72), `max_drawdown_pct` 15 (float 0-90, 0 = off).

**Interfaces:** `loss_streak(user_id) -> (int, last_loss_ts | None)`, `peak_and_drawdown(user_id, equity) -> (peak, dd_pct)`, and checks `check_loss_streak`, `check_symbol_cooldown`, `check_drawdown` taking `CheckContext`.

- [ ] Tests: three losses in a row BLOCK until the pause ends; a win resets the streak; a stop-loss on EURUSD blocks EURUSD for 4h but not GBPUSD; a drawdown past the limit BLOCKs and at 70% of it WARNs; no history PASSes.

### Task 3: Telegram daily brief and two-way commands

**Files:** Create `daily_brief.py`, `telegram_bot.py`. Modify `server.py` lifespan, `rute_db.py` (`brief_hour_utc` 6, int -1 to 23, -1 = off), `trading_api.py`. Test `tests/test_f3_telegram.py`.

**Interfaces:** `daily_brief.build_brief(user_id, scan, account, events) -> str`, `daily_brief.due(settings, now_utc, last_sent_day) -> bool`, `telegram_bot.handle_command(text, chat_id) -> str | None` for `/help /status /positions /top /brief /pause /resume`, `telegram_bot.poll_once(token, offset, fetch, send) -> int`.

- [ ] Tests: brief text for an empty account; due only once a day at the hour; unknown chat gets only its own chat id; `/pause` turns the kill switch on; `/status` shows the balance.

### Task 4: Candlestick chart with trade lines

**Files:** Create `chart_api.py`, `static/insights.js`. Modify `static/index.html` (script tags). Test `tests/test_f4_chart.py`.

**Interface:** `GET /api/chart/{symbol}?interval=1h` -> `{candles: [{time:int, open, high, low, close}], setup, positions, trades}` with up to 300 bars and times in Unix seconds, ascending, no duplicates.

### Task 5: Performance page and CSV export

**Files:** Create `performance.py`, add routes to `chart_api.py` (renamed to `insights_api.py`). Test `tests/test_f5_performance.py`.

**Interfaces:** `summarise(trades, starting_balance) -> dict` (`totals`, `equity_curve`, `by_strategy`, `by_market`), `to_csv(trades) -> str`, `ngn_rate() -> float | None` from Yahoo `NGN=X`.

### Task 6: Per-user watchlist and blacklist

**Files:** Create `user_lists.py`. Modify `rute_db.py` (`watchlist`, `blacklist` lists), `trading_api.py`, `server.py` `/api/scan`, `auto_trader.eligible`, `trade_checker` (`check_blacklist`). Test `tests/test_f6_lists.py`.

**Interfaces:** `clean_symbols(list) -> list` (upper-case, `^[A-Z0-9^=._-]{1,20}$`, max 200, de-duplicated), `personalise(scan, settings) -> dict`.

### Task 7: Data health checks and market holidays

**Files:** Create `data_health.py`. Modify `market_hours.py` (`us_market_holidays(year)`, `us_early_close(day)`, closed on holidays and at 13:00 on early-close days; forex closed on 25 Dec and 1 Jan), `scanner.py` (health per market; BAD data is not listed), `trade_checker.py` (`check_data_health`). Test `tests/test_f7_health.py`.

**Interface:** `assess(df, interval, asset_type, now) -> {"ok": bool, "issues": [{"level": "BAD"|"WARN", "code", "message"}]}`.
