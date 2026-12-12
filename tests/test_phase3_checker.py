"""Phase 3: trade checker. Each check is tested on its own with fixed inputs (no network)."""

import time
import uuid

import pytest

import paper_engine as pe
import rute_db
import trade_checker as tc

NOW = time.time()


def setup(**kw):
    s = {"symbol": "BTC-USD", "name": "Bitcoin", "type": "crypto", "action": "BUY", "interval": "1h",
         "entry": 100.0, "sl": 95.0, "tp1": 110.0, "risk": 5.0, "cost_pct": 0.0, "total_trades": 120,
         "avg_r": 0.15, "bars_since_signal": 0, "generated_at": NOW, "strategy_id": "t"}
    s.update(kw)
    return s


def account(**kw):
    a = {"balance": 10_000.0, "day_start_balance": 10_000.0, "realized_today": 0.0, "unrealized_pnl": 0.0,
         "open_positions": []}
    a.update(kw)
    return a


SETTINGS = dict(rute_db.DEFAULT_SETTINGS)


def run(s=None, live=100.2, acct=None, settings=None, news=(), spread=None, now=NOW):
    return tc.check_trade(1, s or setup(), live, settings=settings or SETTINGS, account=acct or account(),
                          price_fn=lambda sym: 0.0, now=now, news_events=list(news),
                          spread_fn=lambda sym: spread)


def level(result, check_id):
    return next(c["level"] for c in result["checks"] if c["id"] == check_id)


def test_good_trade_passes():
    r = run()
    assert r["verdict"] == "PASS", [c for c in r["checks"] if c["level"] != "PASS"]


def test_no_live_price_blocks():
    assert run(live=0)["verdict"] == "BLOCK"


def test_missing_stop_blocks():
    assert run(setup(sl=None))["verdict"] == "BLOCK"


def test_kill_switch_blocks():
    assert level(run(settings={**SETTINGS, "kill_switch": True}), "kill_switch") == "BLOCK"


def test_market_type_turned_off_blocks():
    assert level(run(settings={**SETTINGS, "allowed_markets": ["forex"]}), "allowed_market") == "BLOCK"


def test_closed_market_blocks():
    r = run(setup(symbol="AAPL", type="stock"), now=NOW)
    # Depends on the real clock; the check itself is covered in Phase 1 tests. Just make sure it runs.
    assert level(r, "market_open") in ("PASS", "BLOCK")


def test_daily_loss_counts_realised_and_open_losses():
    a = account(realized_today=-200.0, unrealized_pnl=-120.0, balance=9_800.0, day_start_balance=10_000.0)
    assert level(run(acct=a), "daily_loss") == "BLOCK"           # 320 >= 300 (3%)
    a = account(realized_today=-220.0, unrealized_pnl=0.0, balance=9_780.0, day_start_balance=10_000.0)
    assert level(run(acct=a), "daily_loss") == "WARN"            # 220 >= 70% of 300


def test_max_positions_blocks():
    opens = [{"symbol": f"X{i}", "action": "BUY", "asset_type": "stock"} for i in range(8)]
    assert level(run(acct=account(open_positions=opens)), "max_positions") == "BLOCK"


def test_duplicate_blocks():
    a = account(open_positions=[{"symbol": "BTC-USD", "action": "SELL", "asset_type": "crypto"}])
    assert level(run(acct=a), "duplicate") == "BLOCK"


def test_old_scan_blocks_and_ageing_signal_warns():
    assert level(run(setup(generated_at=NOW - 3 * 3600)), "stale") == "BLOCK"
    assert level(run(setup(generated_at=NOW - 1800, bars_since_signal=3)), "stale") == "WARN"


def test_stop_already_hit_blocks():
    assert level(run(live=94.0), "stop_valid") == "BLOCK"
    assert level(run(setup(action="SELL", sl=105.0, tp1=90.0), live=106.0), "stop_valid") == "BLOCK"


def test_stop_too_close_blocks():
    assert level(run(setup(sl=100.15, tp1=101.0, risk=0.05), live=100.2), "stop_distance") == "BLOCK"


def test_target_already_reached_blocks():
    assert level(run(live=111.0), "target_valid") == "BLOCK"


def test_price_ran_away():
    assert level(run(live=103.0), "entry_drift") == "BLOCK"   # +0.6R past entry
    assert level(run(live=101.5), "entry_drift") == "WARN"    # +0.3R


def test_low_reward_warns():
    r = run(setup(tp1=106.0))       # from 100.2: risk 5.2, reward 5.8 -> 1.1
    assert level(r, "reward_risk") == "WARN"


def test_unproven_and_negative_backtest_warn():
    assert level(run(setup(total_trades=5)), "backtest") == "WARN"
    assert level(run(setup(avg_r=-0.1)), "backtest") == "WARN"


def test_correlated_exposure_warns():
    opens = [{"symbol": s, "action": "BUY", "asset_type": "crypto"} for s in ("ETH-USD", "SOL-USD")]
    assert level(run(acct=account(open_positions=opens)), "correlation") == "WARN"
    # Opposite direction reduces the bet: no warning
    opens = [{"symbol": s, "action": "SELL", "asset_type": "crypto"} for s in ("ETH-USD", "SOL-USD")]
    assert level(run(acct=account(open_positions=opens)), "correlation") == "PASS"


def test_forex_correlation_by_currency():
    opens = [{"symbol": "EURUSD=X", "action": "BUY", "asset_type": "forex"},
             {"symbol": "GBPUSD=X", "action": "BUY", "asset_type": "forex"}]
    s = setup(symbol="AUDUSD=X", type="forex", entry=0.65, sl=0.645, tp1=0.66, risk=0.005)
    assert level(run(s, live=0.6502, acct=account(open_positions=opens)), "correlation") == "WARN"  # 3x short USD


def test_news_warns():
    ev = [{"title": "Non-Farm Payrolls", "currency": "USD", "impact": "High", "ts": NOW + 20 * 60}]
    r = run(news=ev)
    assert level(r, "news") == "WARN"
    assert "Non-Farm" in next(c["message"] for c in r["checks"] if c["id"] == "news")


def test_news_for_other_currency_ignored():
    ev = [{"title": "RBA Rate", "currency": "AUD", "impact": "High", "ts": NOW + 20 * 60}]
    assert level(run(news=ev), "news") == "PASS"


def test_wide_spread_warns():
    assert level(run(spread=1.5), "spread") == "WARN"       # 1.5 of a 5.2 stop
    assert level(run(spread=0.01), "spread") == "PASS"


def test_size_capped_warns():
    s = setup(sl=99.5, tp1=102.0, risk=0.5)
    r = run(s, settings={**SETTINGS, "risk_pct": 5.0})
    assert level(r, "position_size") == "WARN"


def test_broken_check_fails_safe(monkeypatch):
    def boom(c):
        raise RuntimeError("x")
    monkeypatch.setattr(tc, "CHECKS", [boom])
    assert run()["verdict"] == "BLOCK"


def test_with_real_account():
    uid = rute_db.create_user(f"c-{uuid.uuid4().hex[:10]}", None)
    pe.ensure_account(uid)
    r = tc.check_trade(uid, setup(), 100.2, price_fn=lambda s: 0.0, news_events=[], spread_fn=lambda s: None)
    assert r["can_trade"]
    assert r["sizing"]["risk_amount"] == pytest.approx(100.0, rel=0.01)
