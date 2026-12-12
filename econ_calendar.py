"""
Free economic calendar (high-impact news like interest-rate decisions, jobs reports, CPI).

Source: the free weekly JSON feed published for the Forex Factory calendar
(nfs.faireconomy.media). No key needed. Cached for an hour; if it cannot be
reached, the trade checker says so instead of pretending there is no news.
"""

import logging
import re
import threading
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

import requests

logger = logging.getLogger("econ_calendar")

FEED_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
CACHE_SECONDS = 3600
_cache: Dict[str, Any] = {"ts": 0.0, "events": None}
_lock = threading.Lock()

# Which currencies' news moves which markets.
_INDEX_CCY = {"^GSPC": "USD", "^DJI": "USD", "^IXIC": "USD", "^RUT": "USD", "^VIX": "USD",
              "^FTSE": "GBP", "^GDAXI": "EUR", "^FCHI": "EUR", "^N225": "JPY", "^HSI": "CNY"}


def currencies_for(symbol: str, asset_type: str) -> List[str]:
    s = symbol.upper()
    m = re.match(r"^([A-Z]{3})([A-Z]{3})=X$", s)
    if m:
        return [m.group(1), m.group(2)]
    if s in _INDEX_CCY:
        return [_INDEX_CCY[s]]
    # US stocks, commodities (priced in USD) and crypto all react to big US releases.
    return ["USD"]


def _parse(events_raw: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for e in events_raw:
        try:
            ts = datetime.fromisoformat(str(e.get("date"))).timestamp()
        except Exception:
            continue
        out.append({
            "title": e.get("title", ""),
            "currency": (e.get("country") or "").upper(),
            "impact": e.get("impact", ""),
            "ts": ts,
        })
    return out


def get_events(fetch=None) -> Optional[List[Dict[str, Any]]]:
    """This week's events, or None if the calendar cannot be loaded."""
    now = time.time()
    with _lock:
        if _cache["events"] is not None and now - _cache["ts"] < CACHE_SECONDS:
            return _cache["events"]
    try:
        if fetch:
            raw = fetch()
        else:
            r = requests.get(FEED_URL, timeout=6, headers={"User-Agent": "RUTE-Scanner/1.0"})
            r.raise_for_status()
            raw = r.json()
        events = _parse(raw)
    except Exception as e:
        logger.warning(f"economic calendar unavailable: {e}")
        with _lock:
            return _cache["events"]  # last good copy, may be None
    with _lock:
        _cache.update(ts=now, events=events)
    return events


def upcoming_high_impact(symbol: str, asset_type: str, within_minutes: int = 60,
                         now: Optional[float] = None, events: Optional[List[Dict[str, Any]]] = None):
    """High-impact events for this market's currencies from 15 minutes ago to `within_minutes` ahead.
    Returns a list, or None if the calendar is unavailable."""
    events = events if events is not None else get_events()
    if events is None:
        return None
    now = time.time() if now is None else now
    ccys = set(currencies_for(symbol, asset_type))
    return [e for e in events
            if e["impact"] == "High" and e["currency"] in ccys
            and now - 15 * 60 <= e["ts"] <= now + within_minutes * 60]
