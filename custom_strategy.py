"""
Your own strategies, built from simple rules (feature 1).

A custom strategy is a list of conditions for buying and a list for selling.
A signal fires on the candle where ALL of a side's conditions first become true.
Stops and targets use the same ATR rule as the built-in strategies, so every
custom strategy is backtested after costs and must prove itself the same way.

Example:
  {"name": "My EMA cross",
   "long":  [{"if": "ema_cross_up", "fast": 9, "slow": 21}, {"if": "rsi_below", "level": 70}],
   "short": [{"if": "ema_cross_down", "fast": 9, "slow": 21}],
   "rr_ratio": 2.0, "atr_multiplier": 1.5}
"""

import json
import re
import threading
import time
from typing import Any, Dict, List, Optional

import pandas as pd

import rute_db
from strategies import (calculate_bollinger_bands, calculate_ema, calculate_macd, calculate_rsi,
                        run_strategy)

MAX_CUSTOM = 10
MAX_CONDITIONS = 6
SETTING_KEY = "custom_strategies"
CACHE_SECONDS = 30

# condition -> {parameter: (lowest, highest, default)}; whole numbers where the default is an int
CONDITIONS: Dict[str, Dict[str, tuple]] = {
    "ema_cross_up": {"fast": (2, 200, 9), "slow": (3, 400, 21)},
    "ema_cross_down": {"fast": (2, 200, 9), "slow": (3, 400, 21)},
    "close_above_ema": {"period": (2, 400, 50)},
    "close_below_ema": {"period": (2, 400, 50)},
    "rsi_below": {"period": (2, 50, 14), "level": (1.0, 99.0, 30.0)},
    "rsi_above": {"period": (2, 50, 14), "level": (1.0, 99.0, 70.0)},
    "close_below_lower_bb": {"period": (5, 100, 20), "std": (0.5, 4.0, 2.0)},
    "close_above_upper_bb": {"period": (5, 100, 20), "std": (0.5, 4.0, 2.0)},
    "macd_cross_up": {},
    "macd_cross_down": {},
    "bullish_candle": {},
    "bearish_candle": {},
}

LABELS = {
    "ema_cross_up": "EMA {fast} crosses above EMA {slow}",
    "ema_cross_down": "EMA {fast} crosses below EMA {slow}",
    "close_above_ema": "price closes above EMA {period}",
    "close_below_ema": "price closes below EMA {period}",
    "rsi_below": "RSI({period}) below {level:g}",
    "rsi_above": "RSI({period}) above {level:g}",
    "close_below_lower_bb": "price closes below the lower Bollinger band ({period}, {std:g})",
    "close_above_upper_bb": "price closes above the upper Bollinger band ({period}, {std:g})",
    "macd_cross_up": "MACD crosses above its signal line",
    "macd_cross_down": "MACD crosses below its signal line",
    "bullish_candle": "the candle closes up",
    "bearish_candle": "the candle closes down",
}


def _clean_condition(cond: Any) -> Dict[str, Any]:
    if not isinstance(cond, dict) or cond.get("if") not in CONDITIONS:
        raise ValueError(f"unknown condition: {cond.get('if') if isinstance(cond, dict) else cond!r}")
    name = cond["if"]
    out: Dict[str, Any] = {"if": name}
    for p, (lo, hi, default) in CONDITIONS[name].items():
        raw = cond.get(p, default)
        try:
            val = int(raw) if isinstance(default, int) else float(raw)
        except (TypeError, ValueError):
            raise ValueError(f"{name}: {p} must be a number")
        if isinstance(default, int) and float(raw) != val:
            raise ValueError(f"{name}: {p} must be a whole number")
        if not lo <= val <= hi:
            raise ValueError(f"{name}: {p} must be between {lo} and {hi}")
        out[p] = val
    if "fast" in out and out["fast"] >= out["slow"]:
        raise ValueError(f"{name}: the fast EMA must be shorter than the slow EMA")
    return out


def validate_spec(spec: Any) -> Dict[str, Any]:
    if not isinstance(spec, dict):
        raise ValueError("strategy must be an object")
    name = str(spec.get("name") or "").strip()
    if not 1 <= len(name) <= 40:
        raise ValueError("name must be 1 to 40 characters")
    sides = {}
    for side in ("long", "short"):
        conds = spec.get(side) or []
        if not isinstance(conds, list) or len(conds) > MAX_CONDITIONS:
            raise ValueError(f"{side}: up to {MAX_CONDITIONS} conditions")
        sides[side] = [_clean_condition(c) for c in conds]
    if not sides["long"] and not sides["short"]:
        raise ValueError("add at least one buy or sell condition")
    try:
        rr = float(spec.get("rr_ratio", 1.5))
        am = float(spec.get("atr_multiplier", 1.5))
    except (TypeError, ValueError):
        raise ValueError("rr_ratio and atr_multiplier must be numbers")
    if not 0.5 <= rr <= 10:
        raise ValueError("rr_ratio must be between 0.5 and 10")
    if not 0.5 <= am <= 5:
        raise ValueError("atr_multiplier must be between 0.5 and 5")
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:30] or "strategy"
    return {"id": f"custom_{slug}", "name": name, "long": sides["long"], "short": sides["short"],
            "rr_ratio": rr, "atr_multiplier": am}


def _condition_series(df: pd.DataFrame, c: Dict[str, Any]) -> pd.Series:
    close = df["close"]
    k = c["if"]
    if k in ("ema_cross_up", "ema_cross_down"):
        f, s = calculate_ema(close, c["fast"]), calculate_ema(close, c["slow"])
        if k == "ema_cross_up":
            return (f > s) & (f.shift(1) <= s.shift(1))
        return (f < s) & (f.shift(1) >= s.shift(1))
    if k == "close_above_ema":
        return close > calculate_ema(close, c["period"])
    if k == "close_below_ema":
        return close < calculate_ema(close, c["period"])
    if k == "rsi_below":
        return calculate_rsi(close, c["period"]) < c["level"]
    if k == "rsi_above":
        return calculate_rsi(close, c["period"]) > c["level"]
    if k in ("close_below_lower_bb", "close_above_upper_bb"):
        _mid, upper, lower = calculate_bollinger_bands(close, c["period"], c["std"])
        return close < lower if k == "close_below_lower_bb" else close > upper
    if k in ("macd_cross_up", "macd_cross_down"):
        m, s, _h = calculate_macd(close)
        if k == "macd_cross_up":
            return (m > s) & (m.shift(1) <= s.shift(1))
        return (m < s) & (m.shift(1) >= s.shift(1))
    if k == "bullish_candle":
        return close > df["open"]
    if k == "bearish_candle":
        return close < df["open"]
    raise ValueError(k)


def describe(spec: Dict[str, Any]) -> str:
    parts = []
    for side, word in (("long", "Buy"), ("short", "Sell")):
        if spec[side]:
            parts.append(f"{word} when " + " and ".join(LABELS[c["if"]].format(**c) for c in spec[side]) + ".")
    return "Your strategy. " + " ".join(parts)


class CustomStrategy:
    def __init__(self, spec: Dict[str, Any]):
        self.spec = spec
        self.strategy_id = spec["id"]
        self.name = spec["name"]
        self.description = describe(spec)
        self.DEFAULT_PARAMS = {"rr_ratio": spec["rr_ratio"], "atr_multiplier": spec["atr_multiplier"]}
        longest = max([30] + [int(v) for c in spec["long"] + spec["short"] for p, v in c.items()
                              if p in ("slow", "period")])
        self.MIN_BARS = longest + 5

    def _side(self, df: pd.DataFrame, conds: List[Dict[str, Any]]) -> pd.Series:
        if not conds:
            return pd.Series(False, index=df.index)
        hit = pd.Series(True, index=df.index)
        for c in conds:
            hit &= _condition_series(df, c).fillna(False).astype(bool)
        return hit & ~hit.shift(1, fill_value=False).astype(bool)   # only when it starts

    def signals(self, df: pd.DataFrame) -> pd.Series:
        buy, sell = self._side(df, self.spec["long"]), self._side(df, self.spec["short"])
        out = pd.Series(0, index=df.index)
        out[buy & ~sell] = 1
        out[sell & ~buy] = -1
        return out

    def run(self, df: pd.DataFrame, cost_pct: float = 0.0, params: Optional[Dict[str, float]] = None):
        return run_strategy(self, df, cost_pct, params)


# ---------------------------------------------------------------
# Storage (shared by everyone; the admin manages them)
# ---------------------------------------------------------------

_lock = threading.Lock()
_cache: Dict[str, Any] = {"at": 0.0, "specs": None}


def list_specs() -> List[Dict[str, Any]]:
    with _lock:
        if _cache["specs"] is not None and time.time() - _cache["at"] < CACHE_SECONDS:
            return list(_cache["specs"])
    specs = json.loads(rute_db.get_app_setting(SETTING_KEY, "[]") or "[]")
    with _lock:
        _cache.update(at=time.time(), specs=specs)
    return list(specs)


def _store(specs: List[Dict[str, Any]]) -> None:
    rute_db.set_app_setting(SETTING_KEY, json.dumps(specs))
    with _lock:
        _cache.update(at=time.time(), specs=list(specs))


def load_all() -> List[CustomStrategy]:
    out = []
    for s in list_specs():
        try:
            out.append(CustomStrategy(validate_spec(s)))
        except ValueError:
            continue    # a stored spec that no longer validates is skipped, never crashes the scan
    return out


def get(strategy_id: str) -> Optional[CustomStrategy]:
    return next((s for s in load_all() if s.strategy_id == strategy_id), None)


def save(spec: Dict[str, Any]) -> Dict[str, Any]:
    clean = validate_spec(spec)
    specs = list_specs()
    if any(s.get("id") == clean["id"] for s in specs):
        raise ValueError("a strategy with this name already exists")
    if len(specs) >= MAX_CUSTOM:
        raise ValueError(f"up to {MAX_CUSTOM} custom strategies")
    specs.append(clean)
    _store(specs)
    return clean


def delete(strategy_id: str) -> bool:
    specs = list_specs()
    kept = [s for s in specs if s.get("id") != strategy_id]
    _store(kept)
    return len(kept) != len(specs)
