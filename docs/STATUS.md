# RUTE build status

Last updated 2026-12-12.

## Built and tested

| Phase | What | Branch |
|---|---|---|
| 0 | Local setup, launchers, plan | `phase-0/setup` |
| 1 | Honest scanner: R after costs, 20-trade minimum, closed candles, matching live/backtest levels, market hours | `phase-1/honest-scanner` |
| 2 | Paper trading engine, "Take trade" button, Paper Trading tab | `phase-2/paper-trading` |
| 3 | Trade checker (19 checks), risk settings panel, free news calendar | `phase-3/trade-checker` |
| 4 | Logins, admin, users, sessions, lockout, protected API | `phase-4/users` |
| 5 | Practice brokers (Alpaca paper, Binance testnet, MT5 demo), encrypted keys, auto mode, kill switch, Telegram | `phase-5/brokers-risk` |
| 7 | Brain: walk-forward tested, on only when it beats "take every setup" | `phase-7/brain` |

`main` has everything. 99 automated tests, all offline.

Phase 6 (forward-testing) is not code: it is the journal collecting real results while RUTE runs.
It needs at least 4 weeks of running time, and the brain needs 300 closed setups.

## What the first full scan showed

Of 1,080 strategy-and-market backtests, 1,031 had enough trades to count. Only 258 of those made
money after costs. Every strategy averaged a loss on crypto. The scanner now says this on each
setup instead of hiding it.

## Needs you

### Do before using it
1. **Create the admin account.** Open http://localhost:8080 on the laptop. Use a strong password
   you do not use anywhere else.
2. **Turn on two-factor login on GitHub** (Settings > Password and authentication).
3. **Decide whether `Tboy-06/RUTE` stays private.** It is private now.

### Optional: free practice accounts (only you can create these)
4. **Alpaca paper:** sign up at alpaca.markets with an email, open the Paper account, generate an
   API key ID and secret. Paste them in Paper Trading > Where trades go.
5. **Binance Spot Testnet:** log in at testnet.binance.vision with GitHub, generate an HMAC key.
6. **MT5 demo:** install MetaTrader 5, open a demo account with any broker, then run
   `venv\Scripts\pip install MetaTrader5`. Enter the account number, password and server.
7. **Telegram alerts:** create a bot with @BotFather and paste its token (admin box). Each user
   messages the bot once and puts their chat id in Risk settings.

### Your trading knowledge
8. **Default risk settings.** 1% risk per trade, 3% daily loss limit, 8 open trades, stop to
   breakeven at +1R, trailing off, block if price ran 0.5R past entry. Auto mode: score 10+,
   5 trades a day. Change them if they do not fit how you trade.
9. **The strategies.** Most lose after costs. Decide which to keep, tune or replace; your own
   setups can be added as a fifth strategy.
10. **Who gets accounts.** Self sign-up is closed. Add people as admin, or open sign-up.

### Legal, before anyone else uses it or money is involved
11. Under Nigeria's Investments and Securities Act 2025, giving trade signals or running trades
    for other people can need SEC registration, and digital-asset activity has its own rules
    (ARIP). Keep RUTE as private practice until a lawyer has looked at it. Details are in
    `IMPLEMENTATION_PLAN.md`.

### Check for yourself
12. Take a few paper trades and watch them close in the Paper Trading tab.
13. Known limits:
    - Market holidays are not modelled.
    - Stops only work while the laptop runs RUTE. Alpaca stock trades are the exception: their
      stop and target sit at Alpaca.
    - The trade check takes 2 to 4 seconds on this connection.
    - The `/api/tunnel` phone link counts everyone as one address for the login lockout.
14. `rute_app.db` was committed once in Phase 2 and removed in the next commit. At that point it
    held only a test paper trade, no passwords or keys. It is still in git history. Purging it is
    optional.
15. Optional: clean up the old `aremu2006/rute-ai-trading-bot` repo.
