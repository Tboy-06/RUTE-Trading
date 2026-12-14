"""Feature 7: per-user watchlist (starred, shown first) and blacklist (hidden, never traded)."""

import uuid

import pytest
from fastapi.testclient import TestClient

import auth
import paper_engine as pe
import rute_db

H = {"X-RUTE": "1"}
PW = "correct-horse-battery"


def test_clean_symbol_list():
    import user_lists
    assert user_lists.clean_symbols([" btc-usd", "BTC-USD", "eurusd=x", "^gspc", ""]) == ["BTC-USD", "EURUSD=X", "^GSPC"]
    assert user_lists.clean_symbols("eth-usd, sol-usd") == ["ETH-USD", "SOL-USD"]
    assert user_lists.clean_symbols(None) == []
    with pytest.raises(ValueError):
        user_lists.clean_symbols(["BTC USD<script>"])
    with pytest.raises(ValueError):
        user_lists.clean_symbols([f"S{i}" for i in range(201)])
    with pytest.raises(ValueError):
        user_lists.clean_symbols(123)


SCAN = {"top_setups": [{"symbol": "A"}, {"symbol": "B"}, {"symbol": "C"}, {"symbol": "D"}], "other": 1}


def test_personalise_hides_and_stars():
    import user_lists
    out = user_lists.personalise(SCAN, {"watchlist": ["C"], "blacklist": ["B"]})
    assert [s["symbol"] for s in out["top_setups"]] == ["C", "A", "D"]
    assert out["top_setups"][0]["starred"] is True and out["top_setups"][1]["starred"] is False
    assert out["hidden_count"] == 1 and out["other"] == 1
    assert "starred" not in SCAN["top_setups"][2]                      # shared scan is not changed


def test_personalise_without_lists():
    import user_lists
    out = user_lists.personalise(SCAN, {})
    assert [s["symbol"] for s in out["top_setups"]] == ["A", "B", "C", "D"] and out["hidden_count"] == 0


def test_blacklist_blocks_trade_check():
    import trade_checker
    ctx = trade_checker.CheckContext(user_id=1, setup={"symbol": "BTC-USD", "action": "BUY"}, live_price=1.0,
                                     settings={"blacklist": ["BTC-USD"]}, account={}, now=0)
    assert trade_checker.check_blacklist(ctx)["level"] == "BLOCK"
    ctx.settings = {"blacklist": ["ETH-USD"]}
    assert trade_checker.check_blacklist(ctx)["level"] == "PASS"
    assert trade_checker.check_blacklist in trade_checker.CHECKS


def test_auto_mode_skips_blacklisted():
    import auto_trader
    setup = {"symbol": "BTC-USD", "proven": True, "edge": "POSITIVE", "avg_r": 0.3, "opportunity_score": 50,
             "type": "crypto"}
    settings = dict(rute_db.DEFAULT_SETTINGS, blacklist=["BTC-USD"])
    assert "hidden" in auto_trader.eligible(setup, settings)
    assert auto_trader.eligible(setup, rute_db.DEFAULT_SETTINGS) is None


def test_settings_validation():
    import trading_api
    from fastapi import HTTPException
    assert trading_api.clean_settings({"watchlist": ["eth-usd"]}) == {"watchlist": ["ETH-USD"]}
    with pytest.raises(HTTPException):
        trading_api.clean_settings({"blacklist": ["bad symbol!"]})


@pytest.fixture()
def client(monkeypatch):
    import server
    monkeypatch.setattr(server, "get_latest_scan", lambda *a, **k: {"top_setups": [{"symbol": "AAA"}, {"symbol": "BBB"}]})
    c = TestClient(server.app)
    name = "f6" + uuid.uuid4().hex[:8]
    c.uid = rute_db.create_user(name, auth.hash_password(PW))
    pe.ensure_account(c.uid)
    assert c.post("/api/auth/login", json={"username": name, "password": PW}, headers=H).status_code == 200
    return c


def test_lists_api_and_scan(client):
    r = client.post("/api/lists", json={"list": "blacklist", "symbol": "aaa", "on": True}, headers=H)
    assert r.status_code == 200 and r.json()["blacklist"] == ["AAA"]
    r = client.post("/api/lists", json={"list": "watchlist", "symbol": "BBB", "on": True}, headers=H)
    assert r.json()["watchlist"] == ["BBB"]
    scan = client.get("/api/scan").json()
    assert [s["symbol"] for s in scan["top_setups"]] == ["BBB"] and scan["hidden_count"] == 1
    # starring a hidden market un-hides it, and the reverse
    r = client.post("/api/lists", json={"list": "watchlist", "symbol": "AAA", "on": True}, headers=H).json()
    assert r["blacklist"] == [] and r["watchlist"] == ["BBB", "AAA"]
    r = client.post("/api/lists", json={"list": "blacklist", "symbol": "BBB", "on": True}, headers=H).json()
    assert r["watchlist"] == ["AAA"] and r["blacklist"] == ["BBB"]
    r = client.post("/api/lists", json={"list": "blacklist", "symbol": "BBB", "on": False}, headers=H).json()
    assert r["blacklist"] == []
    assert client.get("/api/lists").json() == {"watchlist": ["AAA"], "blacklist": []}


def test_lists_api_rejects_bad_input(client):
    assert client.post("/api/lists", json={"list": "other", "symbol": "AAA", "on": True}, headers=H).status_code == 400
    assert client.post("/api/lists", json={"list": "watchlist", "symbol": "a b", "on": True}, headers=H).status_code == 400


def test_scan_rejects_unknown_candle_size(client):
    assert client.get("/api/scan?interval=7m").status_code == 400
    assert client.get("/api/scan/force?interval=7m").status_code == 400
    assert client.get("/api/asset/AAA?interval=7m").status_code == 400
    assert client.get("/api/scan/custom?symbol=AAA&interval=7m").status_code == 400


def test_switch_settings_read_text_values_correctly():
    import trading_api
    from fastapi import HTTPException
    assert trading_api.clean_settings({"kill_switch": "false"})["kill_switch"] is False
    assert trading_api.clean_settings({"auto_mode": "true"})["auto_mode"] is True
    assert trading_api.clean_settings({"auto_mode": 0})["auto_mode"] is False
    with pytest.raises(HTTPException):
        trading_api.clean_settings({"kill_switch": "maybe"})


def test_scan_requests_are_noted_for_the_keeper(client, monkeypatch):
    import scanner
    monkeypatch.setattr(scanner, "_REQUESTED", {})
    client.get("/api/scan?interval=15m")
    assert "15m" in scanner._REQUESTED


def test_tickers_outside_the_catalog_get_a_real_market_type(client, monkeypatch):
    import server
    seen = {}
    monkeypatch.setattr(server, "scan_asset", lambda sym, info, interval="1h", include_candles=True: seen.update({sym: info["type"]}) or {})
    client.get("/api/scan/custom?symbol=NFLX")
    client.get("/api/scan/custom?symbol=USDNGN=X")
    client.get("/api/asset/WIFX-USD")
    assert seen == {"NFLX": "stock", "USDNGN=X": "forex", "WIFX-USD": "crypto"}


def test_old_unused_endpoints_are_gone(client):
    """They showed process and host details to any signed-in user and no page used them."""
    assert client.get("/api/pulse").status_code == 404
    assert client.get("/api/connect").status_code == 404
