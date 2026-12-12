"""
RUTE Paper Trading Engine (Phase 2)

A virtual account per user. Orders fill at the live price, with half the
round-trip trading cost applied on entry and half on exit, so results are not
flattering. Stops and targets are watched by a background monitor that checks
live prices every few seconds; it also moves the stop to breakeven and trails it
when the user's settings say so.

Limitations (on purpose, for now):
- Prices are checked every MONITOR_INTERVAL seconds, not tick by tick; a stop can
  fill a little worse than its level in a fast market (the exit uses the price seen).
- Futures contract sizes are not modelled: quantities are plain units of price.
- Stops only work while RUTE is running.
"""

import json
import logging
import re
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

import rute_db
from rute_config import cost_pct_for

logger = logging.getLogger("paper_engine")

STARTING_BALANCE = 10_000.0
MONITOR_INTERVAL = 15  # seconds

# Maximum position value as a multiple of the balance, per market type.
LEVERAGE_CAP = {"crypto": 1.0, "stock": 1.0, "index": 5.0, "commodity": 5.0, "forex": 20.0}

PriceFn = Callable[[str], float]

# Broker-specific closers register here (Phase 5). Signature: (position_dict, price) -> fill price or None.
CLOSERS: Dict[str, Callable[[Dict[str, Any], float], Optional[float]]] = {}
# Event listeners (Telegram etc.). Signature: (event_name, payload_dict) -> None
LISTENERS: List[Callable[[str, Dict[str, Any]], None]] = []

_LOCK = threading.RLock()


def _emit(event: str, payload: Dict[str, Any]) -> None:
    for fn in list(LISTENERS):
        try:
            fn(event, payload)
        except Exception as e:  # a broken listener must never break trading
            logger.warning(f"listener failed for {event}: {e}")


def _default_price(symbol: str) -> float:
    from market_data import get_live_price
    return get_live_price(symbol)


# ---------------------------------------------------------------
# Currency conversion (P&L in USD)
# ---------------------------------------------------------------

_FX_RE = re.compile(r"^([A-Z]{3})([A-Z]{3})=X$")


def usd_per_quote_unit(symbol: str, price: float, price_fn: Optional[PriceFn] = None) -> float:
    """How many USD one unit of the quote currency is worth (1.0 for USD-quoted markets)."""
    m = _FX_RE.match(symbol.upper())
    if not m:
        return 1.0
    base, quote = m.groups()
    if quote == "USD":
        return 1.0
    if base == "USD":
        return 1.0 / price if price > 0 else 0.0
    price_fn = price_fn or _default_price
    direct = price_fn(f"{quote}USD=X")
    if direct and direct > 0:
        return direct
    inverse = price_fn(f"USD{quote}=X")
    return 1.0 / inverse if inverse and inverse > 0 else 0.0


# ---------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------

def ensure_account(user_id: int, starting_balance: float = STARTING_BALANCE) -> Dict[str, Any]:
    conn = rute_db.connect()
    row = conn.execute("SELECT * FROM paper_accounts WHERE user_id = ?", (user_id,)).fetchone()
    if not row:
        conn.execute(
            "INSERT INTO paper_accounts (user_id, starting_balance, cash_balance, created_at) VALUES (?, ?, ?, ?)",
            (user_id, starting_balance, starting_balance, int(time.time())))
        conn.commit()
        row = conn.execute("SELECT * FROM paper_accounts WHERE user_id = ?", (user_id,)).fetchone()
    conn.close()
    return dict(row)


def reset_account(user_id: int, starting_balance: float = STARTING_BALANCE) -> Dict[str, Any]:
    """Closes nothing at a broker: only for the built-in paper account."""
    conn = rute_db.connect()
    conn.execute("DELETE FROM positions WHERE user_id = ? AND broker = 'paper'", (user_id,))
    conn.execute("DELETE FROM paper_accounts WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()
    return ensure_account(user_id, starting_balance)


def _today_start_ts() -> int:
    now = datetime.now(timezone.utc)
    return int(datetime(now.year, now.month, now.day, tzinfo=timezone.utc).timestamp())


def open_positions(user_id: Optional[int] = None) -> List[Dict[str, Any]]:
    conn = rute_db.connect()
    if user_id is None:
        rows = conn.execute("SELECT * FROM positions WHERE status = 'OPEN'").fetchall()
    else:
        rows = conn.execute("SELECT * FROM positions WHERE status = 'OPEN' AND user_id = ?", (user_id,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def position_history(user_id: int, limit: int = 100) -> List[Dict[str, Any]]:
    conn = rute_db.connect()
    rows = conn.execute(
        "SELECT * FROM positions WHERE user_id = ? AND status = 'CLOSED' ORDER BY closed_at DESC LIMIT ?",
        (user_id, int(limit))).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_position(position_id: int) -> Optional[Dict[str, Any]]:
    conn = rute_db.connect()
    row = conn.execute("SELECT * FROM positions WHERE id = ?", (position_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def unrealized_pnl(pos: Dict[str, Any], price: float, price_fn: Optional[PriceFn] = None) -> float:
    direction = 1 if pos["action"] == "BUY" else -1
    conv = usd_per_quote_unit(pos["symbol"], price, price_fn)
    return (price - pos["entry_price"]) * pos["qty"] * direction * conv


def account_summary(user_id: int, price_fn: Optional[PriceFn] = None, with_prices: bool = True) -> Dict[str, Any]:
    price_fn = price_fn or _default_price
    acct = ensure_account(user_id)
    positions = open_positions(user_id)
    unreal = 0.0
    for p in positions:
        price = price_fn(p["symbol"]) if with_prices else (p.get("last_price") or p["entry_price"])
        if price and price > 0:
            p["last_price"] = price
            p["unrealized_pnl"] = round(unrealized_pnl(p, price, price_fn), 2)
            risk_per_unit = abs(p["entry_price"] - p["initial_sl"])
            direction = 1 if p["action"] == "BUY" else -1
            p["unrealized_r"] = round((price - p["entry_price"]) * direction / risk_per_unit, 2) if risk_per_unit else 0.0
            if p["broker"] == "paper":
                unreal += p["unrealized_pnl"]

    conn = rute_db.connect()
    realized_today = conn.execute(
        "SELECT COALESCE(SUM(pnl), 0) FROM positions WHERE user_id = ? AND broker = 'paper' "
        "AND status = 'CLOSED' AND closed_at >= ?", (user_id, _today_start_ts())).fetchone()[0]
    stats = conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(pnl),0), AVG(r_result), "
        "SUM(CASE WHEN r_result > 0 THEN 1 ELSE 0 END) FROM positions "
        "WHERE user_id = ? AND broker = 'paper' AND status = 'CLOSED'", (user_id,)).fetchone()
    conn.close()

    cash = acct["cash_balance"]
    day_start_balance = cash - realized_today
    closed_n = stats[0] or 0
    return {
        "currency": acct["currency"],
        "starting_balance": acct["starting_balance"],
        "balance": round(cash, 2),
        "equity": round(cash + unreal, 2),
        "unrealized_pnl": round(unreal, 2),
        "realized_today": round(realized_today, 2),
        "day_start_balance": round(day_start_balance, 2),
        "today_pnl": round(realized_today + unreal, 2),
        "open_positions": positions,
        "closed_trades": closed_n,
        "total_pnl": round(stats[1] or 0.0, 2),
        "avg_r": round(stats[2], 3) if stats[2] is not None else None,
        "win_rate": round((stats[3] or 0) / closed_n * 100, 1) if closed_n else None,
    }


# ---------------------------------------------------------------
# Sizing
# ---------------------------------------------------------------

def size_position(balance: float, risk_pct: float, entry: float, sl: float, asset_type: str,
                  symbol: str = "", price_fn: Optional[PriceFn] = None) -> Dict[str, Any]:
    """
    Units to trade so that hitting the stop loses `risk_pct`% of the balance,
    capped so the position value stays within LEVERAGE_CAP x balance.
    """
    risk_per_unit_quote = abs(entry - sl)
    conv = usd_per_quote_unit(symbol, entry, price_fn) if symbol else 1.0
    risk_per_unit = risk_per_unit_quote * conv
    if balance <= 0 or risk_per_unit <= 0 or entry <= 0 or conv <= 0:
        return {"qty": 0.0, "risk_amount": 0.0, "notional": 0.0, "capped": False, "reason": "invalid prices or balance"}
    target_risk = balance * risk_pct / 100.0
    qty = target_risk / risk_per_unit
    cap = LEVERAGE_CAP.get((asset_type or "").lower(), 1.0)
    max_notional = balance * cap
    notional = qty * entry * conv
    capped = False
    if notional > max_notional:
        qty = max_notional / (entry * conv)
        notional = max_notional
        capped = True
    qty = float(f"{qty:.8g}")
    return {
        "qty": qty,
        "risk_amount": round(qty * risk_per_unit, 2),
        "notional": round(qty * entry * conv, 2),
        "capped": capped,
        "leverage_cap": cap,
    }


def _fill_price(action: str, price: float, cost_pct: float, opening: bool) -> float:
    """Half the round-trip cost on each side, always against the trader."""
    half = cost_pct / 200.0
    buying = (action == "BUY") == opening
    return price * (1 + half) if buying else price * (1 - half)


# ---------------------------------------------------------------
# Open / close
# ---------------------------------------------------------------

def open_position(user_id: int, setup: Dict[str, Any], live_price: float, qty: float,
                  checks: Optional[List[Dict[str, Any]]] = None, source: str = "manual",
                  broker: str = "paper", broker_order_id: Optional[str] = None,
                  fill_price: Optional[float] = None, price_fn: Optional[PriceFn] = None) -> Dict[str, Any]:
    action = setup["action"]
    asset_type = setup.get("type", "unknown")
    cost = float(setup.get("cost_pct") if setup.get("cost_pct") is not None else cost_pct_for(asset_type))
    entry = fill_price if fill_price else _fill_price(action, live_price, cost if broker == "paper" else 0.0, True)
    sl = float(setup["sl"])
    tp = float(setup["tp1"])
    conv = usd_per_quote_unit(setup["symbol"], entry, price_fn)
    risk_amount = abs(entry - sl) * qty * conv

    with _LOCK:
        conn = rute_db.connect()
        cur = conn.execute("""
            INSERT INTO positions (user_id, broker, broker_order_id, symbol, name, asset_type, action, qty,
                entry_price, initial_sl, sl, tp, risk_amount, cost_pct, strategy, source, status, opened_at,
                last_price, checks_json, setup_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'OPEN', ?, ?, ?, ?)
        """, (user_id, broker, broker_order_id, setup["symbol"], setup.get("name"), asset_type, action, qty,
              entry, sl, sl, tp, risk_amount, cost if broker == "paper" else 0.0, setup.get("strategy"), source,
              int(time.time()), live_price, json.dumps(checks or []), json.dumps(setup, default=str)))
        pid = cur.lastrowid
        conn.commit()
        conn.close()
    pos = get_position(pid)
    _emit("position_opened", pos)
    return pos


def close_position(position_id: int, price: float, reason: str = "MANUAL",
                   price_fn: Optional[PriceFn] = None) -> Optional[Dict[str, Any]]:
    with _LOCK:
        pos = get_position(position_id)
        if not pos or pos["status"] != "OPEN":
            return None
        closer = CLOSERS.get(pos["broker"])
        exit_raw = price
        if closer:
            filled = closer(pos, price)
            if filled is None:
                logger.error(f"Broker {pos['broker']} could not close position {position_id}")
                return None
            exit_raw = filled
            exit_fill = filled
        else:
            exit_fill = _fill_price(pos["action"], exit_raw, pos["cost_pct"], False)

        direction = 1 if pos["action"] == "BUY" else -1
        conv = usd_per_quote_unit(pos["symbol"], exit_fill, price_fn)
        pnl = (exit_fill - pos["entry_price"]) * pos["qty"] * direction * conv
        r = pnl / pos["risk_amount"] if pos["risk_amount"] else 0.0

        conn = rute_db.connect()
        conn.execute("""
            UPDATE positions SET status = 'CLOSED', closed_at = ?, exit_price = ?, exit_reason = ?,
                pnl = ?, r_result = ?, last_price = ? WHERE id = ?
        """, (int(time.time()), exit_fill, reason, round(pnl, 2), round(r, 3), exit_raw, position_id))
        if pos["broker"] == "paper":
            conn.execute("UPDATE paper_accounts SET cash_balance = cash_balance + ? WHERE user_id = ?",
                         (pnl, pos["user_id"]))
        conn.commit()
        conn.close()
    closed = get_position(position_id)
    _emit("position_closed", closed)
    return closed


# ---------------------------------------------------------------
# Monitor: stops, targets, breakeven, trailing
# ---------------------------------------------------------------

def evaluate(pos: Dict[str, Any], price: float, settings: Dict[str, Any]) -> Dict[str, Any]:
    """
    Pure decision function (easy to test). Returns
    {"close": reason or None, "new_sl": float or None, "favorable_r": float}.
    """
    entry, sl, tp = pos["entry_price"], pos["sl"], pos["tp"]
    risk = abs(entry - pos["initial_sl"])
    buy = pos["action"] == "BUY"
    fav_r = ((price - entry) if buy else (entry - price)) / risk if risk > 0 else 0.0
    out: Dict[str, Any] = {"close": None, "new_sl": None, "favorable_r": fav_r}

    if (buy and price <= sl) or (not buy and price >= sl):
        if abs(sl - pos["initial_sl"]) <= 1e-12:
            out["close"] = "STOP_LOSS"
        elif abs(sl - entry) <= max(1e-12, abs(entry) * 1e-9):
            out["close"] = "BREAKEVEN_STOP"
        else:
            out["close"] = "TRAILING_STOP"
        return out
    if (buy and price >= tp) or (not buy and price <= tp):
        out["close"] = "TAKE_PROFIT"
        return out

    candidate = None
    be_r = float(settings.get("breakeven_at_r") or 0)
    if be_r > 0 and not pos.get("breakeven_done") and fav_r >= be_r:
        candidate = entry
    if settings.get("trailing_enabled") and fav_r >= float(settings.get("trailing_start_r", 1.5)):
        dist = float(settings.get("trailing_distance_r", 1.0)) * risk
        trail = price - dist if buy else price + dist
        candidate = trail if candidate is None else (max(candidate, trail) if buy else min(candidate, trail))
    if candidate is not None:
        better = candidate > sl if buy else candidate < sl
        if better:
            out["new_sl"] = candidate
    return out


def monitor_once(price_fn: Optional[PriceFn] = None) -> List[Dict[str, Any]]:
    price_fn = price_fn or _default_price
    events = []
    settings_cache: Dict[int, Dict[str, Any]] = {}
    for pos in open_positions():
        try:
            price = price_fn(pos["symbol"])
        except Exception as e:
            logger.warning(f"price failed for {pos['symbol']}: {e}")
            continue
        if not price or price <= 0:
            continue
        uid = pos["user_id"]
        if uid not in settings_cache:
            settings_cache[uid] = rute_db.get_settings(uid)
        decision = evaluate(pos, price, settings_cache[uid])
        if decision["close"]:
            closed = close_position(pos["id"], price, decision["close"], price_fn)
            if closed:
                events.append({"id": pos["id"], "event": decision["close"], "r": closed["r_result"]})
            continue
        conn = rute_db.connect()
        if decision["new_sl"] is not None:
            conn.execute("UPDATE positions SET sl = ?, breakeven_done = 1, last_price = ?, "
                         "max_favorable_r = MAX(COALESCE(max_favorable_r,0), ?) WHERE id = ?",
                         (decision["new_sl"], price, decision["favorable_r"], pos["id"]))
            events.append({"id": pos["id"], "event": "STOP_MOVED", "new_sl": decision["new_sl"]})
            _emit("stop_moved", {**pos, "sl": decision["new_sl"]})
        else:
            conn.execute("UPDATE positions SET last_price = ?, "
                         "max_favorable_r = MAX(COALESCE(max_favorable_r,0), ?) WHERE id = ?",
                         (price, decision["favorable_r"], pos["id"]))
        conn.commit()
        conn.close()
    return events


_MONITOR_STARTED = False


def start_monitor(interval: int = MONITOR_INTERVAL) -> None:
    global _MONITOR_STARTED
    if _MONITOR_STARTED:
        return
    _MONITOR_STARTED = True

    def _loop():
        while True:
            try:
                monitor_once()
            except Exception as e:
                logger.exception(f"monitor error: {e}")
            time.sleep(interval)

    threading.Thread(target=_loop, name="paper-monitor", daemon=True).start()
