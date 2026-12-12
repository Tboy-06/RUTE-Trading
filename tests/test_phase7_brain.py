"""Phase 7: the brain. It may only switch on with enough data AND when it beats
"take every setup" on data it never trained on."""

import os

import numpy as np
import pytest

import brain


def make_rows(n, rule, seed=1):
    """Synthetic closed journal rows. `rule(row, rng)` returns the R result."""
    rng = np.random.default_rng(seed)
    types = ["crypto", "forex", "stock", "index", "commodity"]
    rows = []
    t0 = 1_780_000_000
    for i in range(n):
        row = {
            "timestamp": t0 + i * 3600,
            "market_type": types[i % 5],
            "action": "BUY" if rng.random() < 0.5 else "SELL",
            "strategy_id": ["alpha_trend", "rsi_bollinger", "macd_momentum", "liquidity_sweep"][int(rng.integers(0, 4))],
            "rr": float(rng.choice([1.5, 1.6, 1.8, 2.0])),
            "avg_r": float(rng.normal(0.02, 0.1)),
            "backtest_trades": int(rng.integers(20, 300)),
            "proven": 1,
            "bars_since_signal": int(rng.integers(0, 4)),
            "cost_pct": 0.05,
            "confluence_score": int(rng.integers(40, 100)),
            "hour_utc": int((i * 7) % 24),
            "weekday": int((i // 24) % 7),
        }
        row["r_result"] = float(rule(row, rng))
        rows.append(row)
    return rows


def forex_good_crypto_bad(row, rng):
    win_p = 0.75 if row["market_type"] == "forex" else (0.15 if row["market_type"] == "crypto" else 0.4)
    return row["rr"] if rng.random() < win_p else -1.0


def coin_flip(row, rng):
    # Pure noise: nothing about the setup predicts the result.
    return 1.0 if rng.random() < 0.5 else -1.0


@pytest.fixture(autouse=True)
def clean_brain():
    brain.reset()
    yield
    brain.reset()


def test_needs_enough_data():
    rep = brain.train(make_rows(120, forex_good_crypto_bad))
    assert rep["status"] == "not_enough_data"
    assert brain.advise({"type": "forex", "action": "BUY"}) is None


def test_learns_a_real_pattern_and_beats_baseline():
    rep = brain.train(make_rows(900, forex_good_crypto_bad))
    assert rep["status"] == "active", rep
    assert rep["brain_avg_r"] > rep["baseline_avg_r"] + brain.MIN_IMPROVEMENT_R
    setup = {"type": "crypto", "action": "BUY", "strategy_id": "macd_momentum", "rr": 1.8, "avg_r": 0.02,
             "total_trades": 100, "proven": True, "bars_since_signal": 1, "cost_pct": 0.05,
             "confluence_score": 70, "generated_at": 1_780_000_000}
    assert brain.advise(setup)["verdict"] == "SKIP"
    assert brain.advise(dict(setup, type="forex"))["verdict"] == "TAKE"


def test_stays_off_when_it_cannot_beat_baseline():
    rep = brain.train(make_rows(900, coin_flip, seed=7))
    assert rep["status"] == "no_better_than_baseline", rep
    assert brain.advise({"type": "forex", "action": "BUY"}) is None


def test_walk_forward_never_trains_on_the_future():
    rep = brain.train(make_rows(900, forex_good_crypto_bad))
    assert len(rep["folds"]) >= 3
    for f in rep["folds"]:
        assert f["train_last_ts"] < f["test_first_ts"]


def test_features_match_between_journal_and_live_setup():
    row = make_rows(1, forex_good_crypto_bad)[0]
    live = {"type": row["market_type"], "action": row["action"], "strategy_id": row["strategy_id"],
            "rr": row["rr"], "avg_r": row["avg_r"], "total_trades": row["backtest_trades"], "proven": True,
            "bars_since_signal": row["bars_since_signal"], "cost_pct": row["cost_pct"],
            "confluence_score": row["confluence_score"], "generated_at": row["timestamp"]}
    a, b = brain.features(row), brain.features(live)
    assert list(a.keys()) == list(b.keys())
    for k in a:
        if k not in ("hour_utc", "weekday"):
            assert a[k] == pytest.approx(b[k]), k


def test_brain_api_status_and_admin_only_training():
    import uuid
    from fastapi.testclient import TestClient
    import auth
    import rute_db
    import server
    c = TestClient(server.app)
    name = "br" + uuid.uuid4().hex[:8]
    rute_db.create_user(name, auth.hash_password("correct-horse-battery"))
    c.post("/api/auth/login", json={"username": name, "password": "correct-horse-battery"}, headers={"X-RUTE": "1"})
    assert c.get("/api/brain").json()["status"] in ("not_trained", "not_enough_data")
    assert c.post("/api/admin/brain/train", headers={"X-RUTE": "1"}).status_code == 403


def test_checker_shows_brain_advice_when_active():
    import time as _t
    import rute_db
    import trade_checker as tc
    brain.train(make_rows(900, forex_good_crypto_bad))
    setup = {"symbol": "BTC-USD", "type": "crypto", "action": "BUY", "interval": "1h", "entry": 100.0,
             "sl": 95.0, "tp1": 110.0, "risk": 5.0, "cost_pct": 0.0, "total_trades": 120, "avg_r": 0.15,
             "strategy_id": "macd_momentum", "rr": 2.0, "bars_since_signal": 0, "generated_at": _t.time()}
    acct = {"balance": 10_000.0, "day_start_balance": 10_000.0, "realized_today": 0, "unrealized_pnl": 0,
            "open_positions": []}
    r = tc.check_trade(1, setup, 100.2, settings=dict(rute_db.DEFAULT_SETTINGS), account=acct,
                       price_fn=lambda s: 0.0, news_events=[], spread_fn=lambda s: None)
    advice = next(c for c in r["checks"] if c["id"] == "brain")
    assert advice["level"] == "WARN" and "lost" in advice["message"]


def test_model_saved_and_reloaded():
    brain.train(make_rows(900, forex_good_crypto_bad))
    assert os.path.exists(brain.model_path())
    brain._MODEL = None
    brain.load()
    assert brain.status()["status"] == "active"
    assert brain.advise({"type": "forex", "action": "BUY", "rr": 1.8, "generated_at": 1_780_000_000})["verdict"] \
        in ("TAKE", "SMALLER")
