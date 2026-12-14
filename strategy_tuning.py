"""
Strategy tuning with walk-forward testing (feature 1).

The danger with tuning is "curve fitting": trying many settings on old data and
keeping whichever happened to win. That winner usually fails on new data.
Walk-forward testing guards against it:

  1. Split the history into 5 equal parts, oldest first.
  2. Fold 1: pick the best settings on part 1, then trade part 2 with them.
     Fold 2: pick on parts 1-2, trade part 3. And so on.
  3. Only the results on the parts that were NOT used for picking count.

New settings are applied to a market only when those out-of-sample results beat
the strategy's normal settings by at least MIN_IMPROVEMENT_R per trade, are
positive after costs, and come from enough trades (MIN_BACKTEST_TRADES).
"""

import json
import threading
import time
from itertools import product
from typing import Any, Dict, Optional

import pandas as pd

import rute_db
from rute_config import MIN_BACKTEST_TRADES
from strategies import simulate_backtest

PARAM_GRID = {"rr_ratio": [1.0, 1.5, 2.0, 2.5, 3.0], "atr_multiplier": [1.0, 1.5, 2.0, 2.5]}
MIN_IMPROVEMENT_R = 0.05
WARMUP_BARS = 20            # simulate_backtest starts trading at bar 20
SETTING_KEY = "strategy_params"
CACHE_SECONDS = 30


def _combos():
    for rr, am in product(PARAM_GRID["rr_ratio"], PARAM_GRID["atr_multiplier"]):
        yield {"rr_ratio": rr, "atr_multiplier": am}


def _bt(df, sig, params, cost_pct):
    return simulate_backtest(df, sig, rr_ratio=params["rr_ratio"], atr_multiplier=params["atr_multiplier"],
                             cost_pct=cost_pct, min_trades=1)


def best_params(df: pd.DataFrame, sig: pd.Series, default: Dict[str, float], cost_pct: float,
                min_trades: int) -> Dict[str, Any]:
    """Settings with the highest average R that made at least `min_trades` trades (else the default)."""
    best = {"params": dict(default), "avg_r": None, "trades": 0}
    for p in _combos():
        bt = _bt(df, sig, p, cost_pct)
        if bt["total_trades"] < min_trades:
            continue
        if best["avg_r"] is None or bt["avg_r"] > best["avg_r"]:
            best = {"params": p, "avg_r": bt["avg_r"], "trades": bt["total_trades"]}
    return best


def verdict(tuned_trades: int, tuned_avg_r: float, default_avg_r: float, se: float = 0.0) -> str:
    """
    BETTER only if the tuned settings, on unseen data: made enough trades, made money after
    costs, and beat the normal settings by more than luck could explain
    (at least MIN_IMPROVEMENT_R and at least 2 standard errors).
    """
    need = max(MIN_IMPROVEMENT_R, 2 * se)
    if tuned_trades >= MIN_BACKTEST_TRADES and tuned_avg_r > 0 \
            and round(tuned_avg_r - default_avg_r, 6) >= need:
        return "BETTER"
    return "KEEP_DEFAULT"


def _stamp(df: pd.DataFrame, i: int) -> str:
    i = min(max(i, 0), len(df) - 1)
    return str(df["timestamp"].iloc[i])[:16]


def walk_forward_tune(df: pd.DataFrame, strat, cost_pct: float, n_folds: int = 4,
                      min_in_sample_trades: int = 10) -> Dict[str, Any]:
    df = df.reset_index(drop=True)
    sig = strat.signals(df).reset_index(drop=True)
    default = dict(strat.DEFAULT_PARAMS)
    n = len(df)
    chunk = n // (n_folds + 1)
    folds = []
    tot = {"tuned_r": 0.0, "tuned_n": 0, "tuned_ss": 0.0, "default_r": 0.0, "default_n": 0}

    for k in range(1, n_folds + 1):
        train_end = chunk * k
        test_end = chunk * (k + 1) if k < n_folds else n
        pick = best_params(df.iloc[:train_end], sig.iloc[:train_end], default, cost_pct, min_in_sample_trades)

        start = max(0, train_end - WARMUP_BARS)
        seg_df = df.iloc[start:test_end]
        seg_sig = sig.iloc[start:test_end].copy()
        seg_sig.iloc[:train_end - start] = 0          # no trades may start inside the training part
        oos = _bt(seg_df, seg_sig, pick["params"], cost_pct)
        base = _bt(seg_df, seg_sig, default, cost_pct)

        tot["tuned_r"] += oos["total_r"]
        tot["tuned_n"] += oos["total_trades"]
        # sum of squared R, to get the spread of results across all folds
        tot["tuned_ss"] += oos["total_trades"] * (oos.get("r_std", 0.0) ** 2 + oos["avg_r"] ** 2)
        tot["default_r"] += base["total_r"]
        tot["default_n"] += base["total_trades"]
        folds.append({
            "fold": k,
            "train_end": train_end,
            "test_start": train_end,
            "test_end": test_end,
            "train_until": _stamp(df, train_end - 1),
            "test_until": _stamp(df, test_end - 1),
            "chosen": pick["params"],
            "in_sample_avg_r": pick["avg_r"],
            "in_sample_trades": pick["trades"],
            "oos_trades": oos["total_trades"],
            "oos_avg_r": oos["avg_r"],
            "default_oos_trades": base["total_trades"],
            "default_oos_avg_r": base["avg_r"],
        })

    tuned_avg = round(tot["tuned_r"] / tot["tuned_n"], 3) if tot["tuned_n"] else 0.0
    default_avg = round(tot["default_r"] / tot["default_n"], 3) if tot["default_n"] else 0.0
    se = 0.0
    if tot["tuned_n"] > 1:
        mean = tot["tuned_r"] / tot["tuned_n"]
        var = max(tot["tuned_ss"] / tot["tuned_n"] - mean ** 2, 0.0)
        se = (var / tot["tuned_n"]) ** 0.5
    final = best_params(df, sig, default, cost_pct, MIN_BACKTEST_TRADES)
    v = verdict(tot["tuned_n"], tuned_avg, default_avg, se)
    if final["params"] == default:
        v = "KEEP_DEFAULT"
    return {
        "strategy_id": strat.strategy_id,
        "bars": n,
        "from": _stamp(df, 0),
        "to": _stamp(df, n - 1),
        "cost_pct": cost_pct,
        "default_params": default,
        "folds": folds,
        "tuned_oos_trades": tot["tuned_n"],
        "tuned_oos_avg_r": tuned_avg,
        "default_oos_trades": tot["default_n"],
        "default_oos_avg_r": default_avg,
        "tuned_oos_se": round(se, 3),
        "needed_gain_r": round(max(MIN_IMPROVEMENT_R, 2 * se), 3),
        "recommended_params": final["params"],
        "recommended_full_avg_r": final["avg_r"],
        "verdict": v,
        "explain": ("The tuned settings beat the normal ones on data they were not picked on."
                    if v == "BETTER" else
                    "Tuning did not beat the normal settings on unseen data, so keep the normal settings."),
    }


# ---------------------------------------------------------------
# Saved settings per market + strategy
# ---------------------------------------------------------------

_lock = threading.Lock()
_cache: Dict[str, Any] = {"at": 0.0, "data": None}


def _key(symbol: str, strategy_id: str) -> str:
    return f"{symbol.upper()}|{strategy_id}"


def list_overrides() -> Dict[str, Any]:
    with _lock:
        if _cache["data"] is not None and time.time() - _cache["at"] < CACHE_SECONDS:
            return dict(_cache["data"])
    data = json.loads(rute_db.get_app_setting(SETTING_KEY, "{}") or "{}")
    with _lock:
        _cache.update(at=time.time(), data=data)
    return dict(data)


def _store(data: Dict[str, Any]) -> None:
    rute_db.set_app_setting(SETTING_KEY, json.dumps(data))
    with _lock:
        _cache.update(at=time.time(), data=dict(data))


def get_params(symbol: str, strategy_id: str, interval: Optional[str] = None) -> Optional[Dict[str, float]]:
    """Tuned settings for this market and strategy, only on the candle size they were tested on.
    (Rows saved before the size was recorded apply to every size, as before.)"""
    row = list_overrides().get(_key(symbol, strategy_id))
    if not row:
        return None
    if interval and row.get("interval") and row["interval"] != interval:
        return None
    return {"rr_ratio": float(row["rr_ratio"]), "atr_multiplier": float(row["atr_multiplier"])}


def apply(symbol: str, strategy_id: str, report: Dict[str, Any]) -> Dict[str, Any]:
    if report.get("verdict") != "BETTER":
        raise ValueError("Tuned settings did not beat the normal ones out of sample; nothing applied.")
    p = report["recommended_params"]
    rr, am = float(p["rr_ratio"]), float(p["atr_multiplier"])
    if not (0.5 <= rr <= 10 and 0.5 <= am <= 5):
        raise ValueError("settings out of range")
    data = list_overrides()
    data[_key(symbol, strategy_id)] = {
        "rr_ratio": rr, "atr_multiplier": am,
        "oos_avg_r": report.get("tuned_oos_avg_r"), "oos_trades": report.get("tuned_oos_trades"),
        "interval": report.get("interval"), "tuned_at": int(time.time()),
    }
    _store(data)
    return data[_key(symbol, strategy_id)]


def clear(symbol: str, strategy_id: str) -> bool:
    data = list_overrides()
    found = data.pop(_key(symbol, strategy_id), None) is not None
    _store(data)
    return found
