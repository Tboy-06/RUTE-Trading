"""
Performance (feature 5): how your closed trades went, in dollars, R and Naira.

summarise() works on closed position rows and never needs the internet.
ngn_rate() reads the free Yahoo USD/NGN quote (NGN=X) for showing amounts in Naira.
to_csv() exports trades for Excel or Google Sheets, with formula injection blocked.
"""

import csv
import io
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

CSV_FIELDS = ["id", "symbol", "name", "asset_type", "action", "strategy", "source", "broker", "opened_utc",
              "closed_utc", "entry_price", "exit_price", "qty", "stop_initial", "target", "exit_reason",
              "pnl_usd", "r_result"]


def _group(trades: List[Dict[str, Any]], key: str) -> List[Dict[str, Any]]:
    groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for t in trades:
        groups[str(t.get(key) or "unknown")].append(t)
    out = []
    for name, ts in groups.items():
        rs = [t["r_result"] for t in ts if t.get("r_result") is not None]
        wins = sum(1 for t in ts if (t.get("pnl") or 0) > 0)
        out.append({"name": name, "trades": len(ts), "wins": wins, "win_rate": round(wins / len(ts) * 100, 1),
                    "avg_r": round(sum(rs) / len(rs), 3) if rs else None,
                    "pnl": round(sum(t.get("pnl") or 0 for t in ts), 2)})
    return sorted(out, key=lambda g: g["pnl"], reverse=True)


def summarise(trades: List[Dict[str, Any]], starting_balance: float) -> Dict[str, Any]:
    trades = sorted((t for t in trades if t.get("closed_at")), key=lambda t: (t["closed_at"], t.get("id") or 0))
    pnls = [float(t.get("pnl") or 0) for t in trades]
    rs = [float(t["r_result"]) for t in trades if t.get("r_result") is not None]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]

    equity = float(starting_balance)
    start_time = int(trades[0].get("opened_at") or trades[0]["closed_at"] - 1) if trades else 0
    curve = [{"time": start_time, "equity": round(equity, 2)}]
    peak, max_dd, max_dd_pct = equity, 0.0, 0.0
    for t, p in zip(trades, pnls):
        equity += p
        tm = max(int(t["closed_at"]), curve[-1]["time"] + 1)     # strictly ascending times for the chart
        curve.append({"time": tm, "equity": round(equity, 2)})
        peak = max(peak, equity)
        if peak - equity > max_dd:
            max_dd = peak - equity
            max_dd_pct = max_dd / peak * 100 if peak > 0 else 0.0

    holds = [(t["closed_at"] - t["opened_at"]) / 3600 for t in trades if t.get("opened_at")]
    n = len(trades)
    totals = {
        "trades": n,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": round(len(wins) / n * 100, 1) if n else None,
        "avg_r": round(sum(rs) / len(rs), 3) if rs else None,
        "total_r": round(sum(rs), 2),
        "total_pnl": round(sum(pnls), 2),
        "profit_factor": round(sum(wins) / -sum(losses), 2) if losses else None,
        "best_pnl": round(max(pnls), 2) if pnls else None,
        "worst_pnl": round(min(pnls), 2) if pnls else None,
        "max_drawdown_usd": round(max_dd, 2),
        "max_drawdown_pct": round(max_dd_pct, 2),
        "avg_hold_hours": round(sum(holds) / len(holds), 1) if holds else None,
        "starting_balance": round(float(starting_balance), 2),
        "ending_balance": round(equity, 2),
    }
    return {"totals": totals, "equity_curve": curve, "by_strategy": _group(trades, "strategy"),
            "by_market": _group(trades, "asset_type"), "by_exit": _group(trades, "exit_reason")}


def ngn_rate(price_fn: Optional[Callable[[str], float]] = None) -> Optional[float]:
    """Naira per US dollar from the free Yahoo quote, or None when it is missing or not believable."""
    try:
        if price_fn is None:
            from market_data import get_live_price
            price_fn = get_live_price
        rate = float(price_fn("NGN=X") or 0)
    except Exception:
        return None
    return round(rate, 2) if 100 <= rate <= 100_000 else None


def _safe(v: Any) -> Any:
    """Text that Excel would run as a formula gets a leading apostrophe. Numbers are left alone."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return v


def _utc(ts: Optional[int]) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M:%S") if ts else ""


def to_csv(trades: List[Dict[str, Any]]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_FIELDS)
    for t in sorted(trades, key=lambda t: (t.get("closed_at") or 0, t.get("id") or 0)):
        row = [t.get("id"), t.get("symbol"), t.get("name"), t.get("asset_type"), t.get("action"), t.get("strategy"),
               t.get("source"), t.get("broker"), _utc(t.get("opened_at")), _utc(t.get("closed_at")),
               t.get("entry_price"), t.get("exit_price"), t.get("qty"), t.get("initial_sl"), t.get("tp"),
               t.get("exit_reason"), t.get("pnl"), t.get("r_result")]
        w.writerow([_safe(v) if v is not None else "" for v in row])
    return buf.getvalue()
