"""
Strategy lab API (feature 1): walk-forward tuning and custom strategies.
Everything that changes what the scanner does is admin-only (/api/admin/...).
"""

import re
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

import custom_strategy
import strategy_tuning
from deps import current_user
from market_data import WATCHLIST, drop_unclosed_bar, get_market_candles
from rute_config import HISTORY_PERIOD, cost_pct_for
from strategies import ALL_STRATEGIES, STRATEGIES_BY_ID

router = APIRouter(prefix="/api", tags=["lab"])

SYMBOL_RE = re.compile(r"^[A-Za-z0-9^=._\-]{1,20}$")
INTERVALS = {"15m", "1h", "4h", "1d"}
MIN_TUNE_BARS = 300


class TuneRequest(BaseModel):
    symbol: str
    strategy_id: str
    interval: str = "1h"


class SpecRequest(BaseModel):
    spec: Dict[str, Any]
    symbol: Optional[str] = None
    interval: str = "1h"


def asset_type_for(symbol: str) -> str:
    for assets in WATCHLIST.values():
        for a in assets:
            if a["symbol"] == symbol:
                return a.get("type", "stock")
    if symbol.endswith("=X"):
        return "forex"
    if symbol.endswith("-USD") or symbol.endswith("USDT"):
        return "crypto"
    if symbol.startswith("^"):
        return "index"
    if symbol.endswith("=F"):
        return "commodity"
    return "stock"


def _candles(symbol: str, interval: str):
    df = get_market_candles(symbol, interval=interval, period=HISTORY_PERIOD.get(interval, "6mo"))
    return drop_unclosed_bar(df, interval)


def _check_inputs(symbol: str, interval: str) -> str:
    if not SYMBOL_RE.match(symbol or ""):
        raise HTTPException(400, "invalid symbol")
    if interval not in INTERVALS:
        raise HTTPException(400, "interval must be 15m, 1h, 4h or 1d")
    return symbol.upper() if not symbol.startswith("^") else symbol


def _strategy(strategy_id: str):
    strat = STRATEGIES_BY_ID.get(strategy_id) or custom_strategy.get(strategy_id)
    if not strat:
        raise HTTPException(404, "unknown strategy")
    return strat


def _tune(req: TuneRequest) -> Dict[str, Any]:
    symbol = _check_inputs(req.symbol, req.interval)
    strat = _strategy(req.strategy_id)
    df = _candles(symbol, req.interval)
    if len(df) < MIN_TUNE_BARS:
        raise HTTPException(400, f"Only {len(df)} candles of history; tuning needs {MIN_TUNE_BARS}+.")
    report = strategy_tuning.walk_forward_tune(df, strat, cost_pct_for(asset_type_for(symbol)))
    report.update(symbol=symbol, interval=req.interval)
    return report


@router.get("/strategies")
def list_strategies(user=Depends(current_user)):
    return {
        "built_in": [{"id": S.strategy_id, "name": S.name, "description": S.description,
                      "default_params": S.DEFAULT_PARAMS} for S in ALL_STRATEGIES],
        "custom": [{**s.spec, "description": s.description} for s in custom_strategy.load_all()],
        "overrides": strategy_tuning.list_overrides(),
        "conditions": {k: {p: list(v) for p, v in params.items()} for k, params in custom_strategy.CONDITIONS.items()},
        "param_grid": strategy_tuning.PARAM_GRID,
    }


@router.post("/admin/tune")
def tune(req: TuneRequest):
    return _tune(req)


@router.post("/admin/tune/apply")
def tune_apply(req: TuneRequest):
    report = _tune(req)            # recomputed here: numbers from the browser are never trusted
    if report["verdict"] != "BETTER":
        raise HTTPException(409, {"message": report["explain"], "report": report})
    saved = strategy_tuning.apply(report["symbol"], req.strategy_id, report)
    return {"applied": True, "saved": saved, "report": report}


@router.delete("/admin/tune/{symbol}/{strategy_id}")
def tune_clear(symbol: str, strategy_id: str):
    return {"cleared": strategy_tuning.clear(symbol, strategy_id)}


@router.post("/admin/custom-strategies/test")
def custom_test(req: SpecRequest):
    try:
        spec = custom_strategy.validate_spec(req.spec)
    except ValueError as e:
        raise HTTPException(400, str(e))
    symbol = _check_inputs(req.symbol or "EURUSD=X", req.interval)
    df = _candles(symbol, req.interval)
    res = custom_strategy.CustomStrategy(spec).run(df, cost_pct=cost_pct_for(asset_type_for(symbol)))
    if "backtest" not in res:
        raise HTTPException(400, "not enough history for this strategy")
    return {"symbol": symbol, "interval": req.interval, "description": custom_strategy.describe(spec), **res}


@router.post("/admin/custom-strategies")
def custom_save(req: SpecRequest):
    try:
        return custom_strategy.save(req.spec)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.delete("/admin/custom-strategies/{strategy_id}")
def custom_delete(strategy_id: str):
    if not custom_strategy.delete(strategy_id):
        raise HTTPException(404, "unknown strategy")
    return {"deleted": strategy_id}
