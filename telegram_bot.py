"""
Two-way Telegram commands (feature 3).

RUTE asks Telegram for new messages to the bot (free "long polling"; no public web
address needed). A chat only gets answers about the RUTE user whose Settings hold
that chat id. Any other chat is told only its own chat id, so a person can link it.

Commands: /help /status /positions /top /brief /pause /resume
Commands never open trades; /pause turns the kill switch on (and auto mode off).
"""

import logging
import threading
import time
from typing import Any, Callable, Dict, List, Optional

import requests

import paper_engine
import risk_controls
import rute_db
import secrets_store
from daily_brief import best_setups, build_brief, money, setup_line

logger = logging.getLogger("telegram_bot")

HELP = ("RUTE commands:\n"
        "/status - balance, today's result, switches\n"
        "/positions - open trades\n"
        "/top - best proven setups now\n"
        "/brief - the daily brief, now\n"
        "/pause - kill switch on (no new trades)\n"
        "/resume - kill switch off\n"
        "Practice money only.")


def user_for_chat(chat_id) -> Optional[Dict[str, Any]]:
    chat = str(chat_id).strip()
    for u in rute_db.list_users():
        if u["is_active"] and str(rute_db.get_settings(u["id"]).get("telegram_chat_id") or "").strip() == chat:
            return u
    return None


def _scan() -> Dict[str, Any]:
    import scanner
    with scanner._SCAN_LOCK:
        return dict(scanner._LATEST_SCAN)


def handle_command(text: str, chat_id, price_fn=None) -> Optional[str]:
    text = (text or "").strip()
    if not text.startswith("/"):
        return None
    cmd = text.split()[0].split("@")[0].lower()
    user = user_for_chat(chat_id)
    if not user:
        return (f"This chat is not linked to a RUTE account. Your chat id is {chat_id}. "
                "Put it in RUTE > Settings > Alerts > Telegram chat id, then send /help.")
    uid = user["id"]

    if cmd in ("/help", "/start"):
        return HELP
    if cmd == "/status":
        a = paper_engine.account_summary(uid, price_fn=price_fn)
        s = rute_db.get_settings(uid)
        return (f"RUTE status for {user['username']}\n"
                f"Balance {money(a['balance'])}, equity {money(a['equity'])}\n"
                f"Today {money(a['today_pnl'])}, open trades {len(a['open_positions'])}\n"
                f"Kill switch: {'ON' if s.get('kill_switch') else 'off'}; auto mode: {'on' if s.get('auto_mode') else 'off'}")
    if cmd == "/positions":
        a = paper_engine.account_summary(uid, price_fn=price_fn)
        if not a["open_positions"]:
            return "No open trades."
        rows = []
        for p in a["open_positions"][:15]:
            r = p.get("unrealized_r")
            rows.append(f"{p['action']} {p['symbol']} @ {p['entry_price']:g}, stop {p['sl']:g}, target {p['tp']:g}"
                        + (f", now {float(r):+.2f}R" if r is not None else ""))
        return "Open trades:\n" + "\n".join(rows)
    if cmd == "/top":
        top = best_setups(_scan(), blacklist=rute_db.get_settings(uid).get("blacklist"))
        if not top:
            return "No proven setups with a positive edge right now."
        return "Best proven setups now:\n" + "\n".join(setup_line(i, s) for i, s in enumerate(top, 1))
    if cmd == "/brief":
        try:
            import econ_calendar
            events = econ_calendar.get_events() or []
        except Exception:
            events = []
        return build_brief(uid, _scan(), paper_engine.account_summary(uid, price_fn=price_fn), events)
    if cmd == "/pause":
        risk_controls.kill_switch(uid, True)
        return "Trading paused: kill switch ON, auto mode off. Open trades stay open; close them in RUTE if you want."
    if cmd == "/resume":
        risk_controls.kill_switch(uid, False)
        return "Kill switch off. New trades allowed again. Auto mode stays off until you turn it on in RUTE."
    return "Unknown command. Send /help."


Fetch = Callable[[str, int], List[Dict[str, Any]]]
Send = Callable[[str, str, str], None]


def _fetch(token: str, offset: int) -> List[Dict[str, Any]]:
    r = requests.get(f"https://api.telegram.org/bot{token}/getUpdates",
                     params={"offset": offset, "timeout": 25, "allowed_updates": '["message"]'}, timeout=35)
    r.raise_for_status()
    return r.json().get("result", [])


def poll_once(token: str, offset: int, fetch: Optional[Fetch] = None, send: Optional[Send] = None) -> int:
    import notifier
    fetch = fetch or _fetch
    send = send or notifier.telegram_send
    for upd in fetch(token, offset):
        offset = max(offset, int(upd.get("update_id", 0)) + 1)
        msg = upd.get("message") or {}
        chat = (msg.get("chat") or {}).get("id")
        if chat is None or not isinstance(msg.get("text"), str):
            continue
        try:
            reply = handle_command(msg["text"], chat)
        except Exception as e:
            logger.warning(f"command failed: {e}")
            reply = "Sorry, that command failed. Try again in a minute."
        if reply:
            try:
                send(token, str(chat), reply)
            except Exception as e:
                logger.warning(f"reply not sent: {e}")
    return offset


_started = False


def loop_step(offset: int) -> int:
    """One round of the bot loop. Never raises: an error here used to end the bot for good."""
    try:
        token = secrets_store.load_app_secret("telegram_bot_token")
        if not token:
            time.sleep(30)
            return offset
        return poll_once(token, offset)
    except Exception as e:
        logger.info(f"telegram polling paused: {type(e).__name__}")
        time.sleep(15)
        return offset


def start() -> None:
    global _started
    if _started:
        return
    _started = True

    def loop():
        offset = 0
        while True:
            offset = loop_step(offset)

    threading.Thread(target=loop, name="telegram-bot", daemon=True).start()
