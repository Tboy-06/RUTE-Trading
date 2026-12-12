"""Feature 10: every setup is graded best / riskier / avoid, with plain reasons and risks."""

from setup_grade import grade, level_order


def setup(**kw):
    s = {"symbol": "BTC-USD", "action": "BUY", "proven": True, "total_trades": 120, "avg_r": 0.25,
         "profit_factor": 1.5, "win_rate": 45.0, "max_drawdown_r": 6.0, "rr": 2.0,
         "data_health": {"status": "OK", "issues": []},
         "mtf": {"m15": {"trend": "BULLISH"}, "h1": {"trend": "BULLISH"}, "macro": {"trend": "BULLISH_BIAS"}}}
    s.update(kw)
    return s


def test_strong_proven_setup_is_a_best_pick():
    g = grade(setup(), min_trades=20)
    assert g["level"] == "best"
    assert any("+0.25R" in w for w in g["why"])
    assert g["risks"], "even a best pick must say what can go wrong"


def test_unproven_is_avoid():
    g = grade(setup(proven=False, total_trades=8), min_trades=20)
    assert g["level"] == "avoid"
    assert any("8 " in r for r in g["risks"])


def test_losing_after_costs_is_avoid():
    g = grade(setup(avg_r=-0.05, profit_factor=0.9), min_trades=20)
    assert g["level"] == "avoid"
    assert any("lost" in r for r in g["risks"])


def test_bad_data_is_avoid():
    g = grade(setup(data_health={"status": "BAD", "issues": [{"message": "Stale candles"}]}), min_trades=20)
    assert g["level"] == "avoid"


def test_small_edge_is_riskier():
    assert grade(setup(avg_r=0.05), min_trades=20)["level"] == "riskier"


def test_weak_profit_factor_is_riskier():
    assert grade(setup(profit_factor=1.1), min_trades=20)["level"] == "riskier"


def test_higher_timeframes_against_the_trade_is_riskier():
    mtf = {"m15": {"trend": "BULLISH"}, "h1": {"trend": "BEARISH"}, "macro": {"trend": "BEARISH"}}
    g = grade(setup(mtf=mtf), min_trades=20)
    assert g["level"] == "riskier"
    assert any("against" in r for r in g["risks"])


def test_missing_timeframe_data_still_grades():
    g = grade(setup(mtf=None), min_trades=20)
    assert g["level"] in ("best", "riskier")


def test_sell_uses_bearish_timeframes():
    mtf = {"m15": {"trend": "BEARISH"}, "h1": {"trend": "BEARISH"}, "macro": {"trend": "BEARISH"}}
    assert grade(setup(action="SELL", mtf=mtf), min_trades=20)["level"] == "best"


def test_order_puts_best_first():
    assert level_order("best") > level_order("riskier") > level_order("avoid")


def test_scan_sorts_by_grade(monkeypatch):
    import scanner
    a = {"proven": True, "opportunity_score": 90.0, "grade": {"level": "riskier"}}
    b = {"proven": True, "opportunity_score": 10.0, "grade": {"level": "best"}}
    c = {"proven": False, "opportunity_score": None, "grade": {"level": "avoid"}}
    assert sorted([a, c, b], key=scanner._sort_key, reverse=True) == [b, a, c]


def test_tiny_coin_keeps_its_stop_and_target():
    # FLOKI trades near 0.000014: rounding to 6 decimals put the stop on the entry.
    from strategies import make_setup
    s = make_setup("SELL", 0.0000140041, 0.00000005, 2.0, 2.0)
    assert s["sl"] > s["entry"] > s["tp1"] > s["tp2"]
    assert abs((s["sl"] - s["entry"]) - s["risk"]) / s["risk"] < 1e-6


def test_rebase_keeps_tiny_distances():
    import scanner
    base = {"entry": 0.0000140041, "sl": 0.0000141605, "tp1": 0.0000136913, "tp2": 0.0000135349}
    out = scanner._rebase_setup(base, 0.0000141)
    assert out["sl"] > out["entry"] > out["tp1"]
    assert abs((out["sl"] - out["entry"]) - (base["sl"] - base["entry"])) < 1e-12
