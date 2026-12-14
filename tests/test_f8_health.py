"""Feature 8: market holidays and data health checks."""

from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest

import market_hours as mh
from synthetic import make_df


def ny(y, m, d, hh, mm=0):
    """A New York wall-clock time as UTC (EST/EDT handled by zoneinfo)."""
    return datetime(y, m, d, hh, mm, tzinfo=mh.NY).astimezone(timezone.utc)


# ---------------- holidays ----------------

def test_nyse_holidays_2026_2027():
    assert sorted(mh.nyse_holidays(2026)) == [
        date(2026, 1, 1), date(2026, 1, 19), date(2026, 2, 16), date(2026, 4, 3), date(2026, 5, 25),
        date(2026, 6, 19), date(2026, 7, 3), date(2026, 9, 7), date(2026, 11, 26), date(2026, 12, 25)]
    assert sorted(mh.nyse_holidays(2027)) == [
        date(2027, 1, 1), date(2027, 1, 18), date(2027, 2, 15), date(2027, 3, 26), date(2027, 5, 31),
        date(2027, 6, 18), date(2027, 7, 5), date(2027, 9, 6), date(2027, 11, 25), date(2027, 12, 24)]


def test_new_year_saturday_not_observed():
    # 1 Jan 2022 and 1 Jan 2028 are Saturdays: NYSE stays open on the Friday before.
    assert date(2021, 12, 31) not in mh.nyse_holidays(2021)
    assert not any(d.month == 1 and d.day <= 2 for d in mh.nyse_holidays(2022))
    assert date(2027, 12, 31) not in mh.nyse_holidays(2027)


def test_juneteenth_only_from_2022():
    assert date(2021, 6, 18) not in mh.nyse_holidays(2021)
    assert date(2022, 6, 20) in mh.nyse_holidays(2022)          # Sunday -> Monday


def test_easter_good_friday():
    assert date(2024, 3, 29) in mh.nyse_holidays(2024)
    assert date(2025, 4, 18) in mh.nyse_holidays(2025)


def test_early_closes():
    assert mh.nyse_early_closes(2026) == {date(2026, 11, 27), date(2026, 12, 24)}     # 3 July 2026 is the holiday
    assert mh.nyse_early_closes(2025) == {date(2025, 7, 3), date(2025, 11, 28), date(2025, 12, 24)}


def test_stocks_closed_on_holiday_and_after_early_close():
    assert not mh.is_market_open("stock", ny(2026, 11, 26, 11))       # Thanksgiving
    assert mh.is_market_open("stock", ny(2026, 11, 27, 12, 30))       # Black Friday morning
    assert not mh.is_market_open("stock", ny(2026, 11, 27, 13, 30))   # after the 13:00 close
    assert mh.is_market_open("stock", ny(2026, 11, 30, 15))           # normal Monday
    assert mh.closed_reason("stock", ny(2026, 11, 26, 11)) == "Thanksgiving Day"


def test_forex_closed_christmas_and_new_year():
    assert not mh.is_market_open("forex", ny(2026, 12, 25, 10))
    assert not mh.is_market_open("forex", ny(2027, 1, 1, 10))
    assert mh.is_market_open("forex", ny(2026, 12, 24, 10))
    assert mh.is_market_open("crypto", ny(2026, 12, 25, 10))


# ---------------- data health ----------------

def fresh(df, interval_s=3600):
    """'now' just after the last candle, so the data is not stale."""
    return df["timestamp"].iloc[-1].to_pydatetime() + timedelta(seconds=interval_s // 2)


def test_clean_data_is_ok():
    import data_health
    df = make_df(400)
    r = data_health.assess(df, "1h", "crypto", fresh(df))
    assert r["status"] == "OK" and r["issues"] == []


def test_empty_or_broken_is_bad():
    import data_health
    df = make_df(400)
    assert data_health.assess(df.iloc[:0], "1h", "crypto", fresh(df))["status"] == "BAD"
    neg = df.copy()
    neg.loc[neg.index[-1], "close"] = -1.0
    assert data_health.assess(neg, "1h", "crypto", fresh(df))["status"] == "BAD"
    nans = df.copy()
    nans.loc[nans.index[:60], "close"] = np.nan
    assert data_health.assess(nans, "1h", "crypto", fresh(df))["status"] == "BAD"


def test_stale_crypto_is_flagged():
    import data_health
    df = make_df(400)
    last = df["timestamp"].iloc[-1].to_pydatetime()
    assert data_health.assess(df, "1h", "crypto", last + timedelta(hours=5))["status"] == "WARN"
    assert data_health.assess(df, "1h", "crypto", last + timedelta(days=3))["status"] == "BAD"


def test_closed_market_is_not_stale():
    import data_health
    df = make_df(400)
    sunday_noon = ny(2026, 12, 13, 12)            # stock market closed
    assert "stale" not in " ".join(i["id"] for i in data_health.assess(df, "1h", "stock", sunday_noon)["issues"])


def test_bad_candles_and_jumps_warn():
    import data_health
    df = make_df(400)
    bad = df.copy()
    bad.loc[bad.index[-5], "high"] = bad.loc[bad.index[-5], "low"] - 1     # high below low
    r = data_health.assess(bad, "1h", "crypto", fresh(df))
    assert r["status"] == "WARN" and any(i["id"] == "ohlc" for i in r["issues"])
    jump = df.copy()
    jump.loc[jump.index[-3]:, ["open", "high", "low", "close"]] *= 3
    r = data_health.assess(jump, "1h", "forex", fresh(df))
    assert any(i["id"] == "jump" for i in r["issues"])


def test_frozen_price_warns():
    import data_health
    df = make_df(400)
    frozen = df.copy()
    for col in ("open", "high", "low", "close"):
        frozen.loc[frozen.index[-12]:, col] = 100.0
    r = data_health.assess(frozen, "1h", "crypto", fresh(df))
    assert any(i["id"] == "frozen" for i in r["issues"])


def test_checker_warns_on_unhealthy_data():
    import trade_checker
    ctx = trade_checker.CheckContext(user_id=1, setup={"symbol": "X", "data_health": {"status": "WARN",
                                     "issues": [{"id": "stale", "message": "Last candle is 5 hours old."}]}},
                                     live_price=1.0, settings={}, account={}, now=0)
    r = trade_checker.check_data_health(ctx)
    assert r["level"] == "WARN" and "5 hours" in r["message"]
    ctx.setup = {"symbol": "X"}
    assert trade_checker.check_data_health(ctx)["level"] == "PASS"
    assert trade_checker.check_data_health in trade_checker.CHECKS


def test_scanner_drops_bad_data_and_tags_good_data(monkeypatch):
    import scanner
    df = make_df(400)
    stale_now = df["timestamp"].iloc[-1].to_pydatetime() + timedelta(days=5)
    monkeypatch.setattr(scanner, "get_market_candles", lambda *a, **k: df)
    monkeypatch.setattr(scanner, "_health_now", lambda: stale_now)
    r = scanner.scan_asset("BTC-USD", {"symbol": "BTC-USD", "name": "Bitcoin", "type": "crypto"}, include_candles=False)
    assert r["status"] == "bad_data" and r["data_health"]["status"] == "BAD"
    monkeypatch.setattr(scanner, "_health_now", lambda: fresh(df))
    r = scanner.scan_asset("BTC-USD", {"symbol": "BTC-USD", "name": "Bitcoin", "type": "crypto"}, include_candles=False)
    assert r.get("status") != "bad_data" and r["data_health"]["status"] == "OK"


def test_timeframe_matrix_reuses_the_scans_history(monkeypatch):
    """Same history lengths as the scan, so the matrix reads the scan's cached candles."""
    import mtf_engine
    from rute_config import HISTORY_PERIOD
    asked = []
    monkeypatch.setattr(mtf_engine, "_MTF_CACHE", {})
    monkeypatch.setattr(mtf_engine, "get_market_candles",
                        lambda s, interval, period: asked.append((interval, period)) or __import__("pandas").DataFrame({"close": []}))
    mtf_engine.get_mtf_matrix("AAA")
    assert asked == [(iv, HISTORY_PERIOD[iv]) for iv in ("15m", "1h", "1d")]
