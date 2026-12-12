"""Phase 2: paper trading engine."""

import uuid

import pytest

import paper_engine as pe
import rute_db
import trade_checker


@pytest.fixture
def user():
    uid = rute_db.create_user(f"u-{uuid.uuid4().hex[:12]}", None)
    pe.ensure_account(uid)
    return uid


def prices(table):
    return lambda sym: table.get(sym, 0.0)


def btc_setup(**kw):
    s = {"symbol": "BTC-USD", "name": "Bitcoin", "type": "crypto", "action": "BUY",
         "entry": 100.0, "sl": 95.0, "tp1": 110.0, "tp2": 115.0, "cost_pct": 0.0,
         "strategy": "Test", "strategy_id": "test"}
    s.update(kw)
    return s


def test_sizing_risks_the_set_percent():
    s = pe.size_position(10_000, 1.0, 100.0, 95.0, "crypto", "BTC-USD")
    assert s["qty"] == pytest.approx(20.0)        # $100 risk / $5 per unit
    assert s["risk_amount"] == pytest.approx(100.0)
    assert not s["capped"]


def test_sizing_is_capped_by_leverage():
    s = pe.size_position(10_000, 2.0, 100.0, 99.9, "crypto", "BTC-USD")  # would need 2000 units = $200k
    assert s["capped"]
    assert s["notional"] == pytest.approx(10_000)


def test_sizing_converts_non_usd_quote():
    # USDJPY: P&L is in yen; 1 yen = 1/150 USD
    s = pe.size_position(10_000, 1.0, 150.0, 149.0, "forex", "USDJPY=X")
    assert s["risk_amount"] == pytest.approx(100.0, rel=1e-3)


def test_open_and_close_updates_balance(user):
    pos = pe.open_position(user, btc_setup(), 100.0, 20.0, price_fn=prices({}))
    assert pos["status"] == "OPEN" and pos["entry_price"] == 100.0
    closed = pe.close_position(pos["id"], 110.0, "TAKE_PROFIT", price_fn=prices({}))
    assert closed["pnl"] == pytest.approx(200.0)
    assert closed["r_result"] == pytest.approx(2.0)
    acct = pe.account_summary(user, price_fn=prices({}), with_prices=False)
    assert acct["balance"] == pytest.approx(10_200.0)
    assert acct["closed_trades"] == 1


def test_costs_are_charged_both_ways(user):
    pos = pe.open_position(user, btc_setup(cost_pct=0.2), 100.0, 20.0, price_fn=prices({}))
    assert pos["entry_price"] == pytest.approx(100.1)   # half of 0.2% on entry
    closed = pe.close_position(pos["id"], 100.0, "MANUAL", price_fn=prices({}))
    assert closed["pnl"] < 0                            # flat price still loses the costs


def test_monitor_hits_stop_and_target(user):
    a = pe.open_position(user, btc_setup(), 100.0, 10.0, price_fn=prices({}))
    pe.monitor_once(prices({"BTC-USD": 94.0}))
    assert pe.get_position(a["id"])["exit_reason"] == "STOP_LOSS"

    b = pe.open_position(user, btc_setup(symbol="ETH-USD"), 100.0, 10.0, price_fn=prices({}))
    pe.monitor_once(prices({"ETH-USD": 111.0}))
    got = pe.get_position(b["id"])
    assert got["exit_reason"] == "TAKE_PROFIT" and got["r_result"] > 0


def test_breakeven_then_breakeven_stop(user):
    rute_db.update_settings(user, {"breakeven_at_r": 1.0, "trailing_enabled": False})
    pos = pe.open_position(user, btc_setup(), 100.0, 10.0, price_fn=prices({}))
    pe.monitor_once(prices({"BTC-USD": 106.0}))          # +1.2R -> stop to entry
    assert pe.get_position(pos["id"])["sl"] == pytest.approx(100.0)
    pe.monitor_once(prices({"BTC-USD": 99.0}))
    closed = pe.get_position(pos["id"])
    assert closed["exit_reason"] == "BREAKEVEN_STOP"
    assert closed["pnl"] == pytest.approx(-10.0)          # exits at the price seen, not exactly the stop


def test_trailing_stop_only_moves_forward():
    pos = {"action": "SELL", "entry_price": 100.0, "initial_sl": 105.0, "sl": 105.0, "tp": 80.0, "breakeven_done": 0}
    st = {"breakeven_at_r": 0, "trailing_enabled": True, "trailing_start_r": 1.5, "trailing_distance_r": 1.0}
    d = pe.evaluate(pos, 90.0, st)                        # +2R
    assert d["new_sl"] == pytest.approx(95.0)
    pos["sl"] = 95.0
    assert pe.evaluate(pos, 92.0, st)["new_sl"] is None   # would move the stop backwards
    pos["breakeven_done"] = 1
    assert pe.evaluate(pos, 96.0, st)["close"] == "TRAILING_STOP"


def test_checker_blocks_stop_already_hit(user):
    r = trade_checker.check_trade(user, btc_setup(), 94.0, price_fn=prices({}))
    assert not r["can_trade"]
    assert any(c["id"] == "stop_valid" and c["level"] == "BLOCK" for c in r["checks"])


def test_checker_blocks_duplicate(user):
    pe.open_position(user, btc_setup(), 100.0, 1.0, price_fn=prices({}))
    r = trade_checker.check_trade(user, btc_setup(), 100.0, price_fn=prices({}))
    assert any(c["id"] == "duplicate" and c["level"] == "BLOCK" for c in r["checks"])


def test_checker_passes_good_trade(user):
    r = trade_checker.check_trade(user, btc_setup(), 100.5, price_fn=prices({}))
    assert r["can_trade"], r["checks"]
    assert r["sizing"]["qty"] > 0


def test_reset_account(user):
    pe.open_position(user, btc_setup(), 100.0, 1.0, price_fn=prices({}))
    acct = pe.reset_account(user)
    assert acct["cash_balance"] == pe.STARTING_BALANCE
    assert pe.open_positions(user) == []
