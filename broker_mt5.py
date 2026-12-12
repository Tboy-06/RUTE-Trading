"""
MetaTrader 5 DEMO account (forex and gold). Optional.

Needs the free MetaTrader 5 desktop app installed and logged in to a demo account
from any broker, plus `pip install MetaTrader5` (Windows only). RUTE checks the
account's trade mode and refuses anything that is not a demo account.
"""

import re
from typing import Any, Dict, Optional, Tuple

from broker_interface import Broker, BrokerError

_FX = re.compile(r"^([A-Z]{3})([A-Z]{3})=X$")
_SPECIAL = {"GC=F": "XAUUSD", "SI=F": "XAGUSD"}


class MT5Demo(Broker):
    name = "mt5_demo"
    label = "MetaTrader 5 (demo)"
    markets = ("forex", "commodity")
    key_fields = ("login", "password", "server")

    def __init__(self, login: str, password: str, server: str, mt5_module=None):
        self.login, self.password, self.server = str(login), password, server
        self._mt5 = mt5_module
        self._connected = False

    @property
    def mt5(self):
        if self._mt5 is None:
            try:
                import MetaTrader5  # type: ignore
            except ImportError:
                raise BrokerError("MetaTrader5 is not installed. Run: venv\\Scripts\\pip install MetaTrader5 "
                                  "and install the MetaTrader 5 desktop app.")
            self._mt5 = MetaTrader5
        return self._mt5

    @staticmethod
    def supports(asset_type: str, action: str) -> Tuple[bool, str]:
        if asset_type in ("forex", "commodity"):
            return True, ""
        return False, f"The MT5 demo connection is set up for forex and gold, not {asset_type}."

    @staticmethod
    def broker_symbol(symbol: str) -> Optional[str]:
        s = symbol.upper()
        if s in _SPECIAL:
            return _SPECIAL[s]
        m = _FX.match(s)
        return f"{m.group(1)}{m.group(2)}" if m else None

    def connect(self) -> None:
        if self._connected:
            return
        mt5 = self.mt5
        try:
            login = int(self.login)
        except ValueError:
            raise BrokerError("The MT5 login must be the account number.")
        if not mt5.initialize(login=login, password=self.password, server=self.server):
            raise BrokerError("Could not connect to MetaTrader 5. Is the desktop app installed and open?")
        info = mt5.account_info()
        if info is None or info.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO:
            mt5.shutdown()
            raise BrokerError("This MT5 account is not a demo account. RUTE only trades demo accounts.")
        self._connected = True

    def _lots(self, sym: str, qty_units: float) -> float:
        info = self.mt5.symbol_info(sym)
        if info is None:
            raise BrokerError(f"{sym} is not available on this MT5 account.")
        if not info.visible:
            self.mt5.symbol_select(sym, True)
        lots = qty_units / float(info.trade_contract_size or 100000)
        step = float(info.volume_step or 0.01)
        lots = int(lots / step) * step
        if lots < float(info.volume_min or 0.01):
            raise BrokerError(f"Position is smaller than the minimum lot for {sym}.")
        return round(min(lots, float(info.volume_max or 100)), 2)

    def place_market_order(self, symbol, asset_type, action, qty, sl, tp) -> Dict[str, Any]:
        ok, reason = self.supports(asset_type, action)
        if not ok:
            raise BrokerError(reason)
        self.connect()
        mt5 = self.mt5
        sym = self.broker_symbol(symbol)
        if not sym:
            raise BrokerError(f"No MT5 symbol for {symbol}.")
        lots = self._lots(sym, qty)
        tick = mt5.symbol_info_tick(sym)
        buy = action == "BUY"
        req = {"action": mt5.TRADE_ACTION_DEAL, "symbol": sym, "volume": lots,
               "type": mt5.ORDER_TYPE_BUY if buy else mt5.ORDER_TYPE_SELL,
               "price": tick.ask if buy else tick.bid, "sl": float(sl), "tp": float(tp),
               "deviation": 20, "magic": 606, "comment": "RUTE",
               "type_time": mt5.ORDER_TIME_GTC, "type_filling": mt5.ORDER_FILLING_IOC}
        res = mt5.order_send(req)
        if res is None or res.retcode != mt5.TRADE_RETCODE_DONE:
            raise BrokerError(f"MT5 refused the order ({getattr(res, 'comment', 'no reply')}).")
        contract = float(mt5.symbol_info(sym).trade_contract_size or 100000)
        return {"order_id": str(res.order), "fill_price": float(res.price), "qty": lots * contract}

    def close(self, position: Dict[str, Any], price: float) -> Optional[float]:
        self.connect()
        mt5 = self.mt5
        sym = self.broker_symbol(position["symbol"])
        open_pos = [p for p in (mt5.positions_get(symbol=sym) or []) if str(p.ticket) == str(position.get("broker_order_id"))
                    or p.comment == "RUTE"]
        if not open_pos:
            return price  # already closed at the broker (its stop or target)
        p = open_pos[0]
        tick = mt5.symbol_info_tick(sym)
        closing_buy = p.type == mt5.ORDER_TYPE_SELL
        res = mt5.order_send({"action": mt5.TRADE_ACTION_DEAL, "symbol": sym, "volume": p.volume,
                              "type": mt5.ORDER_TYPE_BUY if closing_buy else mt5.ORDER_TYPE_SELL,
                              "position": p.ticket, "price": tick.ask if closing_buy else tick.bid,
                              "deviation": 20, "magic": 606, "comment": "RUTE close",
                              "type_time": mt5.ORDER_TIME_GTC, "type_filling": mt5.ORDER_FILLING_IOC})
        if res is None or res.retcode != mt5.TRADE_RETCODE_DONE:
            raise BrokerError("MT5 could not close the position.")
        return float(res.price)

    def test_connection(self) -> Dict[str, Any]:
        self.connect()
        info = self.mt5.account_info()
        return {"ok": True, "account": {"login": info.login, "balance": info.balance, "currency": info.currency,
                                        "mode": "demo"}}
