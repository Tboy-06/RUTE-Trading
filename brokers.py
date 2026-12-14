"""
Order routing: the built-in paper account, or a free practice account at a broker
(Alpaca paper, Binance Spot Testnet, MetaTrader 5 demo). Never a real-money account.
"""

from typing import Any, Dict, Optional, Tuple

import paper_engine
import rute_db
import secrets_store
from broker_alpaca import AlpacaPaper
from broker_binance import BinanceTestnet
from broker_interface import BrokerError
from broker_mt5 import MT5Demo

ADAPTERS = {
    AlpacaPaper.name: AlpacaPaper,
    BinanceTestnet.name: BinanceTestnet,
    MT5Demo.name: MT5Demo,
}

CATALOG = [
    {"name": "paper", "label": "Built-in paper account", "markets": ["crypto", "forex", "stock", "index", "commodity"],
     "key_fields": [], "signup": None},
    {"name": AlpacaPaper.name, "label": AlpacaPaper.label, "markets": list(AlpacaPaper.markets),
     "key_fields": list(AlpacaPaper.key_fields), "signup": "https://app.alpaca.markets/signup"},
    {"name": BinanceTestnet.name, "label": BinanceTestnet.label, "markets": list(BinanceTestnet.markets),
     "key_fields": list(BinanceTestnet.key_fields), "signup": "https://testnet.binance.vision/"},
    {"name": MT5Demo.name, "label": MT5Demo.label, "markets": list(MT5Demo.markets),
     "key_fields": list(MT5Demo.key_fields), "signup": "https://www.metatrader5.com/en/download"},
]

_cache: Dict[Tuple[int, str], Any] = {}


def supports(broker: str, asset_type: str, action: str) -> Tuple[bool, str]:
    if broker == "paper":
        return True, ""
    cls = ADAPTERS.get(broker)
    if not cls:
        return False, f"Unknown broker {broker}."
    return cls.supports(asset_type, action)


def get_adapter(user_id: int, name: str):
    cls = ADAPTERS.get(name)
    if not cls:
        raise BrokerError(f"Unknown broker {name}.")
    keys = secrets_store.load_broker_keys(user_id, name)
    if not keys:
        raise BrokerError(f"No keys saved for {cls.label}. Add them in Settings, under Where trades go.")
    key = (user_id, name)
    if key not in _cache:
        _cache[key] = cls(**{f: keys.get(f, "") for f in cls.key_fields})
    return _cache[key]


def forget_adapter(user_id: int, name: str) -> None:
    _cache.pop((user_id, name), None)


def place_trade(user: Dict[str, Any], setup: Dict[str, Any], live_price: float,
                check_result: Dict[str, Any], source: str = "manual") -> Dict[str, Any]:
    qty = check_result["sizing"]["qty"]
    broker = rute_db.get_settings(user["id"]).get("default_broker", "paper")
    if broker == "paper":
        return paper_engine.open_position(user["id"], setup, live_price, qty,
                                          checks=check_result["checks"], source=source)

    adapter = get_adapter(user["id"], broker)
    ok, reason = adapter.supports(setup.get("type", ""), setup["action"])
    if not ok:
        raise BrokerError(reason)
    res = adapter.place_market_order(setup["symbol"], setup.get("type", ""), setup["action"], qty,
                                     float(setup["sl"]), float(setup["tp1"]))
    return paper_engine.open_position(user["id"], setup, live_price, float(res["qty"]),
                                      checks=check_result["checks"], source=source, broker=broker,
                                      broker_order_id=res["order_id"], fill_price=res.get("fill_price") or live_price)


def _closer_for(name: str):
    def close(position: Dict[str, Any], price: float) -> Optional[float]:
        try:
            return get_adapter(position["user_id"], name).close(position, price)
        except BrokerError as e:
            paper_engine.logger.error(f"{name} close failed for position {position['id']}: {e}")
            return None
    return close


for _name in ADAPTERS:
    paper_engine.CLOSERS[_name] = _closer_for(_name)
