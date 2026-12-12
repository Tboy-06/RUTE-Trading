"""
Per-user watchlist and blacklist (feature 7).

Watchlist: markets you star. They are shown first in your setups.
Blacklist: markets you hide. They are left out of your setups, the daily brief and auto mode,
and the trade checker blocks them.
"""

import re
from typing import Any, Dict, List

SYMBOL_RE = re.compile(r"^[A-Z0-9^=._\-]{1,20}$")
MAX_SYMBOLS = 200


def clean_symbols(value: Any) -> List[str]:
    """Upper-case, de-duplicated list of valid symbols. Raises ValueError on bad input."""
    if value is None:
        return []
    if isinstance(value, str):
        value = value.split(",")
    if not isinstance(value, (list, tuple)):
        raise ValueError("must be a list of symbols")
    out: List[str] = []
    for item in value:
        sym = str(item).strip().upper()
        if not sym:
            continue
        if not SYMBOL_RE.match(sym):
            raise ValueError(f"'{str(item)[:30]}' is not a valid symbol")
        if sym not in out:
            out.append(sym)
    if len(out) > MAX_SYMBOLS:
        raise ValueError(f"at most {MAX_SYMBOLS} symbols")
    return out


def personalise(scan: Dict[str, Any], settings: Dict[str, Any]) -> Dict[str, Any]:
    """A copy of the shared scan for one user: hidden markets removed, starred ones first."""
    watch = set(settings.get("watchlist") or [])
    hide = set(settings.get("blacklist") or [])
    setups = scan.get("top_setups") or []
    kept = [dict(s, starred=s.get("symbol") in watch) for s in setups if s.get("symbol") not in hide]
    kept.sort(key=lambda s: not s["starred"])        # stable: keeps the score order inside each group
    return dict(scan, top_setups=kept, hidden_count=len(setups) - len(kept))


def toggle(settings: Dict[str, Any], which: str, symbol: str, on: bool) -> Dict[str, List[str]]:
    """New watchlist and blacklist after turning one symbol on or off in one list.
    A market cannot be both starred and hidden, so adding to one list removes it from the other."""
    if which not in ("watchlist", "blacklist"):
        raise ValueError("list must be watchlist or blacklist")
    sym = clean_symbols([symbol])
    if not sym:
        raise ValueError("symbol is required")
    lists = {k: [s for s in (settings.get(k) or [])] for k in ("watchlist", "blacklist")}
    other = "blacklist" if which == "watchlist" else "watchlist"
    lists[which] = [s for s in lists[which] if s != sym[0]]
    if on:
        lists[which].append(sym[0])
        lists[other] = [s for s in lists[other] if s != sym[0]]
    return {k: clean_symbols(v) for k, v in lists.items()}
