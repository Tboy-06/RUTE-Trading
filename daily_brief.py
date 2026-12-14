"""
Daily Telegram brief (feature 3).

Once a day, at each user's chosen hour (Settings: brief_hour_utc, default 06:00 UTC =
07:00 in Lagos; -1 turns it off), RUTE sends a short summary to their Telegram chat:
paper account, open trades, the best proven setups right now, and today's
high-impact news. If the laptop was asleep at that hour, it sends when it wakes,
still once a day.
"""

import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

import notifier
import paper_engine
import rute_db

logger = logging.getLogger("daily_brief")
LOOP_SECONDS = 60
MAX_SETUPS = 5
MAX_NEWS = 6


def money(v: Optional[float]) -> str:
    if v is None:
        return "--"
    return f"{'-' if v < 0 else ''}${abs(float(v)):,.2f}"


GRADE_WORDS = {"best": "best pick", "riskier": "riskier option"}
INTERVAL_WORDS = {"15m": "15 min", "1h": "1 hour", "4h": "4 hour", "1d": "daily"}


def best_setups(scan: Dict[str, Any], n: int = MAX_SETUPS, blacklist: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """Proven setups with a positive average after costs: best picks first, then riskier ones, best score first."""
    from setup_grade import level_order
    blocked = {s.upper() for s in (blacklist or [])}
    good = [s for s in scan.get("top_setups") or []
            if s.get("edge") == "POSITIVE" and s.get("proven") and str(s.get("symbol", "")).upper() not in blocked
            and (s.get("grade") or {}).get("level") != "avoid"]
    good.sort(key=lambda s: (level_order((s.get("grade") or {}).get("level")), s.get("opportunity_score") or 0),
              reverse=True)
    return good[:n]


def setup_line(i: int, s: Dict[str, Any]) -> str:
    level = GRADE_WORDS.get((s.get("grade") or {}).get("level"))
    size = INTERVAL_WORDS.get(s.get("interval"))
    return (f"{i}. {s.get('action')} {s.get('symbol')}{f' ({size} candles)' if size else ''} - {s.get('strategy')}, "
            f"avg {float(s.get('avg_r') or 0):+.2f}R over {s.get('total_trades')} past trades"
            + (f", {level}" if level else ""))


def todays_news(events: Optional[List[Dict[str, Any]]], now: datetime) -> List[Dict[str, Any]]:
    out = []
    for e in events or []:
        when = datetime.fromtimestamp(e["ts"], timezone.utc)
        if e.get("impact") == "High" and when.date() == now.date() and e["ts"] >= now.timestamp() - 3600:
            out.append(e)
    return sorted(out, key=lambda e: e["ts"])[:MAX_NEWS]


def build_brief(user_id: int, scan: Dict[str, Any], account: Dict[str, Any],
                events: Optional[List[Dict[str, Any]]], now: Optional[datetime] = None) -> str:
    now = now or datetime.now(timezone.utc)
    settings = rute_db.get_settings(user_id)
    lines = [f"RUTE daily brief - {now.strftime('%a %d %b %Y')}", ""]
    lines.append(f"Paper account: {money(account.get('balance'))} (equity {money(account.get('equity'))})")
    lines.append(f"Today so far: {money(account.get('today_pnl'))}")
    if settings.get("kill_switch"):
        lines.append("Kill switch is ON: no new trades.")

    open_pos = account.get("open_positions") or []
    lines.append("")
    lines.append(f"Open trades: {len(open_pos)}")
    for p in open_pos[:5]:
        r = p.get("unrealized_r")
        lines.append(f"- {p['action']} {p['symbol']}" + (f" {float(r):+.2f}R" if r is not None else ""))

    lines.append("")
    top = best_setups(scan, blacklist=settings.get("blacklist"))
    if top:
        lines.append("Best proven setups now:")
        lines += [setup_line(i, s) for i, s in enumerate(top, 1)]
    else:
        lines.append("No proven setups with a positive edge right now.")

    news = todays_news(events, now)
    if news:
        lines.append("")
        lines.append("High-impact news today:")
        for e in news:
            lines.append(f"- {datetime.fromtimestamp(e['ts'], timezone.utc).strftime('%H:%M')} UTC {e['currency']} {e['title']}")

    lines.append("")
    lines.append("Practice money only. Not financial advice.")
    return "\n".join(lines)


def due(settings: Dict[str, Any], now_utc: datetime, last_sent_day: Optional[str]) -> bool:
    hour = int(settings.get("brief_hour_utc", 6))
    if hour < 0 or not str(settings.get("telegram_chat_id") or "").strip():
        return False
    return now_utc.hour >= hour and last_sent_day != now_utc.date().isoformat()


def _sent_key(user_id: int) -> str:
    return f"brief_sent:{user_id}"


def run_due(now: Optional[datetime] = None, sender: Optional[Callable[[str, str, str], None]] = None,
            price_fn=None) -> int:
    now = now or datetime.now(timezone.utc)
    import scanner
    with scanner._SCAN_LOCK:
        scan = dict(scanner._LATEST_SCAN)
    events = None
    sent = 0
    for u in rute_db.list_users():
        if not u["is_active"]:
            continue
        settings = rute_db.get_settings(u["id"])
        if not due(settings, now, rute_db.get_app_setting(_sent_key(u["id"]))):
            continue
        if events is None:
            try:
                import econ_calendar
                events = econ_calendar.get_events() or []
            except Exception:
                events = []
        try:
            text = build_brief(u["id"], scan, paper_engine.account_summary(u["id"], price_fn=price_fn), events, now)
        except Exception as e:
            logger.warning(f"brief for user {u['id']} failed: {e}")
            continue
        if notifier.notify_user(u["id"], text, sender):
            rute_db.set_app_setting(_sent_key(u["id"]), now.date().isoformat())
            sent += 1
    return sent


_started = False


def start() -> None:
    global _started
    if _started:
        return
    _started = True

    def loop():
        while True:
            try:
                run_due()
            except Exception as e:
                logger.warning(f"daily brief loop: {e}")
            time.sleep(LOOP_SECONDS)

    threading.Thread(target=loop, name="daily-brief", daemon=True).start()
