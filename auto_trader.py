"""
Auto mode (Phase 5). OFF by default for every user.

When a user switches it on, each new scan's list is checked and a setup is taken
only if ALL of these hold:
  - the strategy is proven on that market (20+ past trades) with a positive
    average R after costs, and its score is at least the user's minimum;
  - the market type is allowed in the user's settings;
  - the trade checker returns PASS with no warnings at all;
  - the daily cap on auto trades is not reached and the kill switch is off;
  - if "require brain" is on, the brain advises TAKE.
Auto trades go to the same practice account as manual ones.
"""

import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

import paper_engine
import rute_db
import trade_checker
from broker_interface import BrokerError

logger = logging.getLogger("auto_trader")
LOOP_SECONDS = 60


def _today_start() -> int:
    n = datetime.now(timezone.utc)
    return int(datetime(n.year, n.month, n.day, tzinfo=timezone.utc).timestamp())


def auto_trades_today(user_id: int) -> int:
    conn = rute_db.connect()
    n = conn.execute("SELECT COUNT(*) FROM positions WHERE user_id = ? AND source = 'auto' AND opened_at >= ?",
                     (user_id, _today_start())).fetchone()[0]
    conn.close()
    return int(n)


def eligible(setup: Dict[str, Any], settings: Dict[str, Any]) -> Optional[str]:
    """None if the setup may be considered, otherwise the reason it is skipped."""
    if not setup.get("proven"):
        return "strategy not proven on this market"
    if setup.get("edge") != "POSITIVE" or float(setup.get("avg_r") or 0) <= 0:
        return "no positive edge after costs"
    score = setup.get("opportunity_score")
    if score is None or float(score) < float(settings.get("auto_min_score", 10)):
        return "score below your minimum"
    if (setup.get("type") or "").lower() not in (settings.get("allowed_markets") or []):
        return "market type turned off"
    if setup.get("symbol") in (settings.get("blacklist") or []):
        return "market hidden by you"
    return None


def run_for_user(user: Dict[str, Any], setups: List[Dict[str, Any]],
                 price_fn: Optional[Callable[[str], float]] = None,
                 check_kwargs: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    settings = rute_db.get_settings(user["id"])
    if not settings.get("auto_mode") or settings.get("kill_switch"):
        return []
    if price_fn is None:
        from market_data import get_live_price
        price_fn = get_live_price
    import brokers

    results = []
    cap = int(settings.get("auto_max_trades_per_day", 5))
    for setup in setups:
        if auto_trades_today(user["id"]) >= cap:
            results.append({"symbol": setup.get("symbol"), "taken": False, "reason": "daily auto-trade cap reached"})
            break
        reason = eligible(setup, settings)
        if reason:
            results.append({"symbol": setup.get("symbol"), "taken": False, "reason": reason})
            continue
        live = price_fn(setup["symbol"])
        check = trade_checker.check_trade(user["id"], setup, live, settings=settings, price_fn=price_fn,
                                          **(check_kwargs or {}))
        if check["verdict"] != trade_checker.PASS:
            first = next((c for c in check["checks"] if c["level"] != trade_checker.PASS), {})
            results.append({"symbol": setup["symbol"], "taken": False,
                            "reason": f"{check['verdict']}: {first.get('title', '')}"})
            continue
        if settings.get("auto_require_brain"):
            advice = None
            try:
                import brain
                advice = brain.advise(setup, {"rr_now": check.get("rr_now")})
            except Exception:
                advice = None
            if not advice or advice.get("verdict") != "TAKE":
                results.append({"symbol": setup["symbol"], "taken": False, "reason": "brain did not advise TAKE"})
                continue
        try:
            pos = brokers.place_trade(user, setup, live, check, source="auto")
            results.append({"symbol": setup["symbol"], "taken": True, "position_id": pos["id"]})
        except BrokerError as e:
            results.append({"symbol": setup["symbol"], "taken": False, "reason": str(e)})
    return results


def run_all(setups: List[Dict[str, Any]]) -> Dict[int, List[Dict[str, Any]]]:
    out = {}
    for u in rute_db.list_users():
        if not u["is_active"]:
            continue
        user = rute_db.get_user(u["id"])
        if rute_db.get_settings(user["id"]).get("auto_mode"):
            out[user["id"]] = run_for_user(user, setups)
    return out


_started = False


def start() -> None:
    global _started
    if _started:
        return
    _started = True

    def loop():
        import scanner
        last_ts = None
        while True:
            try:
                with scanner._SCAN_LOCK:
                    snap = dict(scanner._LATEST_SCAN)
                if snap.get("timestamp") and snap["timestamp"] != last_ts:
                    last_ts = snap["timestamp"]
                    results = run_all(list(snap.get("top_setups") or []))
                    taken = sum(1 for r in results.values() for x in r if x.get("taken"))
                    if taken:
                        logger.info(f"auto mode placed {taken} practice trade(s)")
            except Exception as e:
                logger.exception(f"auto mode error: {e}")
            time.sleep(LOOP_SECONDS)

    threading.Thread(target=loop, name="auto-trader", daemon=True).start()
