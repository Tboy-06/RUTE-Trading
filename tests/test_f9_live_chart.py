"""Feature 9: TradingView-style chart timeframes and a live last candle."""

import uuid

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import auth
import market_data
import paper_engine as pe
import rute_db
from synthetic import make_df

H = {"X-RUTE": "1"}
PW = "correct-horse-battery"
CHART_TFS = ["1m", "5m", "15m", "30m", "1h", "2h", "4h", "1d"]


@pytest.fixture()
def client(monkeypatch):
    import insights_api
    import server
    asked = []

    def fake(symbol, interval, period):
        asked.append((interval, period))
        return make_df(400)
    monkeypatch.setattr(insights_api, "get_market_candles", lambda s, interval, period: fake(s, interval, period))
    monkeypatch.setattr(insights_api, "get_recent_candles", lambda s, interval, bars=3: make_df(10).tail(bars))
    c = TestClient(server.app)
    name = "f9" + uuid.uuid4().hex[:8]
    uid = rute_db.create_user(name, auth.hash_password(PW))
    pe.ensure_account(uid)
    assert c.post("/api/auth/login", json={"username": name, "password": PW}, headers=H).status_code == 200
    c.asked = asked
    return c


@pytest.mark.parametrize("tf", CHART_TFS)
def test_chart_offers_tradingview_timeframes(client, tf):
    r = client.get(f"/api/chart/BTC-USD?interval={tf}")
    assert r.status_code == 200, r.text
    assert r.json()["interval"] == tf and r.json()["candles"]


def test_short_timeframes_fetch_short_history(client):
    client.get("/api/chart/BTC-USD?interval=1m")
    client.get("/api/chart/BTC-USD?interval=5m")
    assert client.asked == [("1m", "1d"), ("5m", "5d")]


def test_unknown_timeframe_is_refused(client):
    assert client.get("/api/chart/BTC-USD?interval=3m").status_code == 400
    assert client.get("/api/chart/BTC-USD/live?interval=3m").status_code == 400


def test_live_returns_last_candles_ascending(client):
    d = client.get("/api/chart/BTC-USD/live?interval=5m").json()
    times = [c["time"] for c in d["candles"]]
    assert 1 <= len(times) <= 3 and times == sorted(set(times))
    assert set(d["candles"][0]) == {"time", "open", "high", "low", "close"}


def test_live_needs_login():
    import server
    assert TestClient(server.app).get("/api/chart/BTC-USD/live").status_code == 401


# ---- data layer -------------------------------------------------------------

def test_yahoo_has_no_2h_so_it_is_built_from_1h(monkeypatch):
    market_data._CACHE.clear()
    asked = []

    def fake_yahoo(symbol, interval="1h", range_period="1mo"):
        asked.append(interval)
        return make_df(48, freq="h")
    monkeypatch.setattr(market_data, "_fetch_direct_yahoo", fake_yahoo)
    df = market_data.get_market_candles("SPY", interval="2h", period="6mo")
    assert asked == ["1h"]
    gaps = df["timestamp"].diff().dropna().unique()
    assert list(gaps) == [pd.Timedelta(hours=2)]


def test_binance_gets_the_new_timeframes(monkeypatch):
    urls = []

    class Resp:
        status_code = 200

        @staticmethod
        def json():
            return []
    monkeypatch.setattr(market_data.requests, "get", lambda url, timeout=6: urls.append(url) or Resp())
    for tf in ("1m", "5m", "30m", "2h"):
        market_data._fetch_from_binance("BTCUSDT", interval=tf, bars=3)
    assert [u.split("interval=")[1].split("&")[0] for u in urls] == ["1m", "5m", "30m", "2h"]


def test_recent_candles_are_cached_briefly(monkeypatch):
    market_data._CACHE.clear()
    calls = []
    monkeypatch.setattr(market_data, "_fetch_from_binance",
                        lambda sym, interval="1h", bars=250: calls.append(bars) or make_df(bars, freq="min"))
    a = market_data.get_recent_candles("BTC-USD", "1m", bars=3)
    b = market_data.get_recent_candles("BTC-USD", "1m", bars=3)
    assert len(a) == 3 and len(b) == 3
    assert len(calls) == 1          # second call within a few seconds comes from the cache


class _YahooResp:
    """A Yahoo chart answer with n daily candles."""
    status_code = 200

    def __init__(self, n):
        self.n = n

    def json(self):
        ts = [1_765_000_000 + i * 86400 for i in range(self.n)]
        q = {k: [100.0 + i for i in range(self.n)] for k in ("open", "high", "low", "close")}
        q["volume"] = [1000] * self.n
        return {"chart": {"result": [{"timestamp": ts, "indicators": {"quote": [q]}}]}}


def test_daily_live_candles_work_for_stocks(monkeypatch):
    """A 5 day range holds only 5 daily candles; the live chart still needs them."""
    import market_data
    monkeypatch.setattr(market_data, "_CACHE", {})
    monkeypatch.setattr(market_data.requests, "get", lambda url, headers=None, timeout=6: _YahooResp(5))
    df = market_data.get_recent_candles("AAPL", "1d", bars=3)
    assert len(df) == 3
    assert list(df["close"]) == [102.0, 103.0, 104.0]


def test_binance_is_not_asked_again_for_a_pair_it_does_not_list(monkeypatch):
    import market_data
    calls = []

    class Bad:
        status_code = 400

        def json(self):
            return {"code": -1121, "msg": "Invalid symbol."}
    monkeypatch.setattr(market_data, "_NOT_ON_BINANCE", set())
    monkeypatch.setattr(market_data.requests, "get", lambda url, timeout=6: calls.append(url) or Bad())
    assert market_data._fetch_from_binance("KASUSDT", "1h", 50) is None
    assert market_data._fetch_from_binance("KASUSDT", "1h", 50) is None
    assert len(calls) == 1
