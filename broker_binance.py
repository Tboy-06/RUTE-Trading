"""
Binance Spot TESTNET (free; log in at testnet.binance.vision with GitHub to get keys).
Crypto only, practice money only. Only https://testnet.binance.vision is ever used.

Spot accounts cannot short, so only BUY setups work. Stops and targets are
managed by RUTE's monitor (spot market orders have no attached bracket).
"""

import hashlib
import hmac
import math
import re
import time
from typing import Any, Dict, Optional, Tuple

from broker_interface import Broker, BrokerError, HTTPMixin

TESTNET_URL = "https://testnet.binance.vision"


class BinanceTestnet(HTTPMixin, Broker):
    name = "binance_testnet"
    label = "Binance Spot Testnet"
    markets = ("crypto",)
    key_fields = ("api_key", "secret")

    def __init__(self, api_key: str, secret: str, http=None, base_url: str = TESTNET_URL):
        if base_url.rstrip("/") != TESTNET_URL:
            raise BrokerError("RUTE only connects to the Binance Spot Testnet.")
        if not api_key or not secret:
            raise BrokerError("Binance Testnet needs the API key and the secret key.")
        self.base = TESTNET_URL
        self.http = http
        self.api_key = api_key
        self.secret = secret.encode()
        self._steps: Dict[str, Tuple[float, float]] = {}

    @staticmethod
    def supports(asset_type: str, action: str) -> Tuple[bool, str]:
        if asset_type != "crypto":
            return False, "Binance Testnet only trades crypto."
        if action == "SELL":
            return False, "Binance spot cannot short (sell first). Only BUY setups work there."
        return True, ""

    @staticmethod
    def broker_symbol(symbol: str) -> str:
        base = re.sub(r"[0-9]+$", "", symbol.split("-")[0].upper())
        return f"{base}USDT"

    def _signed(self, method: str, path: str, params: Dict[str, Any]):
        params = dict(params)
        params["timestamp"] = int(time.time() * 1000)
        params["recvWindow"] = 5000
        query = "&".join(f"{k}={v}" for k, v in params.items())
        params["signature"] = hmac.new(self.secret, query.encode(), hashlib.sha256).hexdigest()
        return self._request(method, f"{self.base}{path}", params=params, headers={"X-MBX-APIKEY": self.api_key})

    def _lot(self, bsym: str) -> Tuple[float, float]:
        if bsym not in self._steps:
            resp = self._request("GET", f"{self.base}/api/v3/exchangeInfo", params={"symbol": bsym})
            if resp.status_code != 200:
                raise BrokerError(f"Binance Testnet does not list {bsym}.")
            step, min_qty = 0.0, 0.0
            for s in resp.json().get("symbols", []):
                for f in s.get("filters", []):
                    if f.get("filterType") == "LOT_SIZE":
                        step, min_qty = float(f["stepSize"]), float(f["minQty"])
            self._steps[bsym] = (step, min_qty)
        return self._steps[bsym]

    @staticmethod
    def _round_down(qty: float, step: float) -> str:
        if step <= 0:
            return f"{qty:.8f}".rstrip("0").rstrip(".")
        decimals = max(0, -int(math.floor(math.log10(step))))
        units = math.floor(qty / step + 1e-9)
        return f"{units * step:.{decimals}f}"

    def _market(self, bsym: str, side: str, qty: float) -> Dict[str, Any]:
        step, min_qty = self._lot(bsym)
        q = self._round_down(qty, step)
        if float(q) <= 0 or float(q) < min_qty:
            raise BrokerError(f"Order size {qty:g} is below Binance's minimum for {bsym}.")
        resp = self._signed("POST", "/api/v3/order", {"symbol": bsym, "side": side, "type": "MARKET",
                                                     "quantity": q, "newOrderRespType": "FULL"})
        if resp.status_code != 200:
            raise BrokerError(f"Binance Testnet refused the order: {self._error_text(resp)}")
        data = resp.json()
        fills = data.get("fills") or []
        filled = sum(float(f["qty"]) for f in fills)
        avg = sum(float(f["price"]) * float(f["qty"]) for f in fills) / filled if filled else None
        return {"order_id": str(data.get("orderId")), "fill_price": avg,
                "qty": float(data.get("executedQty") or q)}

    def place_market_order(self, symbol, asset_type, action, qty, sl, tp) -> Dict[str, Any]:
        ok, reason = self.supports(asset_type, action)
        if not ok:
            raise BrokerError(reason)
        return self._market(self.broker_symbol(symbol), "BUY", qty)

    def close(self, position: Dict[str, Any], price: float) -> Optional[float]:
        res = self._market(self.broker_symbol(position["symbol"]), "SELL", float(position["qty"]))
        return res["fill_price"] or price

    def test_connection(self) -> Dict[str, Any]:
        resp = self._signed("GET", "/api/v3/account", {})
        if resp.status_code != 200:
            raise BrokerError(f"Binance Testnet rejected the keys: {self._error_text(resp)}")
        balances = [b for b in resp.json().get("balances", []) if float(b.get("free", 0)) > 0]
        return {"ok": True, "account": {"assets_with_balance": len(balances),
                                        "usdt": next((b["free"] for b in balances if b["asset"] == "USDT"), "0")}}
