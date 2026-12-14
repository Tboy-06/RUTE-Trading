"""Phase 5: encrypted broker keys, practice-only broker adapters, routing, auto mode, kill switch, alerts.
No test touches the network: brokers get a fake HTTP session."""

import hashlib
import hmac
import time
import uuid

import pytest

import paper_engine as pe
import rute_db


def new_user(**settings):
    uid = rute_db.create_user(f"b-{uuid.uuid4().hex[:10]}", None)
    pe.ensure_account(uid)
    if settings:
        rute_db.update_settings(uid, settings)
    return uid


class FakeResponse:
    def __init__(self, status=200, data=None):
        self.status_code = status
        self._data = data if data is not None else {}
        self.text = str(self._data)

    def json(self):
        return self._data


class FakeHTTP:
    """Records requests; answers from a {(method, path-prefix): response} table."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def request(self, method, url, **kw):
        self.calls.append((method, url, kw))
        for (m, prefix), resp in self.routes.items():
            if m == method and prefix in url:
                return resp(kw) if callable(resp) else resp
        return FakeResponse(404, {"message": "not found"})


# ---------------------------------------------------------------
# Encrypted key storage
# ---------------------------------------------------------------

def test_encrypt_roundtrip_hides_secret():
    import secrets_store as ss
    token = ss.encrypt("my-secret-key-123")
    assert "my-secret-key-123" not in token
    assert ss.decrypt(token) == "my-secret-key-123"


def test_broker_keys_saved_encrypted_per_user():
    import secrets_store as ss
    a, b = new_user(), new_user()
    ss.save_broker_keys(a, "alpaca_paper", {"key_id": "PKTEST123456", "secret": "s3cr3t-value"})
    assert ss.load_broker_keys(a, "alpaca_paper") == {"key_id": "PKTEST123456", "secret": "s3cr3t-value"}
    assert ss.load_broker_keys(b, "alpaca_paper") is None
    conn = rute_db.connect()
    raw = conn.execute("SELECT encrypted FROM broker_keys WHERE user_id = ?", (a,)).fetchone()[0]
    conn.close()
    assert "s3cr3t-value" not in raw and "PKTEST123456" not in raw
    listed = ss.list_saved(a)
    assert listed[0]["broker"] == "alpaca_paper"
    assert "s3cr3t" not in str(listed) and listed[0]["hint"].endswith("3456")
    ss.delete_broker_keys(a, "alpaca_paper")
    assert ss.load_broker_keys(a, "alpaca_paper") is None


# ---------------------------------------------------------------
# Practice-only guards
# ---------------------------------------------------------------

def test_alpaca_refuses_live_url():
    from broker_alpaca import AlpacaPaper
    from broker_interface import BrokerError
    with pytest.raises(BrokerError):
        AlpacaPaper("k", "s", base_url="https://api.alpaca.markets")


def test_binance_refuses_live_url():
    from broker_binance import BinanceTestnet
    from broker_interface import BrokerError
    with pytest.raises(BrokerError):
        BinanceTestnet("k", "s", base_url="https://api.binance.com")


def test_mt5_refuses_real_account():
    from broker_mt5 import MT5Demo
    from broker_interface import BrokerError

    class FakeMT5:
        ACCOUNT_TRADE_MODE_DEMO, ACCOUNT_TRADE_MODE_REAL = 0, 2

        def initialize(self, **kw):
            return True

        def account_info(self):
            return type("A", (), {"trade_mode": 2, "login": 1, "balance": 100.0, "currency": "USD"})()

        def shutdown(self):
            pass

    with pytest.raises(BrokerError, match="demo"):
        MT5Demo("1", "pw", "Server-Demo", mt5_module=FakeMT5()).connect()


# ---------------------------------------------------------------
# Adapters
# ---------------------------------------------------------------

def test_alpaca_stock_bracket_order():
    from broker_alpaca import AlpacaPaper
    http = FakeHTTP({
        ("POST", "/v2/orders"): FakeResponse(200, {"id": "ord-1", "status": "accepted"}),
        ("GET", "/v2/orders/ord-1"): FakeResponse(200, {"id": "ord-1", "status": "filled",
                                                       "filled_avg_price": "190.5", "filled_qty": "5"}),
    })
    br = AlpacaPaper("PKKEY", "SECRET", http=http)
    res = br.place_market_order("AAPL", "stock", "BUY", 5.7, sl=185.0, tp=200.0)
    method, url, kw = http.calls[0]
    body = kw["json"]
    assert url.startswith("https://paper-api.alpaca.markets/v2/orders")
    assert body["symbol"] == "AAPL" and body["side"] == "buy" and body["qty"] == "5"   # whole shares
    assert body["order_class"] == "bracket"
    assert float(body["stop_loss"]["stop_price"]) == 185.0
    assert float(body["take_profit"]["limit_price"]) == 200.0
    assert kw["headers"]["APCA-API-KEY-ID"] == "PKKEY"
    assert res == {"order_id": "ord-1", "fill_price": 190.5, "qty": 5.0}


def test_alpaca_crypto_symbol_and_no_short():
    from broker_alpaca import AlpacaPaper
    ok, _ = AlpacaPaper.supports("crypto", "BUY")
    assert ok
    ok, reason = AlpacaPaper.supports("crypto", "SELL")
    assert not ok and "short" in reason.lower()
    ok, _ = AlpacaPaper.supports("forex", "BUY")
    assert not ok
    assert AlpacaPaper.broker_symbol("BTC-USD", "crypto") == "BTC/USD"


def test_binance_signs_and_rounds_quantity():
    from broker_binance import BinanceTestnet
    http = FakeHTTP({
        ("GET", "/api/v3/exchangeInfo"): FakeResponse(200, {"symbols": [{"symbol": "BTCUSDT", "filters": [
            {"filterType": "LOT_SIZE", "stepSize": "0.00100000", "minQty": "0.00100000"}]}]}),
        ("POST", "/api/v3/order"): FakeResponse(200, {"orderId": 42, "executedQty": "0.123",
                                                     "fills": [{"price": "100", "qty": "0.1"},
                                                               {"price": "110", "qty": "0.023"}]}),
    })
    br = BinanceTestnet("APIKEY", "SECRET", http=http)
    res = br.place_market_order("BTC-USD", "crypto", "BUY", 0.12345, sl=90, tp=120)
    method, url, kw = [c for c in http.calls if c[0] == "POST"][0]
    params = kw["params"]
    assert params["quantity"] == "0.123" and params["side"] == "BUY" and params["symbol"] == "BTCUSDT"
    unsigned = "&".join(f"{k}={v}" for k, v in params.items() if k != "signature")
    assert params["signature"] == hmac.new(b"SECRET", unsigned.encode(), hashlib.sha256).hexdigest()
    assert kw["headers"]["X-MBX-APIKEY"] == "APIKEY"
    assert res["order_id"] == "42" and res["qty"] == pytest.approx(0.123)
    assert res["fill_price"] == pytest.approx((100 * 0.1 + 110 * 0.023) / 0.123)
    ok, reason = BinanceTestnet.supports("crypto", "SELL")
    assert not ok


# ---------------------------------------------------------------
# Routing
# ---------------------------------------------------------------

SETUP = {"symbol": "AAPL", "name": "Apple", "type": "stock", "action": "BUY", "entry": 190.0, "sl": 185.0,
         "tp1": 200.0, "cost_pct": 0.05, "strategy": "T", "strategy_id": "t"}
CHECK = {"sizing": {"qty": 20.0}, "checks": []}


def test_routes_to_paper_by_default():
    import brokers
    uid = new_user()
    pos = brokers.place_trade(rute_db.get_user(uid), SETUP, 190.0, CHECK)
    assert pos["broker"] == "paper"


def test_broker_without_keys_is_refused():
    import brokers
    from broker_interface import BrokerError
    uid = new_user(default_broker="alpaca_paper")
    with pytest.raises(BrokerError, match="keys"):
        brokers.place_trade(rute_db.get_user(uid), SETUP, 190.0, CHECK)


def test_routes_to_broker_and_records_fill(monkeypatch):
    import brokers

    class FakeBroker:
        name = "alpaca_paper"

        @staticmethod
        def supports(asset_type, action):
            return True, ""

        def place_market_order(self, symbol, asset_type, action, qty, sl, tp):
            return {"order_id": "X1", "fill_price": 190.2, "qty": 20.0}

        def close(self, pos, price):
            return price

    monkeypatch.setattr(brokers, "get_adapter", lambda uid, name: FakeBroker())
    uid = new_user(default_broker="alpaca_paper")
    pos = brokers.place_trade(rute_db.get_user(uid), SETUP, 190.0, CHECK)
    assert pos["broker"] == "alpaca_paper" and pos["broker_order_id"] == "X1"
    assert pos["entry_price"] == pytest.approx(190.2)
    # Practice-account trades do not change the built-in paper balance
    assert pe.account_summary(uid, price_fn=lambda s: 0.0, with_prices=False)["balance"] == 10_000


def test_checker_blocks_market_broker_cannot_trade():
    import trade_checker as tc
    s = dict(rute_db.DEFAULT_SETTINGS, default_broker="binance_testnet")
    acct = {"balance": 10_000.0, "day_start_balance": 10_000.0, "realized_today": 0, "unrealized_pnl": 0,
            "open_positions": []}
    setup = dict(SETUP, symbol="BTC-USD", type="crypto", action="SELL", entry=100, sl=105, tp1=90, risk=5,
                 total_trades=100, avg_r=0.2, generated_at=time.time(), interval="1h")
    r = tc.check_trade(1, setup, 100.0, settings=s, account=acct, price_fn=lambda x: 0.0,
                       news_events=[], spread_fn=lambda x: None)
    assert next(c for c in r["checks"] if c["id"] == "broker")["level"] == "BLOCK"


# ---------------------------------------------------------------
# Auto mode
# ---------------------------------------------------------------

def auto_setup(**kw):
    s = {"symbol": "ETH-USD", "name": "Ethereum", "type": "crypto", "action": "BUY", "interval": "1h",
         "entry": 100.0, "sl": 95.0, "tp1": 110.0, "risk": 5.0, "cost_pct": 0.0, "total_trades": 150,
         "avg_r": 0.2, "proven": True, "edge": "POSITIVE", "opportunity_score": 25.0, "bars_since_signal": 0,
         "generated_at": time.time(), "strategy": "T", "strategy_id": "t"}
    s.update(kw)
    return s


def run_auto(uid, setups, live=100.1):
    import auto_trader
    return auto_trader.run_for_user(rute_db.get_user(uid), setups, price_fn=lambda s: live,
                                    check_kwargs={"news_events": [], "spread_fn": lambda s: None})


def test_auto_off_does_nothing():
    uid = new_user()
    assert run_auto(uid, [auto_setup()]) == []


def test_auto_takes_only_clean_proven_setups():
    uid = new_user(auto_mode=True, auto_min_score=10)
    results = run_auto(uid, [
        auto_setup(symbol="ETH-USD"),
        auto_setup(symbol="SOL-USD", proven=False, edge="UNPROVEN", opportunity_score=None),
        auto_setup(symbol="ADA-USD", edge="NEGATIVE", avg_r=-0.1, opportunity_score=-5),
        auto_setup(symbol="XRP-USD", opportunity_score=5),          # below minimum score
        auto_setup(symbol="DOT-USD", tp1=106.0),                    # low reward -> WARN -> skipped
    ])
    taken = [r["symbol"] for r in results if r["taken"]]
    assert taken == ["ETH-USD"]
    pos = pe.open_positions(uid)
    assert len(pos) == 1 and pos[0]["source"] == "auto"


def test_auto_respects_daily_cap_and_kill_switch():
    uid = new_user(auto_mode=True, auto_max_trades_per_day=1)
    run_auto(uid, [auto_setup(symbol="ETH-USD"), auto_setup(symbol="LINK-USD")])
    assert len(pe.open_positions(uid)) == 1
    uid2 = new_user(auto_mode=True, kill_switch=True)
    assert run_auto(uid2, [auto_setup()]) == []


# ---------------------------------------------------------------
# Kill switch
# ---------------------------------------------------------------

def test_kill_switch_closes_everything():
    import risk_controls
    uid = new_user()
    for sym in ("ETH-USD", "SOL-USD"):
        pe.open_position(uid, auto_setup(symbol=sym), 100.0, 1.0, price_fn=lambda s: 0.0)
    out = risk_controls.kill_switch(uid, on=True, close_all=True, price_fn=lambda s: 101.0)
    assert out["closed"] == 2 and pe.open_positions(uid) == []
    assert rute_db.get_settings(uid)["kill_switch"] is True


# ---------------------------------------------------------------
# Telegram alerts
# ---------------------------------------------------------------

def test_alert_sent_to_users_chat():
    import notifier
    import secrets_store as ss
    ss.save_app_secret("telegram_bot_token", "123:ABC")
    uid = new_user(telegram_chat_id="5550001")
    sent = []
    ok = notifier.notify_user(uid, "hello", sender=lambda token, chat, text: sent.append((token, chat, text)))
    assert ok and sent == [("123:ABC", "5550001", "hello")]


def test_alert_skipped_without_chat_and_never_raises():
    import notifier
    uid = new_user()
    assert notifier.notify_user(uid, "x", sender=lambda *a: None) is False

    def boom(*a):
        raise RuntimeError("network down")
    uid2 = new_user(telegram_chat_id="1")
    assert notifier.notify_user(uid2, "x", sender=boom) is False


def test_alert_text_for_closed_trade():
    import notifier
    text = notifier.format_event("position_closed", {"symbol": "ETH-USD", "action": "BUY", "exit_reason": "STOP_LOSS",
                                                     "pnl": -100.0, "r_result": -1.0, "broker": "paper"})
    assert "ETH-USD" in text and "-1.00R" in text and "STOP_LOSS" in text


def test_keys_from_another_master_key_count_as_missing():
    """A data folder copied to a new laptop: the old keys cannot be read. RUTE must say so, not crash."""
    import uuid
    from cryptography.fernet import Fernet
    import rute_db
    import secrets_store
    uid = rute_db.create_user("k" + uuid.uuid4().hex[:8], None)
    other = Fernet(Fernet.generate_key()).encrypt(b'{"key_id": "ABCD1234", "secret": "x"}').decode()
    conn = rute_db.connect()
    conn.execute("INSERT INTO broker_keys (user_id, broker, encrypted, updated_at) VALUES (?, 'alpaca_paper', ?, 0)",
                 (uid, other))
    conn.commit()
    conn.close()
    assert secrets_store.load_broker_keys(uid, "alpaca_paper") is None
    saved = secrets_store.list_saved(uid)
    assert saved[0]["broker"] == "alpaca_paper" and "again" in saved[0]["hint"]
    rute_db.set_app_setting("secret:unreadable_test", other)
    assert secrets_store.load_app_secret("unreadable_test") is None
