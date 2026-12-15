# RUTE build status

Last updated 2026-12-14.

The public repository is `Tboy-06/RUTE-Trading`: one clean history, no local data, no
third-party screenshots. The old private repository `Tboy-06/RUTE` keeps the phase-by-phase
history and is no longer updated.

## Built and tested

| Part | What |
|---|---|
| Phase 0 | Local setup, launchers, plan |
| Phase 1 | Honest scanner: R after costs, 20-trade minimum, closed candles, matching live/backtest levels, market hours |
| Phase 2 | Paper trading engine, "Practice trade" button, Paper trading page |
| Phase 3 | Trade checker, risk settings panel, free news calendar |
| Phase 4 | Logins, admin, users, sessions, lockout, protected API |
| Phase 5 | Practice brokers (Alpaca paper, Binance testnet, MT5 demo), encrypted keys, auto mode, kill switch, Telegram alerts |
| Phase 7 | Brain: walk-forward tested, on only when it beats "take every setup" |
| Strategy Lab | Walk-forward tuning of each strategy per market (applied only when it clearly beats the normal settings), and your own strategies built from 12 conditions |
| Protections | Pause after a losing streak, cooldown on a market after a loss on it, stop at a maximum drawdown |
| Telegram | Daily brief at the hour you pick, and commands: /status /positions /top /brief /pause /resume |
| Charts | Candlestick chart with the setup's entry, stop and target, your open trade, and your past entries and exits. The chart library (TradingView Lightweight Charts 5.4.0, Apache 2.0) ships in `static/vendor`, so charts work offline |
| Performance | Win rate, average R, profit factor, worst drop, balance curve, results by strategy and market type, Naira view, CSV export |
| Your lists | Star markets to show them first, hide markets so they are never shown or traded |
| Data checks | NYSE holidays and early closes, forex closed on 25 Dec and 1 Jan; bad price data is skipped and doubtful data gets a warning |
| Live chart | Candle sizes 1m, 5m, 15m, 30m, 1h, 2h, 4h and 1D like TradingView; the last candle updates every 5 seconds with a countdown to its close; times in your time zone; the market's numbers are checked again after every scan |
| Trade picks | Every setup is graded best pick, riskier option or not recommended, with the reasons it could work and what can go wrong; a Guide page explains how to practise a trade |
| Scan per candle size | Each candle size keeps its own scan; switching sizes never shows another size's setups, and a background scan gives way to the size on screen. The page says when it cannot reach RUTE and counts down by the clock, so a background tab is never half an hour behind |
| Always scanning | A keeper keeps the 1 hour scan fresh, and any candle size a page asked for in the last 15 minutes, with no page open, so auto mode, Telegram, the daily brief and the journal never sit on an old scan |
| Honest backtests | A gap past the stop exits at the gap's open (it can lose more than 1R); gaps past the target are not credited |
| Interface | Rebuilt on the Astryx design system (React) with RUTE's own theme (harbour glass: frosted panels over a night sky whose light follows the VIX mood and each trade check's verdict, paper accent, Atkinson Hyperlegible) and an R ruler on every setup: sidebar with Setups, Markets, Analysis, Strategy lab, Paper trading, Journal, Settings and Guide; a drawer on phones. Source in `web/`, built pages committed in `static/` so running RUTE needs no Node. Ctrl+K quick find for any market, page or common action; sortable Markets columns with a 24-candle trend line per market; a balance curve that is green above the starting balance and red below. In the trade box you can drag the stop and target on the R ruler (or use the arrow keys); the server accepts them only on the right side of the entry, within 0.25 to 3 (stop) and 0.25 to 10 (target) times the strategy's stop distance, reruns every check on them and warns that the backtest used the strategy's levels. The check's verdict leads the trade box as a ring of checks passed with one plain line; pages slide in from the side you move towards; the candle size is a sliding glass switch on wide screens; controls are 40 to 44px under a finger |

259 automated tests, all offline. The trade checker now runs 24 checks.

Phase 6 (forward-testing) is not code: it is the journal collecting real results while RUTE runs.
It needs at least 4 weeks of running time, and the brain needs 300 closed setups.

## What the first full scan showed

Of 1,080 strategy-and-market backtests, 1,031 had enough trades to count. Only 258 of those made
money after costs. Every strategy averaged a loss on crypto. The scanner says this on each
setup instead of hiding it. Tuning tests on real data (EURUSD MACD, S&P 500 liquidity sweep) both
came back "keep the normal settings": the tuned versions were not clearly better.

## Needs you

### Do before using it
1. **Create the admin account.** Open http://localhost:8080 on the laptop. Use a strong password
   you do not use anywhere else.
2. **Licence for the public repo.** It has none, so by default others may read it but not reuse
   it. Add one (for example MIT) only if you want people to reuse the code.

### Optional: free practice accounts (only you can create these)
3. **Alpaca paper:** sign up at alpaca.markets with an email, open the Paper account, generate an
   API key ID and secret. Paste them in Paper Trading > Where trades go.
4. **Binance Spot Testnet:** log in at testnet.binance.vision with GitHub, generate an HMAC key.
5. **MT5 demo:** install MetaTrader 5, open a demo account with any broker, then run
   `venv\Scripts\pip install MetaTrader5`. Enter the account number, password and server.
6. **Telegram:** create a bot with @BotFather and paste its token (admin box). Send the bot
   `/start`; it replies with your chat id. Put that in Risk settings. The daily brief comes at
   the hour set there (6 UTC = 7am Lagos; -1 turns it off).

### Your trading knowledge
7. **Default risk settings.** 1% risk per trade, 3% daily loss limit, 8 open trades, stop to
   breakeven at +1R, trailing off, block if price ran 0.5R past entry. Protections: pause 12
   hours after 3 losses in a row, 4-hour cooldown on a market after a loss there, stop at a 15%
   drawdown. Auto mode: score 10+, 5 trades a day. Change them if they do not fit how you trade.
8. **The strategies.** Most lose after costs. Use the Strategy Lab to test tuned settings or your
   own rules; only apply what it says is clearly better.
9. **Who gets accounts.** Self sign-up is closed. Add people as admin, or open sign-up.

### Legal, before anyone else uses it or money is involved
10. Under Nigeria's Investments and Securities Act 2025, giving trade signals or running trades
    for other people can need SEC registration, and digital-asset activity has its own rules
    (ARIP). Keep RUTE as private practice until a lawyer has looked at it. Details are in
    `IMPLEMENTATION_PLAN.md`.

### Check for yourself
11. Take a few paper trades and watch them close on the Paper trading page and its Performance card.
12. Known limits:
    - Stops only work while the laptop runs RUTE. Alpaca stock trades are the exception: their
      stop and target sit at Alpaca.
    - Unplanned exchange closures (days of mourning, storms) are not known in advance.
    - Tuned settings are saved per market and strategy, not per candle size.
    - Naira amounts use today's rate for every trade, not the rate on the day of each trade.
    - The trade check takes 2 to 4 seconds on this connection.
    - The `/api/tunnel` phone link counts everyone as one address for the login lockout.
13. The private repo `Tboy-06/RUTE` still has an old `rute_app.db` in its history (a test paper
    trade, no passwords or keys). The public repo does not. Purging it is optional.
14. Optional: clean up the old `aremu2006/rute-ai-trading-bot` repo.
