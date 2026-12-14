"""Feature 4: candlestick chart data with trade lines and markers."""

import time
import uuid

import pytest
from fastapi.testclient import TestClient

import auth
import paper_engine as pe
import rute_db
from synthetic import make_df

H = {"X-RUTE": "1"}
PW = "correct-horse-battery"


def login(c):
    name = "f4" + uuid.uuid4().hex[:8]
    uid = rute_db.create_user(name, auth.hash_password(PW))
    pe.ensure_account(uid)
    assert c.post("/api/auth/login", json={"username": name, "password": PW}, headers=H).status_code == 200
    return uid


@pytest.fixture()
def client(monkeypatch):
    import insights_api
    import server
    monkeypatch.setattr(insights_api, "_candles", lambda symbol, interval: make_df(400))
    c = TestClient(server.app)
    c.uid = login(c)
    return c


def add_position(uid, symbol, status="OPEN", closed_at=None, r=None):
    df = make_df(400)
    t_open = int(df["timestamp"].iloc[-50].timestamp()) + 60       # between candles: must snap to one
    conn = rute_db.connect()
    conn.execute(
        "INSERT INTO positions (user_id, broker, symbol, asset_type, action, qty, entry_price, initial_sl, sl, tp, "
        "risk_amount, status, opened_at, closed_at, exit_price, exit_reason, pnl, r_result) "
        "VALUES (?, 'paper', ?, 'crypto', 'BUY', 1, 100, 98, 99, 104, 20, ?, ?, ?, ?, ?, ?, ?)",
        (uid, symbol, status, t_open, closed_at, 104 if closed_at else None, "TAKE_PROFIT" if closed_at else None,
         20.0 if closed_at else None, r))
    conn.commit()
    conn.close()


def test_candles_are_ascending_unique_seconds(client):
    d = client.get("/api/chart/BTC-USD?interval=1h").json()
    times = [c["time"] for c in d["candles"]]
    assert 0 < len(times) <= 300
    assert times == sorted(set(times))
    assert all(isinstance(t, int) and t < 10_000_000_000 for t in times)     # seconds, not milliseconds
    assert set(d["candles"][0]) == {"time", "open", "high", "low", "close"}


def test_only_my_positions_and_trades(client):
    add_position(client.uid, "BTC-USD")
    other = rute_db.create_user("f4o" + uuid.uuid4().hex[:8], None)
    add_position(other, "BTC-USD")
    d = client.get("/api/chart/BTC-USD").json()
    assert len(d["positions"]) == 1 and d["positions"][0]["sl"] == 99


def test_trade_markers_snap_to_candles(client):
    add_position(client.uid, "ETH-USD", status="CLOSED", closed_at=int(time.time()) - 10 * 3600, r=2.0)
    d = client.get("/api/chart/ETH-USD").json()
    times = {c["time"] for c in d["candles"]}
    assert d["markers"], "closed trade should give markers"
    assert all(m["time"] in times for m in d["markers"])


def test_listed_setup_lines(client, monkeypatch):
    import scanner
    monkeypatch.setitem(scanner._LATEST_SCAN, "top_setups",
                        [{"symbol": "BTC-USD", "action": "BUY", "entry": 100.0, "sl": 98.0, "tp1": 104.0,
                          "strategy": "MACD", "strategy_id": "macd_momentum"}])
    d = client.get("/api/chart/BTC-USD").json()
    assert d["setup"]["sl"] == 98.0 and d["setup"]["tp1"] == 104.0


def test_bad_symbol_and_interval(client):
    assert client.get("/api/chart/bad%20symbol!").status_code == 400
    assert client.get("/api/chart/BTC-USD?interval=7m").status_code == 400


def test_chart_needs_login():
    import server
    c = TestClient(server.app)
    assert c.get("/api/chart/BTC-USD").status_code == 401


def test_chart_library_is_served_locally(client):
    # Charts must work with no internet: the library ships with RUTE.
    r = client.get("/vendor/lightweight-charts-5.4.0.js")
    assert r.status_code == 200
    assert "javascript" in r.headers["content-type"]
    assert "Lightweight Charts" in r.text[:400]
    page_js = open("web/src/lib/chart.ts", encoding="utf-8").read()
    assert "/vendor/lightweight-charts-5.4.0.js" in page_js
    assert "unpkg.com" not in page_js


def test_chart_library_matches_its_integrity_hash():
    # The browser refuses the file if one byte differs, e.g. after Git turns LF into CRLF.
    # Checked in the source (web/public) and in the build that RUTE serves (static).
    import base64
    import hashlib
    import re
    want = re.search(r"LWC_SRI = '(sha384-[^']+)'", open("web/src/lib/chart.ts", encoding="utf-8").read()).group(1)
    for path in ("web/public/vendor/lightweight-charts-5.4.0.js", "static/vendor/lightweight-charts-5.4.0.js"):
        data = open(path, "rb").read()
        assert "sha384-" + base64.b64encode(hashlib.sha384(data).digest()).decode() == want, path
