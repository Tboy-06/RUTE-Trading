"""
Telegram alerts (free). The admin creates a bot with @BotFather and saves its token
in RUTE (stored encrypted); each user adds their own chat id in settings.
Sending happens on a background thread and never breaks trading.
"""

import logging
import queue
import threading
from typing import Any, Callable, Dict, Optional

import requests

import paper_engine
import rute_db
import secrets_store

logger = logging.getLogger("notifier")
Sender = Callable[[str, str, str], None]


def telegram_send(token: str, chat_id: str, text: str) -> None:
    r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True}, timeout=8)
    if r.status_code != 200:
        raise RuntimeError(f"Telegram replied {r.status_code}")


def notify_user(user_id: int, text: str, sender: Optional[Sender] = None) -> bool:
    try:
        chat = str(rute_db.get_settings(user_id).get("telegram_chat_id") or "").strip()
        token = secrets_store.load_app_secret("telegram_bot_token")
        if not chat or not token:
            return False
        (sender or telegram_send)(token, chat, text)
        return True
    except Exception as e:
        logger.warning(f"alert not sent: {e}")
        return False


def _fmt_r(r) -> str:
    return "--" if r is None else f"{float(r):+.2f}R"


def format_event(event: str, p: Dict[str, Any]) -> str:
    where = "paper" if p.get("broker") == "paper" else str(p.get("broker", "")).replace("_", " ")
    if event == "position_opened":
        return (f"RUTE: opened {p.get('action')} {p.get('symbol')} ({where}, {p.get('source', 'manual')})\n"
                f"Entry {p.get('entry_price'):g}  Stop {p.get('sl'):g}  Target {p.get('tp'):g}")
    if event == "position_closed":
        pnl = p.get("pnl")
        pnl_txt = "--" if pnl is None else f"{'-' if pnl < 0 else ''}${abs(pnl):,.2f}"
        return (f"RUTE: closed {p.get('action')} {p.get('symbol')} ({where}) - {p.get('exit_reason')}\n"
                f"Result {pnl_txt} ({_fmt_r(p.get('r_result'))})")
    if event == "stop_moved":
        return f"RUTE: stop moved on {p.get('symbol')} to {p.get('sl'):g}"
    return f"RUTE: {event}"


_q: "queue.Queue" = queue.Queue(maxsize=500)
_started = False


def _listener(event: str, payload: Dict[str, Any]) -> None:
    if event not in ("position_opened", "position_closed"):
        return
    try:
        _q.put_nowait((payload.get("user_id"), format_event(event, payload)))
    except queue.Full:
        pass


def start() -> None:
    global _started
    if _started:
        return
    _started = True
    paper_engine.LISTENERS.append(_listener)

    def worker():
        while True:
            uid, text = _q.get()
            if uid is not None:
                notify_user(uid, text)

    threading.Thread(target=worker, name="notifier", daemon=True).start()
