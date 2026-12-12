"""
Insights API: chart data (feature 4) and, later, performance and lists.
"""

import bisect
import re
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

import rute_db
from deps import current_user
from market_data import INTERVAL_SECONDS, get_market_candles, get_recent_candles

router = APIRouter(prefix="/api", tags=["insights"])

SYMBOL_RE = re.compile(r"^[A-Za-z0-9^=._\-]{1,20}$")
# Chart timeframes, like TradingView. 15m/1h/4h/1d use the same history as the scan (shared cache).
CHART_PERIOD = {"1m": "1d", "5m": "5d", "15m": "1mo", "30m": "1mo", "1h": "6mo", "2h": "6mo", "4h": "1y", "1d": "2y"}
BAD_INTERVAL = "interval must be one of " + ", ".join(CHART_PERIOD)
MAX_BARS = 300


def check_symbol(symbol: str) -> str:
    if not SYMBOL_RE.match(symbol or ""):
        raise HTTPException(400, "invalid symbol")
    return symbol


def _candles(symbol: str, interval: str):
    return get_market_candles(symbol, interval=interval, period=CHART_PERIOD.get(interval, "6mo"))


def candle_rows(df) -> List[Dict[str, Any]]:
    rows: Dict[int, Dict[str, Any]] = {}
    for ts, o, h, l, c in zip(df["timestamp"], df["open"], df["high"], df["low"], df["close"]):
        try:
            t = int(ts.timestamp())
        except AttributeError:
            continue
        if any(v != v for v in (o, h, l, c)):       # NaN
            continue
        rows[t] = {"time": t, "open": float(o), "high": float(h), "low": float(l), "close": float(c)}
    out = [rows[t] for t in sorted(rows)]           # strictly ascending, unique times
    return out[-MAX_BARS:]


def snap(times: List[int], ts: Optional[float], step: int) -> Optional[int]:
    """The candle a moment falls in (markers must sit on an existing candle), or None if off the chart."""
    if ts is None or not times or ts < times[0] or ts >= times[-1] + step:
        return None
    return times[bisect.bisect_right(times, ts) - 1]


@router.get("/chart/{symbol}")
def chart(symbol: str, interval: str = "1h", user=Depends(current_user)):
    check_symbol(symbol)
    if interval not in CHART_PERIOD:
        raise HTTPException(400, BAD_INTERVAL)
    candles = candle_rows(_candles(symbol, interval))
    times = [c["time"] for c in candles]
    step = INTERVAL_SECONDS[interval]

    import scanner
    listed = [s for s in scanner.all_listed_setups() if s.get("symbol") == symbol]
    listed.sort(key=lambda s: s.get("interval") != interval)   # same candle size first
    setup = None
    if listed:
        s = listed[0]
        setup = {k: s.get(k) for k in ("action", "entry", "sl", "tp1", "tp2", "strategy", "strategy_id", "edge", "avg_r")}

    conn = rute_db.connect()
    rows = [dict(r) for r in conn.execute(
        "SELECT id, action, entry_price, sl, tp, status, opened_at, closed_at, exit_price, exit_reason, r_result "
        "FROM positions WHERE user_id = ? AND symbol = ? ORDER BY opened_at DESC LIMIT 50",
        (user["id"], symbol)).fetchall()]
    conn.close()

    positions = [{"id": r["id"], "action": r["action"], "entry": r["entry_price"], "sl": r["sl"], "tp": r["tp"]}
                 for r in rows if r["status"] == "OPEN"]
    markers = []
    for r in rows:
        buy = r["action"] == "BUY"
        t_in = snap(times, r["opened_at"], step)
        if t_in is not None:
            markers.append({"time": t_in, "position": "belowBar" if buy else "aboveBar",
                            "shape": "arrowUp" if buy else "arrowDown", "color": "#22d3ee",
                            "text": f"{r['action']} {r['entry_price']:g}"})
        t_out = snap(times, r["closed_at"], step) if r["status"] == "CLOSED" else None
        if t_out is not None:
            win = (r["r_result"] or 0) > 0
            markers.append({"time": t_out, "position": "aboveBar" if buy else "belowBar", "shape": "circle",
                            "color": "#34d399" if win else "#fb7185",
                            "text": f"{r['exit_reason'] or 'CLOSED'} {(r['r_result'] or 0):+.2f}R"})
    markers.sort(key=lambda m: m["time"])
    return {"symbol": symbol, "interval": interval, "candles": candles, "setup": setup,
            "positions": positions, "markers": markers}


@router.get("/chart/{symbol}/live")
def chart_live(symbol: str, interval: str = "1h", user=Depends(current_user)):
    """The last 3 candles, the newest still forming: the page polls this to move the chart."""
    check_symbol(symbol)
    if interval not in CHART_PERIOD:
        raise HTTPException(400, BAD_INTERVAL)
    return {"symbol": symbol, "interval": interval, "candles": candle_rows(get_recent_candles(symbol, interval, bars=3))}


# ---------------------------------------------------------------
# Watchlist and blacklist (feature 7)
# ---------------------------------------------------------------

class ListChange(BaseModel):
    list: str
    symbol: str
    on: bool


@router.get("/lists")
def get_lists(user=Depends(current_user)):
    s = rute_db.get_settings(user["id"])
    return {"watchlist": s.get("watchlist") or [], "blacklist": s.get("blacklist") or []}


@router.post("/lists")
def change_list(body: ListChange, user=Depends(current_user)):
    import user_lists
    try:
        lists = user_lists.toggle(rute_db.get_settings(user["id"]), body.list, body.symbol, body.on)
    except ValueError as e:
        raise HTTPException(400, str(e))
    rute_db.update_settings(user["id"], lists)
    return lists


# ---------------------------------------------------------------
# Performance (feature 5)
# ---------------------------------------------------------------

def _closed_trades(user_id: int, broker: str) -> List[Dict[str, Any]]:
    conn = rute_db.connect()
    sql = "SELECT * FROM positions WHERE user_id = ? AND status = 'CLOSED'"
    args: list = [user_id]
    if broker != "all":
        sql += " AND broker = ?"
        args.append(broker)
    rows = [dict(r) for r in conn.execute(sql + " ORDER BY closed_at", args).fetchall()]
    conn.close()
    return rows


def _broker_param(broker: str) -> str:
    if broker not in ("paper", "all", "alpaca_paper", "binance_testnet", "mt5_demo"):
        raise HTTPException(400, "unknown broker")
    return broker


@router.get("/performance")
def performance_summary(broker: str = "paper", user=Depends(current_user)):
    import paper_engine
    import performance
    acct = paper_engine.ensure_account(user["id"])
    out = performance.summarise(_closed_trades(user["id"], _broker_param(broker)), acct["starting_balance"])
    out.update(broker=broker, currency="USD", ngn_rate=performance.ngn_rate())
    return out


@router.get("/performance/export.csv")
def performance_csv(broker: str = "all", user=Depends(current_user)):
    from datetime import datetime, timezone
    from fastapi.responses import Response
    import performance
    body = performance.to_csv(_closed_trades(user["id"], _broker_param(broker)))
    name = f"rute-trades-{datetime.now(timezone.utc).strftime('%Y%m%d')}.csv"
    return Response(content=body, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})
