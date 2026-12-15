"""
Trading API: paper account, trade checks, opening and closing trades, user settings.
"""

import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

import paper_engine
import rute_db
import trade_checker
from deps import current_user
from market_data import get_live_price

logger = logging.getLogger("trading_api")
router = APIRouter(prefix="/api", tags=["trading"])


class TradeRequest(BaseModel):
    symbol: str
    strategy_id: Optional[str] = None
    action: Optional[str] = None
    interval: Optional[str] = None
    sl: Optional[float] = None    # the trader's own stop, moved on the R ruler
    tp1: Optional[float] = None   # the trader's own target
    acknowledge_warnings: bool = False


class SettingsUpdate(BaseModel):
    changes: Dict[str, Any]


# Basic validation for settings coming from the browser.
_SETTING_RULES = {
    "risk_pct": (float, 0.05, 5.0),
    "daily_loss_limit_pct": (float, 0.5, 20.0),
    "max_open_positions": (int, 1, 50),
    "max_same_currency": (int, 1, 20),
    "breakeven_at_r": (float, 0.0, 5.0),
    "trailing_start_r": (float, 0.5, 10.0),
    "trailing_distance_r": (float, 0.2, 5.0),
    "max_entry_drift_r": (float, 0.1, 2.0),
    "auto_min_score": (float, -100.0, 1000.0),
    "auto_max_trades_per_day": (int, 0, 50),
    "loss_streak_limit": (int, 0, 20),
    "loss_streak_pause_hours": (float, 1.0, 168.0),
    "symbol_cooldown_hours": (float, 0.0, 72.0),
    "max_drawdown_pct": (float, 0.0, 90.0),
    "brief_hour_utc": (int, -1, 23),
}
_BOOL_SETTINGS = {"trailing_enabled", "auto_mode", "auto_require_brain", "kill_switch"}
_BROKERS = {"paper", "alpaca_paper", "binance_testnet", "mt5_demo"}
_MARKETS = {"crypto", "forex", "stock", "index", "commodity"}


def _as_bool(name: str, v: Any) -> bool:
    """bool("false") is True in Python, so text is read by its meaning."""
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)) and v in (0, 1):
        return bool(v)
    if isinstance(v, str) and v.strip().lower() in ("true", "1", "on", "yes", "false", "0", "off", "no", ""):
        return v.strip().lower() in ("true", "1", "on", "yes")
    raise HTTPException(400, f"{name} must be on or off")


def clean_settings(changes: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, v in changes.items():
        if k in _SETTING_RULES:
            typ, lo, hi = _SETTING_RULES[k]
            try:
                val = typ(v)
            except (TypeError, ValueError):
                raise HTTPException(400, f"{k} must be a number")
            if not lo <= val <= hi:
                raise HTTPException(400, f"{k} must be between {lo} and {hi}")
            out[k] = val
        elif k in _BOOL_SETTINGS:
            out[k] = _as_bool(k, v)
        elif k == "default_broker":
            if v not in _BROKERS:
                raise HTTPException(400, "unknown broker")
            out[k] = v
        elif k == "allowed_markets":
            if not isinstance(v, list) or not set(v) <= _MARKETS:
                raise HTTPException(400, "allowed_markets must be a list of market types")
            out[k] = v
        elif k in ("watchlist", "blacklist"):
            import user_lists
            try:
                out[k] = user_lists.clean_symbols(v)
            except ValueError as e:
                raise HTTPException(400, f"{k}: {e}")
        elif k == "telegram_chat_id":
            s = str(v).strip()
            if s and not s.lstrip("-").isdigit():
                raise HTTPException(400, "Telegram chat id must be a number")
            out[k] = s
    return out


@router.get("/paper/account")
def get_account(user=Depends(current_user)):
    return paper_engine.account_summary(user["id"])


@router.get("/paper/history")
def get_history(limit: int = 100, user=Depends(current_user)):
    return {"trades": paper_engine.position_history(user["id"], limit=min(max(limit, 1), 500))}


@router.post("/paper/reset")
def reset_account(user=Depends(current_user)):
    return paper_engine.reset_account(user["id"])


def _prepare(req: TradeRequest, user: Dict[str, Any]):
    setup = trade_checker.find_listed_setup(req.symbol, req.strategy_id, req.action, req.interval)
    if not setup:
        raise HTTPException(404, "This setup is no longer on the list. Refresh and pick again.")
    try:
        setup = trade_checker.apply_own_levels(setup, req.sl, req.tp1)
    except ValueError as e:
        raise HTTPException(400, str(e))
    live = get_live_price(setup["symbol"])
    result = trade_checker.check_trade(user["id"], setup, live)
    return setup, live, result


@router.post("/trade/check")
def check_trade(req: TradeRequest, user=Depends(current_user)):
    setup, live, result = _prepare(req, user)
    return {"setup": setup, "live_price": live, **result}


@router.post("/trade/open")
def open_trade(req: TradeRequest, user=Depends(current_user)):
    setup, live, result = _prepare(req, user)
    if not result["can_trade"]:
        raise HTTPException(409, {"message": "Trade blocked by checks", **result})
    if result["needs_ack"] and not req.acknowledge_warnings:
        raise HTTPException(428, {"message": "Please review the warnings first", **result})
    import brokers  # Phase 5 routing (paper by default)
    from broker_interface import BrokerError
    try:
        pos = brokers.place_trade(user, setup, live, result, source="manual")
    except BrokerError as e:
        raise HTTPException(502, {"message": str(e), **result})
    return {"position": pos, **result}


@router.post("/paper/positions/{position_id}/close")
def close_trade(position_id: int, user=Depends(current_user)):
    pos = paper_engine.get_position(position_id)
    if not pos or pos["user_id"] != user["id"]:
        raise HTTPException(404, "Position not found")
    if pos["status"] != "OPEN":
        raise HTTPException(409, "Position already closed")
    price = get_live_price(pos["symbol"])
    if not price:
        raise HTTPException(503, "No live price right now; try again shortly")
    closed = paper_engine.close_position(position_id, price, "MANUAL")
    if not closed:
        raise HTTPException(502, "The broker did not confirm the close")
    return closed


@router.get("/settings")
def get_settings(user=Depends(current_user)):
    return rute_db.get_settings(user["id"])


@router.post("/settings")
def update_settings(body: SettingsUpdate, user=Depends(current_user)):
    return rute_db.update_settings(user["id"], clean_settings(body.changes))
