"""
Common shape for broker adapters. Every adapter in RUTE talks ONLY to a
practice (paper / testnet / demo) account; each one refuses real-money endpoints.
"""

from typing import Any, Dict, Optional, Tuple

import requests

# Real money stays off. Changing this flag alone does nothing: every adapter also
# hard-codes its practice endpoint and refuses any other.
ALLOW_REAL_MONEY = False


class BrokerError(Exception):
    """A broker refused or failed an action; the message is shown to the user."""


class Broker:
    name = "base"
    label = "Base"
    markets: Tuple[str, ...] = ()
    key_fields: Tuple[str, ...] = ()

    @staticmethod
    def supports(asset_type: str, action: str) -> Tuple[bool, str]:
        return False, "Not supported"

    def place_market_order(self, symbol: str, asset_type: str, action: str, qty: float,
                           sl: float, tp: float) -> Dict[str, Any]:
        """Returns {"order_id": str, "fill_price": float or None, "qty": float actually ordered}."""
        raise NotImplementedError

    def close(self, position: Dict[str, Any], price: float) -> Optional[float]:
        """Closes the position at market; returns the fill price."""
        raise NotImplementedError

    def test_connection(self) -> Dict[str, Any]:
        raise NotImplementedError


class HTTPMixin:
    """Small helper so tests can pass a fake HTTP object with .request()."""

    http: Any = None

    def _request(self, method: str, url: str, **kw):
        kw.setdefault("timeout", 10)
        client = self.http or requests
        try:
            return client.request(method, url, **kw)
        except requests.RequestException as e:
            raise BrokerError(f"Could not reach {self.label}: {type(e).__name__}")

    @staticmethod
    def _error_text(resp) -> str:
        try:
            data = resp.json()
            return str(data.get("message") or data.get("msg") or data)[:200]
        except Exception:
            return str(getattr(resp, "text", ""))[:200]
