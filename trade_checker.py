"""
RUTE Trade Checker (Phase 3)

Every trade, picked by hand or taken automatically, passes through check_trade()
before it is placed. Each check returns PASS, WARN or BLOCK with a plain-English
reason:

  BLOCK  the trade is not placed.
  WARN   a person may still go ahead after ticking "I have read the warnings";
         auto mode never accepts warnings.
  PASS   fine.

Checks are small functions so they are easy to read, test and extend. Add one by
writing a function that takes a CheckContext and returns a result, then listing
it in CHECKS.
"""

import re
import math
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

import paper_engine
import rute_db
from market_hours import is_market_open
from rute_config import MIN_BACKTEST_TRADES, cost_pct_for

PASS, WARN, BLOCK = "PASS", "WARN", "BLOCK"
PriceFn = Callable[[str], float]

INTERVAL_SECONDS = {"15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}
MIN_RR = 1.5
MIN_STOP_PCT = 0.05          # stops closer than 0.05% of price are almost certainly noise
NEWS_WINDOW_MIN = 60
MAX_SPREAD_SHARE_OF_RISK = 0.15


def _r(check_id: str, level: str, title: str, message: str) -> Dict[str, str]:
    return {"id": check_id, "level": level, "title": title, "message": message}


@dataclass
class CheckContext:
    user_id: int
    setup: Dict[str, Any]
    live_price: float
    settings: Dict[str, Any]
    account: Dict[str, Any]
    now: float
    price_fn: Optional[PriceFn] = None
    expected_fill: float = 0.0
    sizing: Optional[Dict[str, Any]] = None
    news_events: Optional[List[Dict[str, Any]]] = None   # injected in tests
    spread_fn: Optional[Callable[[str], Optional[float]]] = None
    extra: Dict[str, Any] = field(default_factory=dict)

    @property
    def action(self) -> str:
        return self.setup.get("action", "")

    @property
    def buy(self) -> bool:
        return self.action == "BUY"

    @property
    def asset_type(self) -> str:
        return (self.setup.get("type") or "unknown").lower()

    @property
    def sl(self) -> float:
        return float(self.setup.get("sl") or 0)

    @property
    def tp(self) -> float:
        return float(self.setup.get("tp1") or 0)

    @property
    def entry(self) -> float:
        return float(self.setup.get("entry") or 0)


# ---------------------------------------------------------------
# Account-level checks
# ---------------------------------------------------------------

def check_kill_switch(c: CheckContext):
    if c.settings.get("kill_switch"):
        return _r("kill_switch", BLOCK, "Trading paused", "The kill switch is on. Turn it off in Settings to trade again.")
    return _r("kill_switch", PASS, "Trading enabled", "Kill switch is off.")


def check_allowed_market(c: CheckContext):
    allowed = c.settings.get("allowed_markets") or []
    if c.asset_type not in allowed:
        return _r("allowed_market", BLOCK, "Market type turned off",
                  f"You have turned off {c.asset_type} trading in Settings.")
    return _r("allowed_market", PASS, "Market type allowed", f"{c.asset_type.title()} trading is on.")


def check_blacklist(c: CheckContext):
    symbol = c.setup.get("symbol", "")
    if symbol in (c.settings.get("blacklist") or []):
        return _r("blacklist", BLOCK, "Market hidden",
                  f"You hid {symbol}. Un-hide it in your lists to trade it.")
    return _r("blacklist", PASS, "Market not hidden", f"{symbol} is not on your hidden list.")


def check_broker(c: CheckContext):
    broker = c.settings.get("default_broker", "paper")
    import brokers
    ok, reason = brokers.supports(broker, c.asset_type, c.action)
    if not ok:
        return _r("broker", BLOCK, "Broker cannot take this trade", reason)
    label = "built-in paper account" if broker == "paper" else broker.replace("_", " ")
    return _r("broker", PASS, "Where it goes", f"Practice trade on your {label}.")


def check_daily_loss(c: CheckContext):
    limit_pct = float(c.settings.get("daily_loss_limit_pct", 3.0))
    start = c.account.get("day_start_balance") or c.account.get("balance") or 0
    # Count realised losses AND open trades that are losing (the old bot only counted open trades).
    today = (c.account.get("realized_today") or 0) + min(0.0, c.account.get("unrealized_pnl") or 0)
    limit = start * limit_pct / 100.0
    if start > 0 and -today >= limit:
        return _r("daily_loss", BLOCK, "Daily loss limit reached",
                  f"You are down ${-today:,.2f} today, past your {limit_pct}% limit (${limit:,.2f}). "
                  "No new trades until tomorrow (UTC).")
    if start > 0 and -today >= limit * 0.7:
        return _r("daily_loss", WARN, "Close to daily loss limit",
                  f"You are down ${-today:,.2f} today; the limit is ${limit:,.2f}.")
    return _r("daily_loss", PASS, "Daily loss limit", f"Today ${today:,.2f} of a ${-limit:,.2f} limit.")


def check_max_positions(c: CheckContext):
    n = len(c.account.get("open_positions") or [])
    mx = int(c.settings.get("max_open_positions", 8))
    if n >= mx:
        return _r("max_positions", BLOCK, "Too many open trades",
                  f"You have {n} open trades; your limit is {mx}.")
    return _r("max_positions", PASS, "Open trades", f"{n} of {mx} allowed.")


def check_duplicate(c: CheckContext):
    if any(p["symbol"] == c.setup.get("symbol") for p in c.account.get("open_positions") or []):
        return _r("duplicate", BLOCK, "Already open", "You already have an open trade on this market.")
    return _r("duplicate", PASS, "No duplicate", "No open trade on this market.")


_FX_RE = re.compile(r"^([A-Z]{3})([A-Z]{3})=X$")


def _exposure(symbol: str, action: str, asset_type: str) -> Dict[str, int]:
    """+1 = long that currency/theme, -1 = short. Crypto counts as one theme (they move together)."""
    m = _FX_RE.match(symbol.upper())
    sign = 1 if action == "BUY" else -1
    if m:
        return {m.group(1): sign, m.group(2): -sign}
    if asset_type == "crypto":
        return {"CRYPTO": sign, "USD": -sign}
    us_indices = ("^GSPC", "^DJI", "^IXIC", "^RUT")
    if asset_type == "stock" or symbol in us_indices:
        return {"US_EQUITY": sign}
    return {symbol: sign}


def check_correlation(c: CheckContext):
    """WARN when this trade pushes the same one-way bet (a currency, crypto, US stocks) to the limit."""
    mine = _exposure(c.setup.get("symbol", ""), c.action, c.asset_type)
    totals: Dict[str, int] = {}
    for p in c.account.get("open_positions") or []:
        for k, v in _exposure(p["symbol"], p["action"], (p.get("asset_type") or "").lower()).items():
            totals[k] = totals.get(k, 0) + v
    limit = int(c.settings.get("max_same_currency", 3))
    heavy = [k for k, v in mine.items()
             if abs(totals.get(k, 0) + v) >= limit and abs(totals.get(k, 0) + v) > abs(totals.get(k, 0))]
    if heavy:
        names = ", ".join(heavy)
        return _r("correlation", WARN, "Same bet repeated",
                  f"This adds to trades you already have on {names}. If {names} moves against you, "
                  "they can all lose together.")
    return _r("correlation", PASS, "Spread of risk", "Not stacking the same bet.")


# ---------------------------------------------------------------
# Setup checks
# ---------------------------------------------------------------

def check_market_open(c: CheckContext):
    if not is_market_open(c.asset_type):
        from market_hours import closed_reason
        reason = closed_reason(c.asset_type) or "outside trading hours"
        return _r("market_open", BLOCK, "Market closed", f"This market is closed right now ({reason}).")
    return _r("market_open", PASS, "Market open", "Market is open.")


def check_data_health(c: CheckContext):
    health = c.setup.get("data_health") or {}
    issues = health.get("issues") or []
    if health.get("status") in ("WARN", "BAD") and issues:
        return _r("data_health", WARN, "Price data looks off", " ".join(i["message"] for i in issues[:3]))
    return _r("data_health", PASS, "Price data looks fine", "No problems found in the price data.")


def check_stale(c: CheckContext):
    interval = c.setup.get("interval", "1h")
    secs = INTERVAL_SECONDS.get(interval, 3600)
    gen = c.setup.get("generated_at") or c.now
    age = c.now - gen
    bars = c.setup.get("bars_since_signal")
    signal_age = age + (bars or 0) * secs
    if age > 2 * secs:
        return _r("stale", BLOCK, "Old scan", f"This setup came from a scan {int(age // 60)} minutes ago. Rescan first.")
    if signal_age > 3 * secs:
        return _r("stale", WARN, "Signal is ageing",
                  f"The signal fired about {signal_age / secs:.1f} candles ({interval}) ago; the move may be done.")
    return _r("stale", PASS, "Fresh signal",
              f"Signal {bars if bars is not None else '?'} candle(s) ago, scanned {int(age // 60)} min ago.")


def check_stop_side(c: CheckContext):
    if (c.buy and c.sl >= c.live_price) or (not c.buy and c.sl <= c.live_price):
        return _r("stop_valid", BLOCK, "Stop already hit",
                  "Price is already past the stop-loss, so this trade would lose immediately.")
    return _r("stop_valid", PASS, "Stop-loss", f"Stop-loss at {c.sl:g}.")


def check_stop_distance(c: CheckContext):
    pct = abs(c.live_price - c.sl) / c.live_price * 100
    if pct < MIN_STOP_PCT:
        return _r("stop_distance", BLOCK, "Stop too close",
                  f"The stop is only {pct:.3f}% away; normal price noise would hit it.")
    return _r("stop_distance", PASS, "Stop distance", f"Stop is {pct:.2f}% from price.")


def check_target_side(c: CheckContext):
    if (c.buy and c.tp <= c.live_price) or (not c.buy and c.tp >= c.live_price):
        return _r("target_valid", BLOCK, "Target already reached",
                  "Price is already past the take-profit; the move has happened.")
    return _r("target_valid", PASS, "Take-profit", f"Take-profit at {c.tp:g}.")


def check_entry_drift(c: CheckContext):
    risk = float(c.setup.get("risk") or abs(c.entry - c.sl) or 0)
    if risk <= 0:
        return _r("entry_drift", PASS, "Entry", "No entry distance to compare.")
    moved = (c.live_price - c.entry) if c.buy else (c.entry - c.live_price)
    moved_r = moved / risk
    limit = float(c.settings.get("max_entry_drift_r", 0.5))
    if moved_r > limit:
        return _r("entry_drift", BLOCK, "Price ran away",
                  f"Price already moved {moved_r:.2f}R in the trade's direction since the setup. "
                  "Chasing it means a worse entry than was tested.")
    if moved_r > limit / 2:
        return _r("entry_drift", WARN, "Late entry", f"Price moved {moved_r:.2f}R since the setup.")
    return _r("entry_drift", PASS, "Entry", f"Price within {abs(moved_r):.2f}R of the setup entry.")


def check_rr(c: CheckContext):
    fill = c.expected_fill or c.live_price
    risk = abs(fill - c.sl)
    reward = abs(c.tp - fill)
    rr = reward / risk if risk > 0 else 0
    c.extra["rr_now"] = rr
    if rr < 1.0:
        return _r("reward_risk", WARN, "Poor reward for the risk",
                  f"From here you risk 1 to make {rr:.2f} (after costs).")
    if rr < MIN_RR:
        return _r("reward_risk", WARN, "Low reward for the risk",
                  f"From here you risk 1 to make {rr:.2f}; {MIN_RR} or more is the usual minimum.")
    return _r("reward_risk", PASS, "Reward vs risk", f"Risk 1 to make {rr:.2f} from the current price.")


def check_own_levels(c: CheckContext):
    """Only when the trader moved the stop or target: the strategy's record was earned with its own levels."""
    if not c.setup.get("own_levels"):
        return None
    return _r("own_levels", WARN, "Your own stop and target",
              f"The strategy's backtest used a stop at {float(c.setup['strategy_sl']):g} and a target at "
              f"{float(c.setup['strategy_tp1']):g}. Your levels have no track record, so its win rate and "
              "results do not apply to them.")


def check_backtest(c: CheckContext):
    n = int(c.setup.get("total_trades") or 0)
    avg_r = c.setup.get("avg_r")
    if n < MIN_BACKTEST_TRADES:
        return _r("backtest", WARN, "Not enough history",
                  f"This strategy only had {n} past trades on this market (need {MIN_BACKTEST_TRADES}+). "
                  "Its record means little yet.")
    if avg_r is not None and float(avg_r) <= 0:
        return _r("backtest", WARN, "No proven edge",
                  f"Over {n} past trades this strategy averaged {float(avg_r):+.2f}R after costs: "
                  "it lost money on this market.")
    return _r("backtest", PASS, "Backtest", f"{n} past trades, average {float(avg_r or 0):+.2f}R after costs.")


def check_news(c: CheckContext):
    try:
        import econ_calendar
        events = econ_calendar.upcoming_high_impact(c.setup.get("symbol", ""), c.asset_type,
                                                    NEWS_WINDOW_MIN, now=c.now, events=c.news_events)
    except Exception:
        events = None
    if events is None:
        return _r("news", PASS, "News calendar unavailable",
                  "Could not load the economic calendar; check for big news yourself.")
    if events:
        e = events[0]
        mins = int((e["ts"] - c.now) // 60)
        when = f"in {mins} min" if mins >= 0 else f"{-mins} min ago"
        return _r("news", WARN, "Big news nearby",
                  f"{e['currency']} {e['title']} {when}. Prices can jump past stops around news.")
    return _r("news", PASS, "No big news", f"No high-impact news in the next {NEWS_WINDOW_MIN} minutes.")


def _binance_spread(symbol: str) -> Optional[float]:
    from market_data import _binance_symbol_for
    import requests
    bsym = _binance_symbol_for(symbol)
    if not bsym:
        return None
    try:
        r = requests.get(f"https://api.binance.com/api/v3/ticker/bookTicker?symbol={bsym}", timeout=4)
        if r.status_code != 200:
            return None
        d = r.json()
        bid, ask = float(d["bidPrice"]), float(d["askPrice"])
        return ask - bid if ask > 0 and bid > 0 else None
    except Exception:
        return None


def check_spread(c: CheckContext):
    fn = c.spread_fn or (_binance_spread if c.asset_type == "crypto" else (lambda s: None))
    spread = fn(c.setup.get("symbol", ""))
    risk = abs(c.live_price - c.sl)
    if spread is None:
        cost = c.setup.get("cost_pct", cost_pct_for(c.asset_type))
        return _r("spread", PASS, "Spread", f"Live spread not available for this market; costs estimated at {cost}%.")
    share = spread / risk if risk > 0 else 1
    if share > MAX_SPREAD_SHARE_OF_RISK:
        return _r("spread", WARN, "Wide spread",
                  f"The buy/sell gap ({spread:g}) is {share * 100:.0f}% of your stop distance. Costs eat the trade.")
    return _r("spread", PASS, "Spread", f"Buy/sell gap {spread:g} ({share * 100:.1f}% of stop distance).")


def check_size(c: CheckContext):
    s = c.sizing or {}
    if not s or s.get("qty", 0) <= 0:
        return _r("position_size", BLOCK, "Cannot size trade", "Position size works out to zero.")
    if s.get("capped"):
        return _r("position_size", WARN, "Size reduced",
                  f"Risking {c.settings['risk_pct']}% would need more than {s['leverage_cap']:g}x your balance, "
                  f"so the size was cut. You risk ${s['risk_amount']:,.2f}.")
    return _r("position_size", PASS, "Position size",
              f"{s['qty']:g} units, risking ${s['risk_amount']:,.2f} ({c.settings['risk_pct']}% of balance).")


def check_brain(c: CheckContext):
    """Advice from the Phase 7 brain, when it is trained and switched on. Never blocks on its own."""
    try:
        import brain
        advice = brain.advise(c.setup, c.extra)
    except Exception:
        advice = None
    if not advice:
        return None
    level = WARN if advice.get("verdict") == "SKIP" else PASS
    return _r("brain", level, "RUTE brain", advice.get("message", ""))


import protections  # noqa: E402  (feature 2: losing streak, cooldown, drawdown)

CHECKS: List[Callable[[CheckContext], Optional[Dict[str, str]]]] = [
    check_kill_switch, check_allowed_market, check_blacklist, check_broker, check_market_open, check_daily_loss,
    protections.check_drawdown, protections.check_loss_streak, protections.check_symbol_cooldown,
    check_max_positions,
    check_duplicate, check_data_health, check_stale, check_stop_side, check_stop_distance, check_target_side,
    check_entry_drift, check_rr, check_own_levels, check_size, check_backtest, check_correlation, check_spread, check_news,
    check_brain,
]


# ---------------------------------------------------------------
# Entry points
# ---------------------------------------------------------------

# How far a trader may move the levels, in multiples of the strategy's own risk (entry to stop).
OWN_STOP_R = (0.25, 3.0)
OWN_TARGET_R = (0.25, 10.0)


def apply_own_levels(setup: Dict[str, Any], sl: Optional[float] = None,
                     tp1: Optional[float] = None) -> Dict[str, Any]:
    """A copy of a listed setup with the trader's own stop and/or target. The symbol, direction and entry
    stay the scanner's; the levels must sit on the right side of the entry and within the limits above.
    Raises ValueError with a plain message when they do not."""
    if sl is None and tp1 is None:
        return setup
    entry = float(setup["entry"])
    base_sl, base_tp = float(setup["sl"]), float(setup["tp1"])
    unit = abs(entry - base_sl)
    buy = setup.get("action") == "BUY"
    if unit <= 0:
        raise ValueError("This setup has no stop distance to measure your levels against.")

    def away(price: Optional[float], what: str) -> Optional[float]:
        if price is None:
            return None
        try:
            price = float(price)
        except (TypeError, ValueError):
            raise ValueError(f"The {what} must be a price.")
        if not math.isfinite(price) or price <= 0:
            raise ValueError(f"The {what} must be a price above zero.")
        return price

    sl, tp1 = away(sl, "stop"), away(tp1, "target")
    if sl is not None:
        if (buy and sl >= entry) or (not buy and sl <= entry):
            raise ValueError(f"The stop must be {'below' if buy else 'above'} the entry for a "
                             f"{'buy' if buy else 'sell'}.")
        r = abs(entry - sl) / unit
        if not OWN_STOP_R[0] <= r <= OWN_STOP_R[1]:
            raise ValueError(f"Keep the stop between {OWN_STOP_R[0]:g} and {OWN_STOP_R[1]:g} times the "
                             "strategy's stop distance from the entry.")
    if tp1 is not None:
        if (buy and tp1 <= entry) or (not buy and tp1 >= entry):
            raise ValueError(f"The target must be {'above' if buy else 'below'} the entry for a "
                             f"{'buy' if buy else 'sell'}.")
        r = abs(tp1 - entry) / unit
        if not OWN_TARGET_R[0] <= r <= OWN_TARGET_R[1]:
            raise ValueError(f"Keep the target between {OWN_TARGET_R[0]:g} and {OWN_TARGET_R[1]:g} times the "
                             "strategy's stop distance from the entry.")
    return {**setup, "sl": base_sl if sl is None else sl, "tp1": base_tp if tp1 is None else tp1,
            "tp2": None, "strategy_sl": base_sl, "strategy_tp1": base_tp, "own_levels": True}


def find_listed_setup(symbol: str, strategy_id: Optional[str], action: Optional[str],
                      interval: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Trades are only taken from setups the scanner is currently listing. The browser never sends the symbol's
    entry or direction as numbers; it may only move the stop and target, through apply_own_levels.
    Looks through every candle size, the one on the user's screen first, then the newest scan."""
    import scanner
    found = [s for s in scanner.all_listed_setups()
             if s["symbol"] == symbol and (not strategy_id or s.get("strategy_id") == strategy_id)
             and (not action or s["action"] == action)]
    if interval:
        found.sort(key=lambda s: s.get("interval") != interval)   # stable: newest stays first in each group
    return dict(found[0]) if found else None


def check_trade(user_id: int, setup: Dict[str, Any], live_price: float,
                settings: Optional[Dict[str, Any]] = None,
                account: Optional[Dict[str, Any]] = None,
                price_fn: Optional[PriceFn] = None,
                now: Optional[float] = None,
                news_events: Optional[List[Dict[str, Any]]] = None,
                spread_fn: Optional[Callable[[str], Optional[float]]] = None) -> Dict[str, Any]:
    settings = settings or rute_db.get_settings(user_id)
    account = account or paper_engine.account_summary(user_id, price_fn=price_fn)
    now = time.time() if now is None else now

    if not live_price or live_price <= 0:
        return _finish([_r("live_price", BLOCK, "No live price",
                           "Could not get a live price for this market right now.")], None)
    if setup.get("action") not in ("BUY", "SELL") or not setup.get("sl") or not setup.get("entry") \
            or not setup.get("tp1"):
        return _finish([_r("levels", BLOCK, "Missing levels",
                           "The setup has no valid direction, entry, stop-loss or target.")], None)

    c = CheckContext(user_id=user_id, setup=setup, live_price=live_price, settings=settings,
                     account=account, now=now, price_fn=price_fn, news_events=news_events, spread_fn=spread_fn)
    cost = setup.get("cost_pct")
    cost = float(cost) if cost is not None else cost_pct_for(c.asset_type)
    c.expected_fill = paper_engine._fill_price(c.action, live_price, cost, True)
    c.sizing = paper_engine.size_position(account["balance"], float(settings["risk_pct"]), c.expected_fill,
                                          c.sl, c.asset_type, setup.get("symbol", ""), price_fn)

    checks = [_r("live_price", PASS, "Live price", f"Live price {live_price:g}.")]
    for fn in CHECKS:
        try:
            res = fn(c)
        except Exception as e:  # a broken check must fail safe
            res = _r(fn.__name__, BLOCK, "Check failed", f"A safety check could not run ({type(e).__name__}).")
        if res:
            checks.append(res)
    out = _finish(checks, c.sizing)
    out["expected_fill"] = c.expected_fill
    out["rr_now"] = c.extra.get("rr_now")
    return out


def _finish(checks: List[Dict[str, str]], sizing: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    blocked = any(c["level"] == BLOCK for c in checks)
    warned = any(c["level"] == WARN for c in checks)
    return {
        "checks": checks,
        "sizing": sizing,
        "can_trade": not blocked,
        "needs_ack": (not blocked) and warned,
        "verdict": BLOCK if blocked else (WARN if warned else PASS),
        "summary": {
            "block": sum(1 for c in checks if c["level"] == BLOCK),
            "warn": sum(1 for c in checks if c["level"] == WARN),
            "pass": sum(1 for c in checks if c["level"] == PASS),
        },
    }
