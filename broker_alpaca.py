"""
Alpaca PAPER trading (free; sign up with an email, works from Nigeria).
US stocks and crypto. Only https://paper-api.alpaca.markets is ever used.

Stocks are sent as bracket orders (stop-loss and take-profit live at Alpaca, so
they work even when RUTE is closed); brackets need whole shares, so the size is
rounded down. Alpaca crypto cannot be shorted and has no brackets, so RUTE's own
monitor manages crypto stops.
"""

import time
from typing import Any, Dict, Optional, Tuple

from broker_interface import Broker, BrokerError, HTTPMixin

PAPER_URL = "https://paper-api.alpaca.markets"


class AlpacaPaper(HTTPMixin, Broker):
    name = "alpaca_paper"
    label = "Alpaca (paper)"
    markets = ("stock", "crypto")
    key_fields = ("key_id", "secret")

    def __init__(self, key_id: str, secret: str, http=None, base_url: str = PAPER_URL, sleep=time.sleep):
        if base_url.rstrip("/") != PAPER_URL:
            raise BrokerError("RUTE only connects to Alpaca's paper-trading address.")
        if not key_id or not secret:
            raise BrokerError("Alpaca needs both the API key ID and the secret key.")
        self.base = PAPER_URL
        self.http = http
        self.sleep = sleep
        self.headers = {"APCA-API-KEY-ID": key_id, "APCA-API-SECRET-KEY": secret}

    @staticmethod
    def supports(asset_type: str, action: str) -> Tuple[bool, str]:
        if asset_type == "stock":
            return True, ""
        if asset_type == "crypto":
            if action == "SELL":
                return False, "Alpaca crypto cannot be shorted (sold first). Only BUY setups work there."
            return True, ""
        return False, f"Alpaca does not offer {asset_type} trading. Use the built-in paper account."

    @staticmethod
    def broker_symbol(symbol: str, asset_type: str) -> str:
        if asset_type == "crypto":
            base = symbol.split("-")[0]
            return f"{base}/USD"
        return symbol.upper()

    def _call(self, method: str, path: str, **kw):
        resp = self._request(method, f"{self.base}{path}", headers=self.headers, **kw)
        return resp

    def place_market_order(self, symbol, asset_type, action, qty, sl, tp) -> Dict[str, Any]:
        ok, reason = self.supports(asset_type, action)
        if not ok:
            raise BrokerError(reason)
        side = "buy" if action == "BUY" else "sell"
        body: Dict[str, Any] = {"symbol": self.broker_symbol(symbol, asset_type), "side": side, "type": "market"}
        if asset_type == "stock":
            whole = int(qty)
            if whole < 1:
                raise BrokerError("Position is smaller than 1 share; Alpaca brackets need whole shares.")
            body.update(qty=str(whole), time_in_force="day", order_class="bracket",
                        take_profit={"limit_price": f"{tp:.2f}"}, stop_loss={"stop_price": f"{sl:.2f}"})
            sent_qty = float(whole)
        else:
            sent_qty = float(f"{qty:.6f}")
            body.update(qty=str(sent_qty), time_in_force="gtc")

        resp = self._call("POST", "/v2/orders", json=body)
        if resp.status_code not in (200, 201):
            raise BrokerError(f"Alpaca refused the order: {self._error_text(resp)}")
        order = resp.json()
        order_id = str(order.get("id"))
        fill_price, filled_qty = self._wait_fill(order_id)
        return {"order_id": order_id, "fill_price": fill_price, "qty": filled_qty or sent_qty}

    def _wait_fill(self, order_id: str, attempts: int = 6) -> Tuple[Optional[float], Optional[float]]:
        for i in range(attempts):
            resp = self._call("GET", f"/v2/orders/{order_id}")
            if resp.status_code == 200:
                o = resp.json()
                if o.get("filled_avg_price"):
                    return float(o["filled_avg_price"]), float(o.get("filled_qty") or 0) or None
                if o.get("status") in ("canceled", "rejected", "expired"):
                    raise BrokerError(f"Alpaca {o.get('status')} the order.")
            self.sleep(0.5 * (i + 1))
        return None, None  # accepted but not filled yet (e.g. market closed); RUTE uses the live price

    def close(self, position: Dict[str, Any], price: float) -> Optional[float]:
        asset_type = (position.get("asset_type") or "").lower()
        sym = self.broker_symbol(position["symbol"], asset_type)
        # Cancel the bracket's stop/target orders first, or Alpaca will not release the shares.
        resp = self._call("GET", "/v2/orders", params={"status": "open", "symbols": sym})
        if resp.status_code == 200:
            for o in resp.json() or []:
                self._call("DELETE", f"/v2/orders/{o.get('id')}")
        resp = self._call("DELETE", f"/v2/positions/{sym.replace('/', '')}")
        if resp.status_code == 404:
            return price  # already closed at Alpaca (its stop or target filled)
        if resp.status_code not in (200, 207):
            raise BrokerError(f"Alpaca could not close: {self._error_text(resp)}")
        order_id = str(resp.json().get("id", ""))
        fill, _ = self._wait_fill(order_id, attempts=4) if order_id else (None, None)
        return fill or price

    def test_connection(self) -> Dict[str, Any]:
        resp = self._call("GET", "/v2/account")
        if resp.status_code != 200:
            raise BrokerError(f"Alpaca rejected the keys: {self._error_text(resp)}")
        a = resp.json()
        return {"ok": True, "account": {"currency": a.get("currency"), "equity": a.get("equity"),
                                        "buying_power": a.get("buying_power"), "status": a.get("status")}}
