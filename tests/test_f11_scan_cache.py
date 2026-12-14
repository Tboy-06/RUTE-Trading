"""Each candle size keeps its own scan, so switching sizes never shows another size's setups."""
import time

import pytest

import scanner

ASSETS = {"Test": [{"symbol": "AAA", "name": "AAA", "type": "crypto"},
                   {"symbol": "BBB", "name": "BBB", "type": "crypto"}]}


def _fake_scan_asset(symbol, info, interval="1h", include_candles=True):
    return {"symbol": symbol, "name": symbol, "type": "crypto", "interval": interval,
            "status": "ok", "current_price": 1.0, "confluence": "NEUTRAL", "confluence_score": 0,
            "best_setup": None, "market_open": True}


@pytest.fixture()
def fake_scanner(monkeypatch):
    monkeypatch.setattr(scanner, "WATCHLIST", ASSETS)
    monkeypatch.setattr(scanner, "CORE_PRIORITY_SYMBOLS", ["AAA", "BBB"])
    monkeypatch.setattr(scanner, "scan_asset", _fake_scan_asset)
    monkeypatch.setattr(scanner, "get_mtf_matrix", lambda s: None)
    monkeypatch.setattr(scanner, "_journal_context", lambda: {})
    monkeypatch.setattr(scanner, "_journal_round", lambda *a, **k: None)
    monkeypatch.setattr(scanner, "_SCANS", {})
    monkeypatch.setattr(scanner, "_QUEUED", set())
    monkeypatch.setattr(scanner, "_REQUESTED", {})
    yield scanner
    _wait_idle()


def _wait_idle(timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        if not scanner._RUN_LOCK.locked() and not scanner._QUEUED:
            return
        time.sleep(0.05)
    raise AssertionError("scan did not finish")


def test_each_candle_size_keeps_its_own_results(fake_scanner):
    fake_scanner.run_full_scan("1h")
    _wait_idle()
    fake_scanner.run_full_scan("15m")
    _wait_idle()
    assert fake_scanner.get_latest_scan("1h")["interval"] == "1h"
    assert fake_scanner.get_latest_scan("15m")["interval"] == "15m"
    assert {r["interval"] for r in fake_scanner.get_latest_scan("1h")["all_results"]} == {"1h"}


def test_busy_scan_of_another_size_is_never_returned(fake_scanner):
    fake_scanner.run_full_scan("1h")
    _wait_idle()
    assert scanner._RUN_LOCK.acquire(blocking=False)   # pretend a long 1h scan is running
    try:
        out = fake_scanner.run_full_scan("15m")
        assert out["interval"] == "15m"
        assert out["pending"] is True and out["top_setups"] == []
    finally:
        scanner._RUN_LOCK.release()
    # the waiting 15m scan runs as soon as the other one is done
    _wait_idle()
    assert fake_scanner.get_latest_scan("15m").get("pending") is not True
    assert fake_scanner.get_latest_scan("15m")["interval"] == "15m"


def test_trade_check_finds_setups_from_any_candle_size(fake_scanner, monkeypatch):
    monkeypatch.setitem(scanner._SCANS, "15m", {"timestamp": 2, "interval": "15m",
                                                "top_setups": [{"symbol": "AAA", "action": "BUY"}]})
    monkeypatch.setitem(scanner._SCANS, "1h", {"timestamp": 5, "interval": "1h",
                                               "top_setups": [{"symbol": "BBB", "action": "SELL"}]})
    import trade_checker
    assert trade_checker.find_listed_setup("AAA", None, "BUY")["symbol"] == "AAA"
    assert trade_checker.find_listed_setup("BBB", None, "SELL")["symbol"] == "BBB"
    assert trade_checker.find_listed_setup("CCC", None, None) is None


def test_trade_check_prefers_the_candle_size_on_screen(fake_scanner, monkeypatch):
    monkeypatch.setitem(scanner._SCANS, "15m", {"timestamp": 2, "interval": "15m", "top_setups": [
        {"symbol": "AAA", "action": "BUY", "interval": "15m", "entry": 1.0}]})
    monkeypatch.setitem(scanner._SCANS, "1h", {"timestamp": 5, "interval": "1h", "top_setups": [
        {"symbol": "AAA", "action": "BUY", "interval": "1h", "entry": 2.0}]})
    import trade_checker
    assert trade_checker.find_listed_setup("AAA", None, "BUY", interval="15m")["entry"] == 1.0
    assert trade_checker.find_listed_setup("AAA", None, "BUY")["entry"] == 2.0   # newest when not said


def test_a_running_scan_gives_way_to_the_size_on_screen(fake_scanner, monkeypatch):
    many = {"Test": [{"symbol": f"S{i}", "name": f"S{i}", "type": "crypto"} for i in range(92)]}
    monkeypatch.setattr(scanner, "WATCHLIST", many)
    monkeypatch.setattr(scanner, "CORE_PRIORITY_SYMBOLS", ["S0", "S1"])

    def slow(symbol, info, interval="1h", include_candles=True):
        time.sleep(0.05)
        return _fake_scan_asset(symbol, info, interval, include_candles)
    monkeypatch.setattr(scanner, "scan_asset", slow)

    fake_scanner.note_request("1h")
    fake_scanner.run_full_scan("1h")
    fake_scanner.note_request("15m")                  # the page switched to 15m
    assert fake_scanner.run_full_scan("15m")["pending"] is True
    _wait_idle(timeout=30)
    one_hour = fake_scanner.get_latest_scan("1h", max_age=10_000)
    assert one_hour["total_assets_scanned"] < 92 and one_hour["scan_complete"] is False
    assert fake_scanner.get_latest_scan("15m", max_age=10_000)["total_assets_scanned"] == 92


def test_keeper_refreshes_1h_and_sizes_pages_asked_for_recently(monkeypatch):
    asked = []
    monkeypatch.setattr(scanner, "get_latest_scan", lambda iv="1h", max_age=60: asked.append(iv) or {})
    monkeypatch.setattr(scanner, "_REQUESTED", {})
    now = 1_000_000.0
    scanner.note_request("15m", now=now - 60)        # a page asked a minute ago
    scanner.note_request("4h", now=now - 3600)       # an hour ago: nobody is looking any more
    scanner.keep_fresh_once(now=now)
    assert sorted(asked) == ["15m", "1h"]


def test_a_keeper_refresh_never_interrupts_the_size_on_screen(fake_scanner, monkeypatch):
    many = {"Test": [{"symbol": f"S{i}", "name": f"S{i}", "type": "crypto"} for i in range(92)]}
    monkeypatch.setattr(scanner, "WATCHLIST", many)
    monkeypatch.setattr(scanner, "CORE_PRIORITY_SYMBOLS", ["S0", "S1"])

    def slow(symbol, info, interval="1h", include_candles=True):
        time.sleep(0.05)
        return _fake_scan_asset(symbol, info, interval, include_candles)
    monkeypatch.setattr(scanner, "scan_asset", slow)

    fake_scanner.note_request("15m")                  # the page is on 15m
    fake_scanner.run_full_scan("15m")
    fake_scanner.run_full_scan("1h")                  # the keeper queues a 1h refresh
    _wait_idle(timeout=30)
    assert fake_scanner.get_latest_scan("15m", max_age=10_000)["total_assets_scanned"] == 92
