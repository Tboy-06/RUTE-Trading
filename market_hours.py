"""
Market hours for RUTE.

- Crypto: always open.
- Forex and commodities (spot/futures-style): Sunday 17:00 to Friday 17:00 New York time,
  closed all day (New York date) on 25 December and 1 January.
- US stocks and indices: Monday-Friday 09:30-16:00 New York time, closed on NYSE holidays,
  closing at 13:00 on the NYSE early-close days.

NYSE rules used: a holiday on Saturday is taken on the Friday before and one on Sunday on the
Monday after, except New Year's Day on a Saturday, which is not moved (the exchange stays open
on 31 December). Juneteenth is a holiday from 2022. Unscheduled closures (national days of
mourning, storms) are not known in advance and are not modelled.
"""

from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from typing import Dict, Optional, Set
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")

STOCK_OPEN = time(9, 30)
STOCK_CLOSE = time(16, 0)
EARLY_CLOSE = time(13, 0)
FX_ROLLOVER = time(17, 0)


def _ny_now(now: Optional[datetime] = None) -> datetime:
    if now is None:
        now = datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(NY)


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    d = date(year, month, 1)
    d += timedelta(days=(weekday - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def _last_weekday(year: int, month: int, weekday: int) -> date:
    d = date(year, month + 1, 1) - timedelta(days=1)
    return d - timedelta(days=(d.weekday() - weekday) % 7)


def easter(year: int) -> date:
    """Western (Gregorian) Easter Sunday, anonymous Gregorian algorithm."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return date(year, month, day)


def _observed(d: date) -> date:
    if d.weekday() == 5:
        return d - timedelta(days=1)
    if d.weekday() == 6:
        return d + timedelta(days=1)
    return d


@lru_cache(maxsize=64)
def nyse_holidays(year: int) -> Dict[date, str]:
    days: Dict[date, str] = {}
    new_year = date(year, 1, 1)
    if new_year.weekday() != 5:                    # Saturday New Year is not moved to Friday
        days[_observed(new_year)] = "New Year's Day"
    days[_nth_weekday(year, 1, 0, 3)] = "Martin Luther King Jr. Day"
    days[_nth_weekday(year, 2, 0, 3)] = "Presidents' Day"
    days[easter(year) - timedelta(days=2)] = "Good Friday"
    days[_last_weekday(year, 5, 0)] = "Memorial Day"
    if year >= 2022:
        days[_observed(date(year, 6, 19))] = "Juneteenth"
    days[_observed(date(year, 7, 4))] = "Independence Day"
    days[_nth_weekday(year, 9, 0, 1)] = "Labor Day"
    days[_nth_weekday(year, 11, 3, 4)] = "Thanksgiving Day"
    days[_observed(date(year, 12, 25))] = "Christmas Day"
    return days


@lru_cache(maxsize=64)
def nyse_early_closes(year: int) -> Set[date]:
    """13:00 closes: 3 July (Mon-Thu), the day after Thanksgiving, and Christmas Eve (Mon-Thu)."""
    out = {_nth_weekday(year, 11, 3, 4) + timedelta(days=1)}
    for d in (date(year, 7, 3), date(year, 12, 24)):
        if d.weekday() < 4 and d not in nyse_holidays(year):
            out.add(d)
    return out


def closed_reason(asset_type: str, now: Optional[datetime] = None) -> Optional[str]:
    """Why a market is closed right now (a holiday name or 'Weekend' / 'Outside trading hours'), or None if open."""
    kind = (asset_type or "").lower()
    if kind == "crypto":
        return None
    ny = _ny_now(now)
    day, wd, t = ny.date(), ny.weekday(), ny.time()

    if kind in ("stock", "index", "custom_stock"):
        if wd >= 5:
            return "Weekend"
        name = nyse_holidays(day.year).get(day)
        if name:
            return name
        close = EARLY_CLOSE if day in nyse_early_closes(day.year) else STOCK_CLOSE
        if not STOCK_OPEN <= t < close:
            return "Early close (13:00 New York)" if close == EARLY_CLOSE and t >= close else "Outside trading hours"
        return None

    if kind in ("forex", "commodity"):
        if (day.month, day.day) == (12, 25):
            return "Christmas Day"
        if (day.month, day.day) == (1, 1):
            return "New Year's Day"
        if wd == 5 or (wd == 6 and t < FX_ROLLOVER) or (wd == 4 and t >= FX_ROLLOVER):
            return "Weekend"
        return None

    # Unknown / custom symbols: assume open rather than hiding them.
    return None


def is_market_open(asset_type: str, now: Optional[datetime] = None) -> bool:
    return closed_reason(asset_type, now) is None


def market_status_text(asset_type: str, now: Optional[datetime] = None) -> str:
    return "OPEN" if is_market_open(asset_type, now) else "CLOSED"
