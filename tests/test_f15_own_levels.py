"""Practice trades with your own stop and target (dragged on the R ruler in the trade box).

The setup still comes from the scanner's list; only the stop and target may be changed, within limits,
and every check then runs on the new levels. A warning says the strategy's backtest used its own levels.
"""

import math
import uuid

import pytest
from fastapi.testclient import TestClient

import auth
import paper_engine as pe
import rute_db
import trade_checker as tc
from test_phase3_checker import level, run, setup

H = {"X-RUTE": "1"}
PW = "correct-horse-battery"


def test_own_levels_replace_stop_and_target_without_touching_the_listed_setup():
    s = setup()                                  # BUY, entry 100, stop 95 (risk 5), target 110
    own = tc.apply_own_levels(s, sl=92.5, tp1=115.0)
    assert (own["sl"], own["tp1"]) == (92.5, 115.0)
    assert (own["strategy_sl"], own["strategy_tp1"]) == (95.0, 110.0)
    assert own["own_levels"] is True and own["tp2"] is None
    assert (s["sl"], s["tp1"]) == (95.0, 110.0) and "own_levels" not in s


def test_own_levels_can_change_just_one():
    own = tc.apply_own_levels(setup(), sl=None, tp1=112.0)
    assert (own["sl"], own["tp1"]) == (95.0, 112.0)


def test_no_own_levels_returns_the_setup_unchanged():
    s = setup()
    assert tc.apply_own_levels(s, sl=None, tp1=None) == s


@pytest.mark.parametrize("action,sl,tp1", [
    ("BUY", 101.0, None),     # stop above a buy's entry
    ("BUY", None, 99.0),      # target below a buy's entry
    ("SELL", 99.0, None),     # stop below a sell's entry
    ("SELL", None, 101.0),    # target above a sell's entry
])
def test_levels_on_the_wrong_side_are_refused(action, sl, tp1):
    s = setup(action=action, sl=95.0 if action == "BUY" else 105.0, tp1=110.0 if action == "BUY" else 90.0)
    with pytest.raises(ValueError):
        tc.apply_own_levels(s, sl=sl, tp1=tp1)


@pytest.mark.parametrize("sl,tp1", [
    (99.0, None),             # stop 0.2R from entry: too tight
    (84.0, None),             # stop 3.2R away: too wide
    (None, 100.5),            # target 0.1R away
    (None, 151.0),            # target 10.2R away
    (math.nan, None), (None, math.inf), (-5.0, None),
])
def test_levels_out_of_range_are_refused(sl, tp1):
    with pytest.raises(ValueError):
        tc.apply_own_levels(setup(), sl=sl, tp1=tp1)


def test_checker_warns_that_the_backtest_used_other_levels():
    r = run(tc.apply_own_levels(setup(), sl=92.5, tp1=115.0))
    assert level(r, "own_levels") == "WARN"
    assert r["needs_ack"] is True


def test_no_own_levels_means_no_extra_check():
    assert all(c["id"] != "own_levels" for c in run()["checks"])


def test_reward_check_uses_your_target():
    r = run(tc.apply_own_levels(setup(), sl=None, tp1=125.0), live=100.0)
    assert r["rr_now"] == pytest.approx(5.0, rel=0.01)


@pytest.fixture()
def client(monkeypatch):
    import server
    import trading_api
    listed = setup(generated_at=0)
    monkeypatch.setattr(tc, "find_listed_setup", lambda *a, **k: dict(listed))
    monkeypatch.setattr(trading_api, "get_live_price", lambda sym: 100.2)
    c = TestClient(server.app)
    name = "f15" + uuid.uuid4().hex[:8]
    c.uid = rute_db.create_user(name, auth.hash_password(PW))
    pe.ensure_account(c.uid)
    assert c.post("/api/auth/login", json={"username": name, "password": PW}, headers=H).status_code == 200
    return c


def test_check_api_takes_your_levels(client):
    r = client.post("/api/trade/check", json={"symbol": "BTC-USD", "sl": 92.5, "tp1": 115.0}, headers=H)
    assert r.status_code == 200
    body = r.json()
    assert (body["setup"]["sl"], body["setup"]["tp1"], body["setup"]["strategy_sl"]) == (92.5, 115.0, 95.0)
    assert any(c["id"] == "own_levels" for c in body["checks"])


def test_check_api_refuses_bad_levels_in_plain_words(client):
    r = client.post("/api/trade/check", json={"symbol": "BTC-USD", "sl": 101.0}, headers=H)
    assert r.status_code == 400
    assert "stop" in r.json()["detail"].lower()


def test_open_api_places_the_trade_at_your_levels(client, monkeypatch):
    import brokers
    seen = {}
    monkeypatch.setattr(tc, "check_trade", lambda uid, s, live, **k: {
        "checks": [], "sizing": None, "can_trade": True, "needs_ack": False, "verdict": "PASS"})
    monkeypatch.setattr(brokers, "place_trade", lambda user, s, live, result, source: seen.update(s) or {"id": 1})
    r = client.post("/api/trade/open", json={"symbol": "BTC-USD", "sl": 92.5, "tp1": 115.0}, headers=H)
    assert r.status_code == 200, r.text
    assert (seen["sl"], seen["tp1"]) == (92.5, 115.0)
