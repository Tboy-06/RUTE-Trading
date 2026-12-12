"""
Central settings for RUTE. Change values here instead of hunting through modules.
Every value can be overridden with an environment variable of the same name.
"""

import os


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


# Where databases and secrets live. Tests point this at a temp folder.
DATA_DIR = os.environ.get("RUTE_DATA_DIR", os.path.dirname(os.path.abspath(__file__)))
os.makedirs(DATA_DIR, exist_ok=True)

# ---------------------------------------------------------------
# Phase 1: honest scanner
# ---------------------------------------------------------------

# A strategy needs at least this many backtest trades before its numbers count.
MIN_BACKTEST_TRADES = _env_int("RUTE_MIN_BACKTEST_TRADES", 20)

# How much history each timeframe is backtested on.
# Yahoo limits: 15m <= 60 days, 1h <= 730 days.
HISTORY_PERIOD = {
    "15m": "1mo",
    "1h": "6mo",
    "4h": "1y",
    "1d": "2y",
}

# Rough round-trip trading cost (spread + fees) as a % of price, by market type.
# Subtracted from every backtest and journal result so numbers are not flattering.
ROUND_TRIP_COST_PCT = {
    "crypto": 0.20,     # ~0.1% taker fee each side
    "forex": 0.02,      # ~1.5-2 pips on majors
    "stock": 0.05,
    "index": 0.05,
    "commodity": 0.06,
    "custom": 0.10,
    "unknown": 0.10,
}

# Journal: a setup still open after this many hours is closed as EXPIRED at market.
JOURNAL_MAX_HOLD_HOURS = _env_int("RUTE_JOURNAL_MAX_HOLD_HOURS", 48)


def cost_pct_for(asset_type: str) -> float:
    return ROUND_TRIP_COST_PCT.get((asset_type or "unknown").lower(), ROUND_TRIP_COST_PCT["unknown"])
