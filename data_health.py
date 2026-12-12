"""
Data health (feature 8): is a market's free price data good enough to trade on?

assess() looks at a candle table and returns OK, WARN or BAD with the reasons.
BAD data is left out of the scan; WARN shows up as a warning in the trade checker.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import numpy as np

from market_hours import is_market_open

INTERVAL_SECONDS = {"15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}

# A one-candle close-to-close move bigger than this is suspicious for the market type.
JUMP_LIMIT = {"forex": 0.10, "index": 0.20, "commodity": 0.30, "stock": 0.40, "crypto": 0.50}

NAN_BAD_SHARE = 0.05       # more than 5% missing prices is BAD
FROZEN_BARS = 10           # this many identical flat candles in a row looks like a dead feed


def _issue(level: str, id_: str, message: str) -> Dict[str, str]:
    return {"level": level, "id": id_, "message": message}


def _age_text(seconds: float) -> str:
    hours = seconds / 3600
    return f"{hours / 24:.1f} days" if hours >= 48 else f"{hours:.0f} hours"


def assess(df, interval: str, asset_type: str, now: Optional[datetime] = None) -> Dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    kind = (asset_type or "").lower()
    step = INTERVAL_SECONDS.get(interval, 3600)
    issues: List[Dict[str, str]] = []

    cols = ("timestamp", "open", "high", "low", "close")
    if df is None or len(df) == 0 or any(c not in df.columns for c in cols):
        return {"status": "BAD", "issues": [_issue("BAD", "empty", "No price data came back.")]}

    prices = df[["open", "high", "low", "close"]].astype(float)
    nan_rows = int(prices.isna().any(axis=1).sum())
    if nan_rows:
        share = nan_rows / len(df)
        lvl = "BAD" if share > NAN_BAD_SHARE else "WARN"
        issues.append(_issue(lvl, "missing", f"{nan_rows} of {len(df)} candles have missing prices."))
    clean = prices.dropna()

    if len(clean) and (clean <= 0).any().any():
        issues.append(_issue("BAD", "non_positive", "Some prices are zero or negative."))

    bad_shape = clean[(clean["high"] < clean[["open", "close"]].max(axis=1)) |
                      (clean["low"] > clean[["open", "close"]].min(axis=1)) |
                      (clean["high"] < clean["low"])]
    if len(bad_shape):
        issues.append(_issue("WARN", "ohlc", f"{len(bad_shape)} candles have a high/low that does not fit the open/close."))

    ts = df["timestamp"]
    if ts.duplicated().any() or not ts.is_monotonic_increasing:
        issues.append(_issue("WARN", "order", "Candle times are repeated or out of order."))

    # Stale: the newest candle is old while the market is open.
    last = ts.iloc[-1].to_pydatetime()
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    age = (now - last).total_seconds()
    warn_age = 3 * step if step < 86400 else 5 * 86400
    if is_market_open(kind, now) and age > warn_age:
        lvl = "BAD" if age > 4 * warn_age else "WARN"
        issues.append(_issue(lvl, "stale", f"Last candle is {_age_text(age)} old while the market is open."))

    closes = clean["close"]
    if len(closes) >= 2:
        moves = (closes / closes.shift(1) - 1).abs().iloc[1:]
        limit = JUMP_LIMIT.get(kind, 0.40)
        jumps = int((moves > limit).sum())
        if jumps:
            issues.append(_issue("WARN", "jump", f"{jumps} candle(s) moved more than {limit:.0%} in one step. Check for a bad tick or a split."))

    tail = clean.tail(FROZEN_BARS)
    if len(tail) == FROZEN_BARS and tail.nunique().max() == 1:
        issues.append(_issue("WARN", "frozen", f"The last {FROZEN_BARS} candles are identical and flat. The feed may be frozen."))

    # Gaps only mean something for markets that never close.
    if kind == "crypto" and len(ts) > 2:
        secs = np.diff(ts.astype("int64").to_numpy()) / 1e9
        gaps = int((secs > 3 * step).sum())
        if gaps > max(2, 0.05 * len(ts)):
            issues.append(_issue("WARN", "gaps", f"{gaps} gaps in the candle history."))

    status = "BAD" if any(i["level"] == "BAD" for i in issues) else "WARN" if issues else "OK"
    return {"status": status, "issues": issues}
