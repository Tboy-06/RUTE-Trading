"""
Market hours for RUTE.

- Crypto: always open.
- Forex and commodities (spot/futures-style): Sunday 17:00 to Friday 17:00 New York time.
- US stocks and indices: Monday-Friday 09:30-16:00 New York time.
  Exchange holidays are NOT modelled yet; on a holiday the scanner may still list
  stock setups and the data simply will not move.
"""

from datetime import datetime, time, timezone
from typing import Optional
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")

STOCK_OPEN = time(9, 30)
STOCK_CLOSE = time(16, 0)
FX_ROLLOVER = time(17, 0)


def _ny_now(now: Optional[datetime] = None) -> datetime:
    if now is None:
        now = datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(NY)


def is_market_open(asset_type: str, now: Optional[datetime] = None) -> bool:
    kind = (asset_type or "").lower()
    if kind == "crypto":
        return True

    ny = _ny_now(now)
    wd = ny.weekday()  # Mon=0 .. Sun=6
    t = ny.time()

    if kind in ("stock", "index", "custom_stock"):
        return wd < 5 and STOCK_OPEN <= t < STOCK_CLOSE

    if kind in ("forex", "commodity"):
        if wd == 5:  # Saturday
            return False
        if wd == 6:  # Sunday: opens at 17:00
            return t >= FX_ROLLOVER
        if wd == 4:  # Friday: closes at 17:00
            return t < FX_ROLLOVER
        return True

    # Unknown / custom symbols: assume open rather than hiding them.
    return True


def market_status_text(asset_type: str, now: Optional[datetime] = None) -> str:
    return "OPEN" if is_market_open(asset_type, now) else "CLOSED"
