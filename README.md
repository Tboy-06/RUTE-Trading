# RUTE Trading

RUTE scans about 270 markets (crypto, forex, US stocks, indices, commodities), backtests four
strategies on each one, and lists every live setup. Anyone with an account can pick a setup and
take it as a **practice trade**. Before any trade goes through, RUTE runs 24 checks and tells you,
in plain words, what is wrong with it.

It runs on your own laptop, uses only free data, and never touches real money.

> Practice trading only. Nothing here is financial advice. Most of the strategies do **not** make
> money after costs on most markets; the dashboard says so on every setup.

## What it does

- **Honest scanner.** Backtests report results in R (1R = the distance from entry to stop), after
  trading costs. A strategy needs at least 20 past trades on a market before it counts as
  "proven". Setups are ranked by average R, not win rate. Signals come from finished candles only,
  and the live stop and target are the ones the backtest tested. Closed markets (including NYSE
  holidays and early closes) are not listed, and markets whose free data looks broken are skipped.
- **Trade checker.** Every trade, manual or automatic, gets PASS / WARN / BLOCK on: kill switch,
  market type allowed, market not hidden by you, broker can trade it, market open, daily loss limit
  (realised and open losses), maximum drawdown, losing streak, cooldown after a loss on that market,
  max open trades, duplicate, price data quality, stale scan, stop already hit or too close, target already
  reached, price ran away from the entry, reward vs risk, position size, backtest record,
  stacking the same bet, spread, high-impact news in the next hour, and brain advice.
- **Paper trading.** $10,000 of play money per user, fills at the live price with costs charged
  both ways, stop / target / breakeven / trailing stop watched every 15 seconds, results in $ and R.
- **Practice brokers (optional, free).** Alpaca paper (US stocks, crypto), Binance Spot Testnet
  (crypto), MetaTrader 5 demo (forex, gold). Each adapter only talks to the practice address and
  refuses anything else. API keys are encrypted; the master key sits in Windows Credential Manager.
- **Auto mode (off by default).** Takes only proven, positive-edge setups whose checks all pass with
  no warnings, up to a daily cap.
- **Kill switch** that blocks new trades, turns auto mode off and closes everything.
- **Strategy Lab.** Walk-forward tuning of each strategy per market: tuned settings are offered
  only when they clearly beat the normal ones on data the tuner never saw. Build your own
  strategies from 12 conditions and backtest them on any market.
- **Charts.** Candlestick charts ([TradingView Lightweight Charts](https://github.com/tradingview/lightweight-charts),
  Apache-2.0) with the setup's entry, stop and target, your open trade and your past trades.
  The library ships with RUTE (`web/public/vendor`, built into `static/vendor`) with its license, so charts work without internet.
  Candle sizes from 1 minute to daily, and the last candle moves live (every 5 seconds).
- **Trade picks.** Each setup is graded best pick, riskier option or not recommended, with plain
  reasons for and against. The Guide page explains how to practise a trade.
- **Performance.** Win rate, average R, profit factor, worst drop, balance curve, results by
  strategy and market type, in dollars or Naira, and a CSV export of every trade.
- **Your lists.** Star markets to see them first; hide markets so they are never shown or traded.
- **Telegram.** Alerts when trades open and close, a daily brief, and commands (/status,
  /positions, /top, /brief, /pause, /resume). Commands never open trades.
- **Accounts.** Admin account created on first run; scrypt-hashed passwords; HttpOnly session
  cookies; lockout after 5 wrong passwords; every API call needs a login.
- **Interface.** Built with React and the [Astryx](https://www.npmjs.com/package/@astryxdesign/core) design system,
  with RUTE's own theme: harbour blue, paper as the accent, and the Atkinson Hyperlegible typeface so prices
  and tickers cannot be misread. Every setup shows an R ruler: risk and reward on one scale. The built pages are committed in `static/`, so running RUTE needs no Node;
  `web/README.md` says how to change and rebuild them.
- **Brain (advice only).** A small model trained on RUTE's own forward-test journal. It stays off
  until there are 300 closed setups, and switches on only if, on data it never trained on, the
  setups it picks clearly beat taking every setup.

## Setup

Needs Python 3.10 or newer (tested on 3.12) on Windows.

```powershell
python -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt
```

Optional: `winget install Cloudflare.cloudflared` for phone access over mobile data.

## Run

- **This laptop only (recommended):** double-click `start_scanner.bat`, then open
  http://localhost:8080 and create the admin account.
- **Phone on the same Wi-Fi:** `start_scanner_phone.bat`. Create the admin account on the laptop
  first. The connection is plain http, so use it only on a network you trust.

## Tests

```powershell
venv\Scripts\python.exe -m pip install -r requirements-dev.txt
venv\Scripts\python.exe -m pytest -q tests
```

All tests run offline.

## Where things are

| File | What it does |
|---|---|
| `scanner.py`, `strategies.py`, `market_data.py` | Scan, backtests, data |
| `trade_checker.py`, `protections.py` | The 24 checks |
| `paper_engine.py` | Paper account, sizing, stop/target monitor |
| `brokers.py`, `broker_*.py` | Practice broker adapters and routing |
| `auto_trader.py`, `risk_controls.py` | Auto mode, kill switch |
| `auth.py`, `auth_api.py` | Logins and users |
| `secrets_store.py` | Encrypted keys |
| `strategy_tuning.py`, `custom_strategy.py`, `lab_api.py` | Strategy Lab |
| `performance.py`, `user_lists.py`, `insights_api.py` | Performance, lists, chart data |
| `daily_brief.py`, `telegram_bot.py` | Telegram brief and commands |
| `market_hours.py`, `data_health.py` | Holidays, trading hours, data checks |
| `brain.py` | The brain |
| `trade_journal.py` | Forward-test journal (the brain's training data) |
| `docs/IMPLEMENTATION_PLAN.md` | The plan, including the Nigerian legal notes |
| `docs/STATUS.md` | What is built and what still needs you |

Local data (`rute_app.db`, `trade_journal.db`, `brain_models/`) stays on the laptop and is not
committed.
