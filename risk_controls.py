"""Kill switch: stop all new trades for a user and, optionally, close everything they have open."""

from typing import Any, Callable, Dict, Optional

import paper_engine
import rute_db


def kill_switch(user_id: int, on: bool, close_all: bool = False,
                price_fn: Optional[Callable[[str], float]] = None) -> Dict[str, Any]:
    rute_db.update_settings(user_id, {"kill_switch": bool(on), **({"auto_mode": False} if on else {})})
    closed, failed = 0, []
    if on and close_all:
        if price_fn is None:
            from market_data import get_live_price
            price_fn = get_live_price
        for pos in paper_engine.open_positions(user_id):
            price = price_fn(pos["symbol"]) or pos.get("last_price") or pos["entry_price"]
            if paper_engine.close_position(pos["id"], price, "KILL_SWITCH", price_fn):
                closed += 1
            else:
                failed.append(pos["symbol"])
    return {"kill_switch": bool(on), "closed": closed, "failed": failed}
