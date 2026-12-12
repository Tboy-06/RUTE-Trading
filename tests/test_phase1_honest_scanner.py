import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from market_data import drop_unclosed_bar, resample_ohlcv, bars_for_period
from market_hours import is_market_open
from strategies import simulate_backtest, make_setup, live_signal, ALL_STRATEGIES
from scanner import build_top_setup, edge_score
from trade_journal import TradeJournal, r_multiple


def _frame(prices, start="2026-01-05 00:00", freq="1h"):
    idx = pd.date_range(start, periods=len(prices), freq=freq)
    p = np.asarray(prices, dtype=float)
    return pd.DataFrame({
        "timestamp": idx,
        "open": p,
        "high": p * 1.001,
        "low": p * 0.999,
        "close": p,
        "volume": np.full(len(p), 1000.0),
    })


# ---------------- market data ----------------

def test_drop_unclosed_bar_removes_forming_candle():
    df = _frame([100.0] * 40)
    last_open = pd.Timestamp(df["timestamp"].iloc[-1]).tz_localize("UTC").timestamp()
    assert len(drop_unclosed_bar(df, "1h", now_ts=last_open + 600)) == 39   # 10 min into the candle
    assert len(drop_unclosed_bar(df, "1h", now_ts=last_open + 3601)) == 40  # candle finished


def test_resample_builds_4h_candles():
    df = _frame(list(range(1, 9)))
    out = resample_ohlcv(df, "4h")
    assert len(out) == 2
    assert out["open"].iloc[0] == 1 and out["close"].iloc[0] == 4
    assert out["high"].iloc[1] == pytest.approx(8 * 1.001)


def test_bars_for_period():
    assert bars_for_period("1h", "6mo") == 182 * 24
    assert bars_for_period("15m", "1d") >= 50


# ---------------- market hours ----------------

@pytest.mark.parametrize("asset,when,expected", [
    ("crypto", datetime(2026, 12, 12, 3, 0, tzinfo=timezone.utc), True),      # Saturday
    ("forex", datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc), False),     # Saturday
    ("forex", datetime(2026, 12, 13, 23, 0, tzinfo=timezone.utc), True),      # Sunday 18:00 NY
    ("forex", datetime(2026, 12, 13, 20, 0, tzinfo=timezone.utc), False),     # Sunday 15:00 NY
    ("stock", datetime(2026, 12, 14, 15, 0, tzinfo=timezone.utc), True),      # Monday 10:00 NY
    ("stock", datetime(2026, 12, 14, 13, 0, tzinfo=timezone.utc), False),     # Monday 08:00 NY
    ("stock", datetime(2026, 12, 12, 15, 0, tzinfo=timezone.utc), False),     # Saturday
])
def test_market_hours(asset, when, expected):
    assert is_market_open(asset, when) is expected


# ---------------- backtest in R ----------------

def test_backtest_reports_r_and_costs():
    # Steady uptrend: every long hits its target.
    prices = np.linspace(100, 200, 300)
    df = _frame(prices)
    signals = pd.Series(0, index=df.index)
    signals.iloc[25::20] = 1
    free = simulate_backtest(df, signals, rr_ratio=1.5, atr_multiplier=1.0, cost_pct=0.0, min_trades=5)
    costly = simulate_backtest(df, signals, rr_ratio=1.5, atr_multiplier=1.0, cost_pct=0.5, min_trades=5)
    assert free["total_trades"] >= 5
    assert free["avg_r"] == pytest.approx(1.5, abs=0.01)
    assert costly["avg_r"] < free["avg_r"]          # costs make results worse, never better
    assert free["proven"] is True


def test_small_sample_is_not_proven():
    df = _frame(np.linspace(100, 110, 120))
    signals = pd.Series(0, index=df.index)
    signals.iloc[30] = 1
    bt = simulate_backtest(df, signals, min_trades=20)
    assert bt["total_trades"] == 1
    assert bt["proven"] is False


def test_live_signal_freshness():
    s = pd.Series([0, 0, 1, 0, 0])
    assert live_signal(s, 3) == (1, 2)
    assert live_signal(pd.Series([1, 0, 0, 0]), 3) == (0, None)


def test_make_setup_matches_backtest_geometry():
    s = make_setup("BUY", 100.0, 2.0, 1.5, 1.8)
    assert s["sl"] == pytest.approx(97.0)
    assert (s["tp1"] - s["entry"]) / (s["entry"] - s["sl"]) == pytest.approx(1.8)
    sell = make_setup("SELL", 100.0, 2.0, 1.5, 2.0)
    assert sell["sl"] > 100 > sell["tp1"]


def test_all_strategies_run_on_random_walk():
    rng = np.random.default_rng(7)
    prices = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, 600)))
    df = _frame(prices)
    for Strat in ALL_STRATEGIES:
        res = Strat.run(df, cost_pct=0.1)
        assert "backtest" in res
        bt = res["backtest"]
        assert {"avg_r", "total_r", "proven", "max_drawdown_r"} <= set(bt)
        if res["setup"]:
            st = res["setup"]
            assert (st["sl"] < st["entry"] < st["tp1"]) or (st["tp1"] < st["entry"] < st["sl"])


# ---------------- ranking ----------------

def _res(proven, avg_r, n, market_open=True):
    return {
        "symbol": "X", "name": "X", "type": "crypto", "interval": "1h", "current_price": 100.0,
        "confluence": "BUY", "confluence_score": 50, "market_open": market_open, "cost_pct": 0.2,
        "best_setup": {"entry": 100, "sl": 99, "tp1": 101.5, "tp2": 102, "rr": 1.5, "strategy_name": "S",
                       "strategy_id": "s", "total_trades": n, "avg_r": avg_r, "proven": proven},
    }


def test_closed_market_setups_are_not_listed():
    assert build_top_setup(_res(True, 0.3, 40, market_open=False)) is None


def test_unproven_setups_have_no_score():
    entry = build_top_setup(_res(False, 1.0, 3))
    assert entry["edge"] == "UNPROVEN" and entry["opportunity_score"] is None


def test_edge_score_prefers_bigger_samples():
    assert edge_score(0.3, 100) > edge_score(0.3, 20)
    assert edge_score(-0.2, 100) < 0


# ---------------- journal ----------------

def test_r_multiple():
    assert r_multiple("BUY", 100, 98, 103) == pytest.approx(1.5)
    assert r_multiple("SELL", 100, 102, 97) == pytest.approx(1.5)
    assert r_multiple("BUY", 100, 98, 98, cost_pct=0.2) == pytest.approx(-1.1)


def test_journal_logs_and_closes_in_r():
    setup = {"symbol": "TEST-USD", "name": "Test", "type": "crypto", "action": "BUY", "strategy": "S1",
             "strategy_id": "s1", "entry": 100.0, "sl": 98.0, "tp1": 103.0, "tp2": 104.5, "rr": 1.5,
             "total_trades": 30, "avg_r": 0.2, "proven": True, "cost_pct": 0.0}
    tid = TradeJournal.log_setup(setup, context={"vix": 18.0, "mtf_score": 75})
    assert tid
    assert TradeJournal.log_setup(setup) == tid  # duplicate within 3h is not logged twice
    events = TradeJournal.update_prices({"TEST-USD": 103.2})
    assert events and events[0]["status"] == "HIT_TP1" and events[0]["r"] == pytest.approx(1.5)
    rows = [r for r in TradeJournal.closed_rows() if r["id"] == tid]
    assert rows[0]["vix"] == 18.0 and rows[0]["mtf_score"] == 75


def test_journal_expires_old_setups():
    setup = {"symbol": "OLD-USD", "name": "Old", "type": "crypto", "action": "SELL", "strategy": "S2",
             "entry": 50.0, "sl": 51.0, "tp1": 48.0, "tp2": 47.0, "cost_pct": 0.0}
    TradeJournal.log_setup(setup)
    events = TradeJournal.update_prices({"OLD-USD": 49.5}, now_ts=time.time() + 72 * 3600)
    ev = [e for e in events if e["symbol"] == "OLD-USD"][0]
    assert ev["status"] == "EXPIRED" and ev["r"] == pytest.approx(0.5)


def test_a_gap_through_the_stop_loses_more_than_1r():
    """A weekend gap jumps over the stop: the trade exits at the gap open, not at the stop price."""
    prices = np.full(60, 100.0)
    prices[41:] = 90.0                        # price opens 10% lower two bars after entry
    df = _frame(prices)
    signals = pd.Series(0, index=df.index)
    signals.iloc[39] = 1                      # buy at the open of bar 40 (100)
    bt = simulate_backtest(df, signals, rr_ratio=2.0, atr_multiplier=1.0, min_trades=1)
    t = bt["trades"][0]
    assert t["exit_reason"] == "SL"
    assert t["exit_price"] == pytest.approx(90.0)
    assert t["r"] < -1.5


def test_a_gap_through_the_target_is_booked_at_the_target():
    """Gaps in your favour are not credited, so results never flatter."""
    prices = np.full(60, 100.0)
    prices[41:] = 110.0
    df = _frame(prices)
    signals = pd.Series(0, index=df.index)
    signals.iloc[39] = 1
    t = simulate_backtest(df, signals, rr_ratio=2.0, atr_multiplier=1.0, min_trades=1)["trades"][0]
    assert t["exit_reason"] == "TP" and t["exit_price"] < 110.0
