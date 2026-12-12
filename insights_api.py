"""
Insights API: chart data (feature 4) and, later, performance and lists.
"""

import bisect
import re
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException

import rute_db
from deps import current_user
from market_data import get_market_candles
from rute_config import HISTORY_PERIOD

router = APIRouter(prefix="/api", tags=["insights"])

SYMBOL_RE = re.compile(r"^[A-Za-z0-9^=._\-]{1,20}$")
INTERVAL_SECONDS = {"15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}
MAX_BARS = 300


def check_symbol(symbol: str) -> str:
    if not SYMBOL_RE.match(symbol or ""):
        raise HTTPException(400, "invalid symbol")
    return symbol


def _candles(symbol: str, interval: str):
    return get_market_candles(symbol, interval=interval, period=HISTORY_PERIOD.get(interval, "6mo"))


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
    if interval not in INTERVAL_SECONDS:
        raise HTTPException(400, "interval must be 15m, 1h, 4h or 1d")
    candles = candle_rows(_candles(symbol, interval))
    times = [c["time"] for c in candles]
    step = INTERVAL_SECONDS[interval]

    import scanner
    with scanner._SCAN_LOCK:
        listed = [s for s in scanner._LATEST_SCAN.get("top_setups") or [] if s.get("symbol") == symbol]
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
