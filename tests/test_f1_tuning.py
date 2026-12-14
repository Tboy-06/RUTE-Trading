"""Feature 1: strategy tuning with walk-forward tests, and custom (your own) strategies."""

import uuid

import pytest
from fastapi.testclient import TestClient

import auth
import rute_db
import strategies
from synthetic import make_df

H = {"X-RUTE": "1"}
PW = "correct-horse-battery"

OLD_PARAMS = {
    "alpha_trend": {"rr_ratio": 1.8, "atr_multiplier": 1.4},
    "rsi_bollinger": {"rr_ratio": 1.5, "atr_multiplier": 1.2},
    "macd_momentum": {"rr_ratio": 1.6, "atr_multiplier": 1.5},
    "liquidity_sweep": {"rr_ratio": 2.0, "atr_multiplier": 1.2},
}

# Recorded from the code before the refactor (make_df(), cost 0.1%).
SNAPSHOT = {
    "alpha_trend": (31, -0.144, -4.47, "SELL"),
    "rsi_bollinger": (7, 0.032, 0.23, "NEUTRAL"),
    "macd_momentum": (23, -0.548, -12.6, "NEUTRAL"),
    "liquidity_sweep": (26, 0.228, 5.93, "NEUTRAL"),
}


# ---------------- refactor keeps behaviour ----------------

def test_default_params_match_old_values():
    for S in strategies.ALL_STRATEGIES:
        assert S.DEFAULT_PARAMS == OLD_PARAMS[S.strategy_id]


def test_run_unchanged_by_refactor():
    df = make_df()
    for S in strategies.ALL_STRATEGIES:
        r = S.run(df, cost_pct=0.1)
        b = r["backtest"]
        assert (b["total_trades"], b["avg_r"], b["total_r"], r["signal"]) == SNAPSHOT[r["strategy_id"]]
        assert r["tuned"] is False and r["params"] == OLD_PARAMS[r["strategy_id"]]


def test_run_uses_given_params():
    df = make_df()
    S = strategies.AlphaTrendStrategy
    p = {"rr_ratio": 3.0, "atr_multiplier": 2.0}
    r = S.run(df, cost_pct=0.1, params=p)
    want = strategies.simulate_backtest(df, S.signals(df), rr_ratio=3.0, atr_multiplier=2.0, cost_pct=0.1)
    assert r["backtest"]["avg_r"] == want["avg_r"] and r["backtest"]["total_trades"] == want["total_trades"]
    assert r["tuned"] is True and r["setup"]["rr"] == 3.0


# ---------------- walk-forward tuning ----------------

def test_walk_forward_folds_never_test_on_training_data():
    import strategy_tuning as st
    rep = st.walk_forward_tune(make_df(1200, seed=3), strategies.MACDMomentumStrategy, cost_pct=0.1, n_folds=4)
    assert len(rep["folds"]) == 4
    for f in rep["folds"]:
        assert f["test_start"] >= f["train_end"]
        assert f["chosen"]["rr_ratio"] in st.PARAM_GRID["rr_ratio"]
        assert f["chosen"]["atr_multiplier"] in st.PARAM_GRID["atr_multiplier"]
    assert rep["verdict"] in ("BETTER", "KEEP_DEFAULT")


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_noise_with_costs_keeps_default(seed):
    import strategy_tuning as st
    rep = st.walk_forward_tune(make_df(1200, seed=seed), strategies.AlphaTrendStrategy, cost_pct=0.3)
    assert rep["verdict"] == "KEEP_DEFAULT"


def test_verdict_rules():
    import strategy_tuning as st
    assert st.verdict(40, 0.20, 0.10) == "BETTER"
    assert st.verdict(40, 0.12, 0.10) == "KEEP_DEFAULT"     # not 0.05R better
    assert st.verdict(5, 0.50, 0.00) == "KEEP_DEFAULT"      # too few out-of-sample trades
    assert st.verdict(40, -0.05, -0.30) == "KEEP_DEFAULT"   # better, but still losing
    assert st.verdict(40, 0.20, 0.10, se=0.10) == "KEEP_DEFAULT"   # gain is inside 2 standard errors (luck)
    assert st.verdict(40, 0.40, 0.10, se=0.10) == "BETTER"


def test_backtest_reports_spread_of_results():
    df = make_df()
    S = strategies.AlphaTrendStrategy
    bt = strategies.simulate_backtest(df, S.signals(df), cost_pct=0.1)
    assert bt["r_std"] > 0


def test_apply_refuses_unless_better_and_round_trips():
    import strategy_tuning as st
    sym = "T" + uuid.uuid4().hex[:6].upper()
    with pytest.raises(ValueError):
        st.apply(sym, "alpha_trend", {"verdict": "KEEP_DEFAULT", "recommended_params": {"rr_ratio": 2.0, "atr_multiplier": 1.5}})
    st.apply(sym, "alpha_trend", {"verdict": "BETTER", "recommended_params": {"rr_ratio": 2.5, "atr_multiplier": 2.0},
                                  "tuned_oos_avg_r": 0.2, "tuned_oos_trades": 30})
    assert st.get_params(sym, "alpha_trend") == {"rr_ratio": 2.5, "atr_multiplier": 2.0}
    st.clear(sym, "alpha_trend")
    assert st.get_params(sym, "alpha_trend") is None


def test_scanner_uses_override(monkeypatch):
    import scanner
    import strategy_tuning as st
    sym = "T" + uuid.uuid4().hex[:6].upper()
    monkeypatch.setattr(scanner, "get_market_candles", lambda *a, **k: make_df())
    monkeypatch.setattr(scanner, "_health_now", lambda: make_df()["timestamp"].iloc[-1].to_pydatetime())  # synthetic candles are from 2025
    monkeypatch.setattr(scanner, "drop_unclosed_bar", lambda df, interval: df)
    st.apply(sym, "liquidity_sweep", {"verdict": "BETTER", "recommended_params": {"rr_ratio": 3.0, "atr_multiplier": 1.0},
                                      "tuned_oos_avg_r": 0.2, "tuned_oos_trades": 30})
    res = scanner.scan_asset(sym, {"symbol": sym, "type": "crypto"}, include_candles=False)
    by_id = {s["strategy_id"]: s for s in res["strategies"]}
    assert by_id["liquidity_sweep"]["tuned"] is True
    assert by_id["liquidity_sweep"]["params"] == {"rr_ratio": 3.0, "atr_multiplier": 1.0}
    assert by_id["alpha_trend"]["tuned"] is False


# ---------------- custom strategies ----------------

GOOD_SPEC = {
    "name": "My EMA cross",
    "long": [{"if": "ema_cross_up", "fast": 9, "slow": 21}],
    "short": [{"if": "ema_cross_down", "fast": 9, "slow": 21}],
    "rr_ratio": 2.0, "atr_multiplier": 1.5,
}


def test_validate_rejects_bad_specs():
    import custom_strategy as cs
    bad = [
        {**GOOD_SPEC, "long": [{"if": "moon_phase"}]},
        {**GOOD_SPEC, "rr_ratio": 50},
        {**GOOD_SPEC, "long": [], "short": []},
        {**GOOD_SPEC, "long": [{"if": "ema_cross_up", "fast": 30, "slow": 10}]},
        {**GOOD_SPEC, "name": ""},
        {**GOOD_SPEC, "long": [{"if": "rsi_below", "level": 150}]},
    ]
    for spec in bad:
        with pytest.raises(ValueError):
            cs.validate_spec(spec)
    ok = cs.validate_spec(GOOD_SPEC)
    assert ok["id"].startswith("custom_") and ok["long"][0]["fast"] == 9


def test_custom_strategy_runs_like_built_in():
    import custom_strategy as cs
    strat = cs.CustomStrategy(cs.validate_spec(GOOD_SPEC))
    df = make_df()
    sig = strat.signals(df)
    assert set(sig.unique()) <= {-1, 0, 1} and (sig != 0).sum() > 5
    r = strat.run(df, cost_pct=0.1)
    assert r["strategy_id"] == strat.strategy_id and r["backtest"]["total_trades"] > 0
    assert r["params"] == {"rr_ratio": 2.0, "atr_multiplier": 1.5}


def test_custom_signal_fires_only_when_condition_starts():
    import custom_strategy as cs
    strat = cs.CustomStrategy(cs.validate_spec({"name": "Above EMA", "long": [{"if": "close_above_ema", "period": 20}],
                                                "short": [], "rr_ratio": 1.5, "atr_multiplier": 1.5}))
    df = make_df()
    sig = strat.signals(df)
    assert not ((sig == 1) & (sig.shift(1) == 1)).any()   # no two buy signals in a row


def test_save_load_delete_and_limit():
    import custom_strategy as cs
    for s in cs.load_all():
        cs.delete(s.strategy_id)
    saved = cs.save(GOOD_SPEC)
    assert [s.strategy_id for s in cs.load_all()] == [saved["id"]]
    with pytest.raises(ValueError):
        cs.save(GOOD_SPEC)                                   # same name twice
    for i in range(cs.MAX_CUSTOM - 1):
        cs.save({**GOOD_SPEC, "name": f"Copy {i}"})
    with pytest.raises(ValueError):
        cs.save({**GOOD_SPEC, "name": "One too many"})
    for s in cs.load_all():
        cs.delete(s.strategy_id)
    assert cs.load_all() == []


def test_scanner_includes_custom_strategies(monkeypatch):
    import custom_strategy as cs
    import scanner
    monkeypatch.setattr(scanner, "get_market_candles", lambda *a, **k: make_df())
    monkeypatch.setattr(scanner, "_health_now", lambda: make_df()["timestamp"].iloc[-1].to_pydatetime())  # synthetic candles are from 2025
    monkeypatch.setattr(scanner, "drop_unclosed_bar", lambda df, interval: df)
    saved = cs.save({**GOOD_SPEC, "name": "Scanner test " + uuid.uuid4().hex[:4]})
    try:
        res = scanner.scan_asset("BTC-USD", {"symbol": "BTC-USD", "type": "crypto"}, include_candles=False)
        assert saved["id"] in {s["strategy_id"] for s in res["strategies"]}
    finally:
        cs.delete(saved["id"])


# ---------------- API ----------------

@pytest.fixture()
def admin_client():
    import server
    c = TestClient(server.app)
    name = "f1" + uuid.uuid4().hex[:8]
    rute_db.create_user(name, auth.hash_password(PW), is_admin=True)
    assert c.post("/api/auth/login", json={"username": name, "password": PW}, headers=H).status_code == 200
    return c


def test_tune_api_admin_only_and_works(admin_client, monkeypatch):
    import lab_api
    monkeypatch.setattr(lab_api, "_candles", lambda symbol, interval: make_df(1200, seed=5))
    r = admin_client.post("/api/admin/tune", json={"symbol": "BTC-USD", "strategy_id": "macd_momentum"}, headers=H)
    assert r.status_code == 200, r.text
    assert r.json()["verdict"] in ("BETTER", "KEEP_DEFAULT")
    bad = admin_client.post("/api/admin/tune", json={"symbol": "BTC-USD", "strategy_id": "nope"}, headers=H)
    assert bad.status_code == 404


def test_custom_strategy_api(admin_client, monkeypatch):
    import lab_api
    monkeypatch.setattr(lab_api, "_candles", lambda symbol, interval: make_df())
    spec = {**GOOD_SPEC, "name": "API " + uuid.uuid4().hex[:4]}
    t = admin_client.post("/api/admin/custom-strategies/test", json={"spec": spec, "symbol": "EURUSD=X"}, headers=H)
    assert t.status_code == 200 and "backtest" in t.json()
    s = admin_client.post("/api/admin/custom-strategies", json={"spec": spec}, headers=H)
    assert s.status_code == 200, s.text
    sid = s.json()["id"]
    assert sid in {x["id"] for x in admin_client.get("/api/strategies").json()["custom"]}
    assert admin_client.delete(f"/api/admin/custom-strategies/{sid}", headers=H).status_code == 200
    bad = admin_client.post("/api/admin/custom-strategies", json={"spec": {**spec, "rr_ratio": 99}}, headers=H)
    assert bad.status_code == 400


def test_tuned_settings_only_apply_to_the_candle_size_they_were_tested_on():
    import strategy_tuning as st
    sym = "T" + uuid.uuid4().hex[:6].upper()
    st.apply(sym, "macd_momentum", {"verdict": "BETTER", "interval": "1h",
                                    "recommended_params": {"rr_ratio": 2.5, "atr_multiplier": 2.0},
                                    "tuned_oos_avg_r": 0.2, "tuned_oos_trades": 30})
    assert st.get_params(sym, "macd_momentum", "1h") == {"rr_ratio": 2.5, "atr_multiplier": 2.0}
    assert st.get_params(sym, "macd_momentum", "15m") is None
    assert st.get_params(sym, "macd_momentum", "1d") is None


def test_scanner_passes_its_candle_size_to_tuning(monkeypatch):
    import scanner
    import strategy_tuning as st
    asked = []
    monkeypatch.setattr(scanner, "get_market_candles", lambda *a, **k: make_df())
    monkeypatch.setattr(scanner, "_health_now", lambda: make_df()["timestamp"].iloc[-1].to_pydatetime())
    monkeypatch.setattr(scanner, "drop_unclosed_bar", lambda df, interval: df)
    monkeypatch.setattr(st, "get_params", lambda sym, sid, interval=None: asked.append(interval))
    scanner.scan_asset("AAA", {"symbol": "AAA", "type": "crypto"}, interval="4h", include_candles=False)
    assert asked and set(asked) == {"4h"}
