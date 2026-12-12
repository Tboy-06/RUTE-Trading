"""Feature 2: protections - losing-streak pause, per-market cooldown, maximum drawdown."""

import time
import uuid

import pytest
from fastapi import HTTPException

import paper_engine as pe
import rute_db
import trade_checker as tc

HOUR = 3600


def new_user() -> int:
    uid = rute_db.create_user("f2" + uuid.uuid4().hex[:8], None)
    pe.ensure_account(uid)
    return uid


def add_closed(uid, symbol="EURUSD=X", r=-1.0, pnl=None, reason="STOP_LOSS", closed_at=None, broker="paper"):
    closed = int(closed_at or time.time())
    conn = rute_db.connect()
    conn.execute(
        "INSERT INTO positions (user_id, broker, symbol, asset_type, action, qty, entry_price, initial_sl, sl, tp, "
        "risk_amount, status, opened_at, closed_at, exit_price, exit_reason, pnl, r_result) "
        "VALUES (?, ?, ?, 'forex', 'BUY', 1000, 1.1, 1.09, 1.09, 1.12, 100, 'CLOSED', ?, ?, 1.09, ?, ?, ?)",
        (uid, broker, symbol, closed - HOUR, closed, reason, r * 100 if pnl is None else pnl, r))
    conn.commit()
    conn.close()


def ctx(uid, symbol="GBPUSD=X", now=None, equity=None, **settings):
    s = {**rute_db.get_settings(uid), **settings}
    acct = pe.account_summary(uid, with_prices=False)
    if equity is not None:
        acct["equity"] = equity
    return tc.CheckContext(user_id=uid, setup={"symbol": symbol, "action": "BUY", "type": "forex"},
                           live_price=1.2, settings=s, account=acct, now=now or time.time())


def test_default_settings():
    d = rute_db.DEFAULT_SETTINGS
    assert (d["loss_streak_limit"], d["loss_streak_pause_hours"], d["symbol_cooldown_hours"], d["max_drawdown_pct"]) \
        == (3, 12.0, 4.0, 15.0)


def test_checks_are_registered():
    import protections
    for fn in (protections.check_loss_streak, protections.check_symbol_cooldown, protections.check_drawdown):
        assert fn in tc.CHECKS


def test_protections_no_history():
    import protections
    c = ctx(new_user())
    for fn in (protections.check_loss_streak, protections.check_symbol_cooldown, protections.check_drawdown):
        assert fn(c)["level"] == "PASS"


def test_three_losses_pause_then_release():
    import protections
    uid = new_user()
    now = time.time()
    for i in range(3):
        add_closed(uid, symbol=f"X{i}", closed_at=now - 600 + i)
    assert protections.loss_streak(uid)[0] == 3
    assert protections.check_loss_streak(ctx(uid, now=now))["level"] == "BLOCK"
    assert protections.check_loss_streak(ctx(uid, now=now + 13 * HOUR))["level"] == "PASS"


def test_a_win_resets_the_streak():
    import protections
    uid = new_user()
    now = time.time()
    for i in range(3):
        add_closed(uid, symbol=f"X{i}", closed_at=now - 900 + i)
    add_closed(uid, symbol="X9", r=1.5, reason="TAKE_PROFIT", closed_at=now - 100)
    assert protections.loss_streak(uid)[0] == 0
    assert protections.check_loss_streak(ctx(uid, now=now))["level"] == "PASS"


def test_streak_limit_zero_is_off():
    import protections
    uid = new_user()
    for i in range(5):
        add_closed(uid, symbol=f"X{i}")
    assert protections.check_loss_streak(ctx(uid, loss_streak_limit=0))["level"] == "PASS"


def test_cooldown_only_on_the_market_that_lost():
    import protections
    uid = new_user()
    now = time.time()
    add_closed(uid, symbol="EURUSD=X", closed_at=now - HOUR)
    assert protections.check_symbol_cooldown(ctx(uid, symbol="EURUSD=X", now=now))["level"] == "BLOCK"
    assert protections.check_symbol_cooldown(ctx(uid, symbol="GBPUSD=X", now=now))["level"] == "PASS"
    assert protections.check_symbol_cooldown(ctx(uid, symbol="EURUSD=X", now=now + 4 * HOUR))["level"] == "PASS"


def test_cooldown_not_after_a_win():
    import protections
    uid = new_user()
    add_closed(uid, symbol="EURUSD=X", r=2.0, reason="TAKE_PROFIT")
    assert protections.check_symbol_cooldown(ctx(uid, symbol="EURUSD=X"))["level"] == "PASS"


def test_drawdown_block_warn_pass():
    import protections
    uid = new_user()                       # starts at $10,000
    add_closed(uid, symbol="A", r=2.0, pnl=1000.0, reason="TAKE_PROFIT", closed_at=time.time() - 50)   # peak $11,000
    assert protections.check_drawdown(ctx(uid, equity=9300))["level"] == "BLOCK"    # 15.5% below peak
    assert protections.check_drawdown(ctx(uid, equity=9800))["level"] == "WARN"     # 10.9%: past 70% of the limit
    assert protections.check_drawdown(ctx(uid, equity=10900))["level"] == "PASS"
    assert protections.check_drawdown(ctx(uid, equity=9300, max_drawdown_pct=0))["level"] == "PASS"


def test_peak_includes_current_equity():
    import protections
    uid = new_user()
    peak, dd = protections.peak_and_drawdown(uid, 12_000)
    assert peak == 12_000 and dd == 0


def test_full_check_trade_blocks_on_streak(monkeypatch):
    uid = new_user()
    now = time.time()
    for i in range(3):
        add_closed(uid, symbol=f"X{i}", closed_at=now - 600 + i)
    setup = {"symbol": "GBPUSD=X", "action": "BUY", "type": "crypto", "entry": 100.0, "sl": 98.0, "tp1": 104.0,
             "risk": 2.0, "total_trades": 40, "avg_r": 0.2, "generated_at": now, "bars_since_signal": 0, "interval": "1h"}
    res = tc.check_trade(uid, setup, 100.0, price_fn=lambda s: 100.0, now=now)
    assert not res["can_trade"]
    assert any(c["id"] == "loss_streak" and c["level"] == "BLOCK" for c in res["checks"])


def test_settings_ranges():
    import trading_api
    assert trading_api.clean_settings({"loss_streak_limit": 5, "max_drawdown_pct": 20})["max_drawdown_pct"] == 20.0
    for bad in ({"loss_streak_limit": 50}, {"loss_streak_pause_hours": 0}, {"symbol_cooldown_hours": 100},
                {"max_drawdown_pct": 95}):
        with pytest.raises(HTTPException):
            trading_api.clean_settings(bad)
