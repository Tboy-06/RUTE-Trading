"""
Protections (feature 2): rules that stop you trading when things go wrong.

  - Losing streak: after `loss_streak_limit` losing trades in a row, no new trades
    for `loss_streak_pause_hours`. A trade that did not lose ends the streak.
  - Cooldown: after a losing trade on a market, no new trade on that same market
    for `symbol_cooldown_hours` (stops "revenge trading").
  - Maximum drawdown: when the paper account falls `max_drawdown_pct` below its
    best level, no new trades until you raise the limit or reset the account.

These are trade-checker checks, so they apply to manual trades and auto mode alike.
Setting a number to 0 turns that rule off.
"""

from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

import rute_db

PASS, WARN, BLOCK = "PASS", "WARN", "BLOCK"
HOUR = 3600


def _r(check_id: str, level: str, title: str, message: str) -> Dict[str, str]:
    return {"id": check_id, "level": level, "title": title, "message": message}


def _loss(row) -> bool:
    val = row["r_result"] if row["r_result"] is not None else row["pnl"]
    return val is not None and val < 0


def _until(ts: float, now: float) -> str:
    left = max(0, int(ts - now))
    h, m = divmod(left // 60, 60)
    when = datetime.fromtimestamp(ts, timezone.utc).strftime("%H:%M UTC")
    return f"{h}h {m}min (at {when})" if h else f"{m}min (at {when})"


def loss_streak(user_id: int) -> Tuple[int, Optional[int]]:
    """(losing trades in a row, when the latest loss closed)."""
    conn = rute_db.connect()
    rows = conn.execute("SELECT r_result, pnl, closed_at FROM positions WHERE user_id = ? AND status = 'CLOSED' "
                        "ORDER BY closed_at DESC, id DESC LIMIT 100", (user_id,)).fetchall()
    conn.close()
    streak, last = 0, None
    for row in rows:
        if not _loss(row):
            break
        streak += 1
        last = last or row["closed_at"]
    return streak, last


def peak_and_drawdown(user_id: int, equity: float) -> Tuple[float, float]:
    """Best level the paper account reached (closed trades, plus equity now) and how far below it equity is, in %."""
    conn = rute_db.connect()
    acct = conn.execute("SELECT starting_balance FROM paper_accounts WHERE user_id = ?", (user_id,)).fetchone()
    rows = conn.execute("SELECT pnl FROM positions WHERE user_id = ? AND broker = 'paper' AND status = 'CLOSED' "
                        "ORDER BY closed_at, id", (user_id,)).fetchall()
    conn.close()
    level = float(acct["starting_balance"]) if acct else float(equity or 0)
    peak = level
    for row in rows:
        level += float(row["pnl"] or 0)
        peak = max(peak, level)
    peak = max(peak, float(equity or 0))
    dd = (peak - float(equity or 0)) / peak * 100 if peak > 0 else 0.0
    return round(peak, 2), round(max(dd, 0.0), 2)


def check_loss_streak(c) -> Dict[str, str]:
    limit = int(c.settings.get("loss_streak_limit", 3))
    if limit <= 0:
        return _r("loss_streak", PASS, "Losing streak pause", "Turned off in Settings.")
    hours = float(c.settings.get("loss_streak_pause_hours", 12))
    streak, last = loss_streak(c.user_id)
    if streak >= limit and last and c.now - last < hours * HOUR:
        return _r("loss_streak", BLOCK, "Losing streak pause",
                  f"You lost {streak} trades in a row. New trades are paused for {hours:g} hours after "
                  f"{limit} losses in a row. Trading resumes in {_until(last + hours * HOUR, c.now)}.")
    return _r("loss_streak", PASS, "Losing streak",
              f"{streak} loss{'es' if streak != 1 else ''} in a row (pause at {limit}).")


def check_symbol_cooldown(c) -> Dict[str, str]:
    hours = float(c.settings.get("symbol_cooldown_hours", 4))
    if hours <= 0:
        return _r("cooldown", PASS, "Cooldown after a loss", "Turned off in Settings.")
    symbol = c.setup.get("symbol", "")
    conn = rute_db.connect()
    row = conn.execute("SELECT r_result, pnl, closed_at FROM positions WHERE user_id = ? AND symbol = ? "
                       "AND status = 'CLOSED' ORDER BY closed_at DESC, id DESC LIMIT 1",
                       (c.user_id, symbol)).fetchone()
    conn.close()
    if row and _loss(row) and c.now - row["closed_at"] < hours * HOUR:
        return _r("cooldown", BLOCK, "Cooling down on this market",
                  f"Your last trade on {symbol} lost. Wait {_until(row['closed_at'] + hours * HOUR, c.now)} "
                  "before trading it again, so one loss does not turn into a chase.")
    return _r("cooldown", PASS, "Cooldown after a loss", f"No recent loss on {symbol}.")


def check_drawdown(c) -> Dict[str, str]:
    limit = float(c.settings.get("max_drawdown_pct", 15))
    if limit <= 0:
        return _r("drawdown", PASS, "Maximum drawdown", "Turned off in Settings.")
    if c.settings.get("default_broker", "paper") != "paper":
        return _r("drawdown", PASS, "Maximum drawdown", "Measured on the built-in paper account only.")
    equity = float(c.account.get("equity") or c.account.get("balance") or 0)
    peak, dd = peak_and_drawdown(c.user_id, equity)
    if dd >= limit:
        return _r("drawdown", BLOCK, "Maximum drawdown reached",
                  f"Your paper account is {dd:.1f}% below its best level (${peak:,.2f}); your limit is {limit:g}%. "
                  "Look at what went wrong first. To continue, raise the limit in Settings or reset the paper account.")
    if dd >= limit * 0.7:
        return _r("drawdown", WARN, "Deep drawdown",
                  f"Your paper account is {dd:.1f}% below its best level; trading stops at {limit:g}%.")
    return _r("drawdown", PASS, "Drawdown", f"{dd:.1f}% below the best level (limit {limit:g}%).")
