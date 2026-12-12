import os
import sys
import tempfile

# Every test run uses its own throwaway data folder, never the real databases.
_TMP = tempfile.mkdtemp(prefix="rute-test-")
os.environ["RUTE_DATA_DIR"] = _TMP
os.environ.setdefault("RUTE_SECRET_KEY_FILE", os.path.join(_TMP, "secret.key"))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    """Tests never touch the internet: no news calendar, no live spreads, no Telegram."""
    import econ_calendar
    import trade_checker
    monkeypatch.setattr(econ_calendar, "get_events", lambda fetch=None: [])
    monkeypatch.setattr(trade_checker, "_binance_spread", lambda symbol: None)
    yield
