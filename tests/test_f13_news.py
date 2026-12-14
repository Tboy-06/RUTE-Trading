"""Headlines and the VIX: each refreshes on its own, and a failed fetch never shows a made-up number."""
import rute_news_lens as nl


class _Vix:
    status_code = 200

    def __init__(self, v):
        self.v = v

    def json(self):
        return {"chart": {"result": [{"indicators": {"quote": [{"close": [self.v]}]}}]}}


def test_vix_refreshes_even_when_headlines_were_just_fetched(monkeypatch):
    monkeypatch.setattr(nl, "_NEWS_CACHE", {"timestamp": 0, "headlines": [], "regime": {}})
    monkeypatch.setattr(nl.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(OSError("offline")))
    clock = [1000.0]
    monkeypatch.setattr(nl.time, "time", lambda: clock[0])
    monkeypatch.setattr(nl.requests, "get", lambda *a, **k: _Vix(15.0))
    assert nl.RuteNewsLens.evaluate_market_regime()["vix"] == 15.0
    clock[0] += nl.CACHE_TTL + 1                       # the VIX is now stale
    nl.RuteNewsLens.get_live_headlines()               # the page asks for headlines first
    monkeypatch.setattr(nl.requests, "get", lambda *a, **k: _Vix(31.0))
    assert nl.RuteNewsLens.evaluate_market_regime()["vix"] == 31.0


def test_failed_vix_fetch_gives_no_number(monkeypatch):
    monkeypatch.setattr(nl, "_NEWS_CACHE", {"timestamp": 0, "headlines": [], "regime": {}})
    monkeypatch.setattr(nl.requests, "get", lambda *a, **k: (_ for _ in ()).throw(OSError("offline")))
    reg = nl.RuteNewsLens.evaluate_market_regime()
    assert reg["vix"] is None
