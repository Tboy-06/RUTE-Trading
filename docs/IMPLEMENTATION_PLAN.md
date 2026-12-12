# RUTE: Implementation Plan

**Goal:** one system that scans forex, crypto and stocks, lists every setup it finds, and lets any user pick any trade (paper first). A trade checker inspects each trade before it goes through.

**Rules for this plan**
- **₦0 budget.** Only free data, free tools and free paper accounts.
- **Runs on your laptop.** A server comes later, when there's money for it.
- **Paper trading first.** Real money stays switched off in the code until you decide otherwise.
- **One codebase.** Build on the **RUTE-Scanner** repo. Use the old bot repo only to copy pieces from.
- **Every phase ends with something that runs.** No phase is "done" until you've seen it working.

---

## The shape of the system

```
 EYES (Scanner)            CHECKER                HANDS (Execution)
 ───────────────           ──────────             ─────────────────
 Free market data   ──►    Is this trade    ──►   Built-in paper account
 4 strategies              still valid and        or a free broker
 Timeframe check           safe for THIS          paper account
 Ranked trade list         user?                  (Alpaca / Binance
       │                                           testnet / MT5 demo)
       ▼                                                  │
 Trade journal  ◄─────────────────────────────────────────┘
       │
       ▼
 BRAIN (later): learns from the journal which setups to trust
```

The scanner runs **once** and every user sees the same list. That's why the number of trades and users isn't capped: more users doesn't mean more scanning.

---

## Free stack (costs ₦0)

| Need | Free option | Notes |
|---|---|---|
| Crypto prices | Binance public API | No key needed. The Scanner already uses it. |
| Stock prices | Yahoo Finance (unofficial) and Alpaca's free IEX feed | Yahoo can rate-limit, so keep the caching |
| Forex prices | Yahoo (`EURUSD=X` etc.) and an MT5 demo account feed | MT5 demo accounts are free from most brokers |
| Paper trading for everyone | **Built-in paper engine** (Phase 2) | Users need no broker account at all |
| Stock paper broker | Alpaca paper account | Open to anyone worldwide with just an email |
| Crypto paper broker | Binance Spot Testnet / Demo Trading | Separate keys; data resets now and then |
| Forex paper broker | MT5 demo account (optional) | OANDA's practice API may not be open to Nigeria. Unconfirmed. |
| Alerts | Telegram bot | Free |
| Phone access | Cloudflare quick tunnel | Free. Already in the Scanner. |
| Everything else | Python, FastAPI, SQLite, scikit-learn | Free |

---

## Phase 0: Get it running again (1–2 days)

1. Create a project folder on the laptop (e.g. `C:\RUTE`).
2. Clone **RUTE-Scanner** into it. Clone **rute-ai-trading-bot** next to it, **as a reference only**.
3. Install Python 3.11+, make a virtual environment, and write a `requirements.txt` for the Scanner (it doesn't have one yet).
4. Run `server.py` and open `http://localhost:8080`. Check each of the 15 endpoints responds.
5. Turn on **two-factor authentication** on GitHub (it's off right now).

**Done when:** the Scanner dashboard runs on your laptop again and shows live setups.

---

## Phase 1: Make the scanner honest (about 1 week)

The trade list is what people will pick from, so its numbers have to mean something.

1. **Minimum trades rule.** A strategy needs at least ~20 backtest trades before its win rate counts. Under that, show "not enough history" instead of a percentage. (Right now one lucky trade shows as 100% and ranks near the top.)
2. **Longer history.** Backtest the 1h timeframe over 3–6 months, not 1 month.
3. **Rank by R, not win rate.** 1R = the amount risked. Show the **average R per trade** (e.g. +0.3R), and subtract an estimate for spread and fees.
4. **Better journal.** Record each setup's ID, strategy, asset type, timeframe agreement, VIX, time of day, and the **result in R**. This becomes the brain's training data later.
5. **Market hours.** Don't list stock setups when the market is closed, or forex on Saturdays.

**Done when:** every setup on the list shows its trade count and average R, and the journal records all of the fields above.

---

## Phase 2: Built-in paper trading and a "Take trade" button (about 1 week)

1. **Paper engine.** A virtual account (e.g. $10,000) that fills orders at the live price and tracks stop-loss, take-profit, breakeven and trailing stops. It shows profit and loss in $ and R.
2. **"Take this trade" button** on every setup. The trade goes through the checker (Phase 3), then into the paper account.
3. **Positions page** (open trades) and **history page** (closed trades and stats).

**Done when:** you can click any setup and watch it run to TP or SL on paper.

---

## Phase 3: The trade checker (1–2 weeks). The most important new piece.

Every trade, whether picked by hand or taken automatically, goes through these checks first. Each check returns **PASS**, **WARN** (the user can still go ahead) or **BLOCK**, with a plain-English reason.

| Check | Result if it fails |
|---|---|
| Price has already moved past the entry by more than X% | BLOCK |
| Setup is older than its timeframe allows (stale) | BLOCK |
| Stop-loss missing, on the wrong side, or closer than the spread | BLOCK |
| Market closed | BLOCK |
| Position too big for the balance or the user's risk setting | BLOCK |
| User's daily loss limit already hit | BLOCK |
| Same symbol already open (duplicate) | BLOCK |
| Spread unusually wide right now | WARN |
| High-impact news within the next 30 minutes | WARN |
| Strategy has too few backtest trades | WARN |
| Risk/reward below 1.5 | WARN |
| Too many open trades that move together (e.g. 4 USD pairs) | WARN |

- Each check is a small, separate function with its own tests.
- The user sees the reason, e.g. *"Blocked: price is already 0.8% past entry."*

**Done when:** every check has tests, and taking a trade shows the check results.

---

## Phase 4: Users, local first (about 1 week)

1. Simple login: username and password, stored hashed with `argon2` or `bcrypt`.
2. Each user has their own paper account, settings (risk %, daily loss limit, which markets), positions and history.
3. You are the admin.
4. **Security before the Cloudflare tunnel:** every endpoint requires login, login attempts are rate-limited, and no keys are ever sent to the browser.

**Done when:** two different logins see two separate paper accounts.

---

## Phase 5: Free broker paper accounts and auto mode (about 2 weeks)

Copy these from the bot repo, cleaned up:

1. `broker_interface.py`, then **Alpaca** (paper endpoint) and **CCXT** (pointed at the Binance testnet). Add **MT5** (demo account) for forex if you want it.
2. **Broker keys are encrypted** using `cryptography`, with the master key in Windows Credential Manager via `keyring`. They're never stored in plain files.
3. The risk rules from `auto_trader.py`, with **the daily-loss bug fixed**: count losses from trades already closed, not only open ones.
4. The **kill switch** and **Telegram alerts**.
5. **Auto mode** (off by default, per user): automatically take setups above the user's chosen score. They still go through the checker.

**Done when:** a trade picked in the dashboard appears in your Alpaca or Binance testnet paper account.

---

## Phase 6: Let it run and collect data (4+ weeks, in the background)

- Leave the Scanner and paper trading running on the laptop.
- Once a week, check the journal: average R per strategy, per market and per time of day.
- Fix whatever looks wrong. No new features in this phase.

---

## Phase 7: The mini brain (after roughly 300+ closed journal setups)

1. Train a **small** model (logistic regression or a small gradient-boosting model, both from free scikit-learn) on the journal: the setup details go in, the result in R comes out.
2. **Test it fairly:** train on older weeks and test on newer weeks it never saw.
3. Compare it with the **baseline** of taking every setup. It only gets switched on if it clearly beats the baseline.
4. Its output is **advice**: "trust", "skip" or "smaller size", shown next to each setup. Users can still pick any trade; auto mode can follow the advice.
5. Retrain monthly, and keep the old model if the new one is worse.

---

## Phase 8: Later, when there's money and the legal side is sorted

- Move to a server or VPS so it runs 24/7.
- Use paid market data if free feeds can't keep up with the number of users.
- Real money, only after months of good paper results and a legal check.
- Public launch (see the legal notes below).

---

## Cleanup: what doesn't come over from the old bot

- The whole ML stack (DQN, PPO, LSTM, elite ensemble, 7 saved models, the price CSVs)
- The "reasoning engine" (thought logger, self-improvement)
- The Chrome extension and website auto-clicking (`content.ts`, `human_click.ts`, `resilience_engine.ts`)
- The bot's duplicate scanner and backtester
- The extra `.bat` launchers
- Junk: `BIT244.tmp` (29 MB), `.bak` files, logs, `.claude/settings.local.json`

Keep `MEMORY.md`, `CHANGES.md` and the audit document as history.

---

## Legal notes for Nigeria (not legal advice; confirm with SEC Nigeria or a lawyer)

**What the law says**
- **Investments and Securities Act 2025** (in force from March 2025): you can't carry on investments and securities business without registering with the SEC. The minimum fine is ₦5,000,000. An "investment adviser" is someone who, as a business, advises others about securities or publishes analysis or reports about them.
- **Crypto:** the 2025 Act treats digital assets as securities. Crypto exchanges and service providers must register with the SEC, and the capital requirements run to hundreds of millions of naira. New 2026 rules have been proposed but not yet adopted.
- **Online forex platforms:** running one without SEC registration is now an offence. The SEC's draft forex rules were under review as of November 2026.

**What that means for RUTE**

| Situation | Risk |
|---|---|
| You build and use it yourself, on your laptop, paper trading | ✅ Fine |
| Friends try it free, paper only, presented as a learning tool, no promises | 🟡 Low, but a grey area. Keep it free and clearly educational. |
| Charging people for signals or access | 🔴 Probably needs SEC registration as an investment adviser |
| Other people's real money trading through it, or you holding their money or keys | 🔴 Probably needs registration, and more capital for crypto or forex |
| Promising returns ("80% win rate", "guaranteed") | ❌ Don't, ever |

**Practical rules until you've had proper advice**
- Paper trading only for anyone other than you.
- Never hold anyone's money. Users connect their own broker accounts.
- Put a clear "educational, not financial advice" notice in the app.
- Before charging or going public, contact the SEC. Its regulatory incubation programme (ARIP) exists for new fintech projects.
- Read each broker's API terms (Alpaca, Binance) before building on them.
