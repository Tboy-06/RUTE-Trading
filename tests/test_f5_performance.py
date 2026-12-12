"""Feature 5: performance summary, equity curve, Naira view and CSV export."""

import csv
import io
import uuid

import pytest
from fastapi.testclient import TestClient

import auth
import paper_engine as pe
import rute_db

H = {"X-RUTE": "1"}
PW = "correct-horse-battery"
T0 = 1_780_000_000


def trade(i, pnl, r, strategy="A", asset_type="crypto", symbol="BTC-USD", closed_at=None, name=None):
    return {"id": i, "symbol": symbol, "name": name or symbol, "asset_type": asset_type, "action": "BUY",
            "strategy": strategy, "source": "manual", "broker": "paper", "qty": 1.0,
            "opened_at": (closed_at or T0 + i * 3600) - 1800, "closed_at": closed_at or T0 + i * 3600,
            "entry_price": 100.0, "exit_price": 100.0 + pnl, "initial_sl": 99.0, "tp": 102.0,
            "exit_reason": "TAKE_PROFIT" if pnl > 0 else "STOP_LOSS", "pnl": pnl, "r_result": r}


SAMPLE = [trade(1, 200, 2.0), trade(2, -100, -1.0), trade(3, -100, -1.0, "B", "forex", "EURUSD=X"),
          trade(4, 50, 0.5, "B", "forex", "EURUSD=X")]


def test_summary_empty():
    import performance
    s = performance.summarise([], 10_000)
    assert s["totals"]["trades"] == 0 and s["totals"]["win_rate"] is None
    assert s["by_strategy"] == [] and len(s["equity_curve"]) == 1


def test_summary_numbers():
    import performance
    s = performance.summarise(list(reversed(SAMPLE)), 10_000)      # order given must not matter
    t = s["totals"]
    assert (t["trades"], t["wins"], t["losses"]) == (4, 2, 2)
    assert t["win_rate"] == 50.0 and t["avg_r"] == 0.125 and t["total_pnl"] == 50.0
    assert t["profit_factor"] == 1.25
    assert t["max_drawdown_usd"] == 200.0 and t["max_drawdown_pct"] == 1.96
    assert t["ending_balance"] == 10_050.0
    by = {g["name"]: g for g in s["by_strategy"]}
    assert by["A"]["pnl"] == 100.0 and by["A"]["trades"] == 2 and by["B"]["pnl"] == -50.0
    assert {g["name"] for g in s["by_market"]} == {"crypto", "forex"}


def test_equity_curve_times_unique_and_ascending():
    import performance
    same = [trade(1, 10, 0.1, closed_at=T0), trade(2, 20, 0.2, closed_at=T0), trade(3, -5, -0.1, closed_at=T0)]
    times = [p["time"] for p in performance.summarise(same, 10_000)["equity_curve"]]
    assert times == sorted(set(times)) and len(times) == 4


def test_csv_formula_injection():
    import performance
    rows = list(csv.reader(io.StringIO(performance.to_csv([trade(1, -12.5, -0.5, name="=HYPERLINK(\"x\")",
                                                                    strategy="+cmd")]))))
    header, row = rows[0], rows[1]
    assert header[:3] == ["id", "symbol", "name"]
    rec = dict(zip(header, row))
    assert rec["name"].startswith("'=") and rec["strategy"].startswith("'+")
    assert rec["pnl_usd"] == "-12.5"                                  # numbers are not altered


def test_ngn_rate_is_sane():
    import performance
    assert performance.ngn_rate(lambda s: 1550.0) == 1550.0
    assert performance.ngn_rate(lambda s: 0.0) is None
    assert performance.ngn_rate(lambda s: 3.0) is None                # nonsense quote

    def boom(s):
        raise RuntimeError("offline")
    assert performance.ngn_rate(boom) is None


@pytest.fixture()
def client(monkeypatch):
    import performance
    import server
    monkeypatch.setattr(performance, "ngn_rate", lambda price_fn=None: 1500.0)
    c = TestClient(server.app)
    name = "f5" + uuid.uuid4().hex[:8]
    c.uid = rute_db.create_user(name, auth.hash_password(PW))
    pe.ensure_account(c.uid)
    assert c.post("/api/auth/login", json={"username": name, "password": PW}, headers=H).status_code == 200
    return c


def insert(uid, t):
    conn = rute_db.connect()
    conn.execute(
        "INSERT INTO positions (user_id, broker, symbol, name, asset_type, action, qty, entry_price, initial_sl, sl, tp, "
        "risk_amount, strategy, status, opened_at, closed_at, exit_price, exit_reason, pnl, r_result) "
        "VALUES (?, 'paper', ?, ?, ?, 'BUY', 1, 100, 99, 99, 102, 100, ?, 'CLOSED', ?, ?, ?, ?, ?, ?)",
        (uid, t["symbol"], t["name"], t["asset_type"], t["strategy"], t["opened_at"], t["closed_at"],
         t["exit_price"], t["exit_reason"], t["pnl"], t["r_result"]))
    conn.commit()
    conn.close()


def test_performance_api_and_csv(client):
    for t in SAMPLE:
        insert(client.uid, t)
    other = rute_db.create_user("f5o" + uuid.uuid4().hex[:8], None)
    insert(other, trade(9, 999, 9.0))
    d = client.get("/api/performance").json()
    assert d["totals"]["trades"] == 4 and d["ngn_rate"] == 1500.0
    r = client.get("/api/performance/export.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    lines = r.text.strip().splitlines()
    assert len(lines) == 5 and "999" not in r.text
