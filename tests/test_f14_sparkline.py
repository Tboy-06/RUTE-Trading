"""Each market in a scan carries its recent closes, so the Markets page can draw a sparkline."""
import scanner
from synthetic import make_df


def test_scan_result_carries_recent_closes(monkeypatch):
    df = make_df()
    monkeypatch.setattr(scanner, "get_market_candles", lambda *a, **k: df)
    monkeypatch.setattr(scanner, "_health_now", lambda: df["timestamp"].iloc[-1].to_pydatetime())
    monkeypatch.setattr(scanner, "drop_unclosed_bar", lambda d, interval: d)
    res = scanner.scan_asset("AAA", {"symbol": "AAA", "type": "crypto"}, include_candles=False)
    spark = res["spark"]
    assert len(spark) == scanner.SPARK_POINTS
    assert spark[-1] == round(float(df["close"].iloc[-1]), 10)
    assert all(isinstance(v, float) for v in spark)
