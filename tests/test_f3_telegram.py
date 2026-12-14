"""Feature 3: daily Telegram brief and two-way Telegram commands (all offline)."""

import time
import uuid
from datetime import datetime, timezone

import paper_engine as pe
import rute_db
import secrets_store

NO_PRICE = lambda s: None  # noqa: E731


def linked_user():
    uid = rute_db.create_user("f3" + uuid.uuid4().hex[:8], None)
    pe.ensure_account(uid)
    chat = str(700000000 + int(uuid.uuid4().int % 99999999))
    rute_db.update_settings(uid, {"telegram_chat_id": chat})
    return uid, chat


SETUPS = [
    {"symbol": "EURUSD=X", "name": "EUR/USD", "action": "BUY", "strategy": "MACD", "edge": "POSITIVE",
     "avg_r": 0.12, "total_trades": 45, "opportunity_score": 11.0, "proven": True},
    {"symbol": "LOSER", "name": "Loser", "action": "SELL", "strategy": "Trend", "edge": "NEGATIVE",
     "avg_r": -0.2, "total_trades": 60, "opportunity_score": -20.0, "proven": True},
    {"symbol": "NEWBIE", "name": "Newbie", "action": "BUY", "strategy": "RSI", "edge": "UNPROVEN",
     "avg_r": 0.5, "total_trades": 5, "opportunity_score": None, "proven": False},
]


def test_default_brief_hour():
    assert rute_db.DEFAULT_SETTINGS["brief_hour_utc"] == 6


def test_brief_empty_account():
    import daily_brief
    uid, _ = linked_user()
    text = daily_brief.build_brief(uid, {"top_setups": []}, pe.account_summary(uid, with_prices=False), [])
    assert "$10,000.00" in text
    assert "No proven setups with a positive edge" in text
    assert "Practice money only" in text


def test_brief_lists_positive_setups_only():
    import daily_brief
    uid, _ = linked_user()
    text = daily_brief.build_brief(uid, {"top_setups": SETUPS}, pe.account_summary(uid, with_prices=False), [])
    assert "EURUSD=X" in text and "LOSER" not in text and "NEWBIE" not in text


def test_brief_shows_todays_big_news():
    import daily_brief
    uid, _ = linked_user()
    now = datetime(2026, 12, 14, 6, 0, tzinfo=timezone.utc)
    events = [
        {"currency": "USD", "title": "CPI m/m", "impact": "High", "ts": now.timestamp() + 7 * 3600},
        {"currency": "USD", "title": "Small thing", "impact": "Low", "ts": now.timestamp() + 3600},
        {"currency": "EUR", "title": "Tomorrow's talk", "impact": "High", "ts": now.timestamp() + 30 * 3600},
    ]
    text = daily_brief.build_brief(uid, {"top_setups": []}, pe.account_summary(uid, with_prices=False), events, now=now)
    assert "CPI m/m" in text and "13:00 UTC" in text
    assert "Small thing" not in text and "Tomorrow's talk" not in text


def test_due_rules():
    import daily_brief
    s = {"brief_hour_utc": 6, "telegram_chat_id": "123"}
    at = lambda h: datetime(2026, 12, 14, h, 5, tzinfo=timezone.utc)  # noqa: E731
    assert not daily_brief.due(s, at(5), None)
    assert daily_brief.due(s, at(6), None)
    assert daily_brief.due(s, at(9), "2026-12-13")               # catches up later the same day
    assert not daily_brief.due(s, at(9), "2026-12-14")           # once a day
    assert not daily_brief.due({**s, "brief_hour_utc": -1}, at(9), None)
    assert not daily_brief.due({**s, "telegram_chat_id": ""}, at(9), None)


def test_run_due_sends_once_a_day():
    import daily_brief
    uid, chat = linked_user()
    secrets_store.save_app_secret("telegram_bot_token", "123:test-token")
    sent = []
    sender = lambda token, c, text: sent.append((c, text))  # noqa: E731
    now = datetime.now(timezone.utc).replace(hour=23, minute=0)
    daily_brief.run_due(now=now, sender=sender)
    daily_brief.run_due(now=now, sender=sender)
    assert len([c for c, _ in sent if c == chat]) == 1


# ---------------- commands ----------------

def test_unknown_chat_gets_only_its_id():
    import telegram_bot
    reply = telegram_bot.handle_command("/status", 999999123)
    assert "999999123" in reply and "not linked" in reply
    assert "$" not in reply


def test_status_pause_resume():
    import telegram_bot
    uid, chat = linked_user()
    status = telegram_bot.handle_command("/status", chat, price_fn=NO_PRICE)
    assert "$10,000.00" in status and "Kill switch: off" in status
    assert "paused" in telegram_bot.handle_command("/pause", chat).lower()
    assert rute_db.get_settings(uid)["kill_switch"] is True
    telegram_bot.handle_command("/resume", chat)
    assert rute_db.get_settings(uid)["kill_switch"] is False


def test_command_with_bot_name_and_unknown_command():
    import telegram_bot
    _, chat = linked_user()
    assert "/status" in telegram_bot.handle_command("/help@RuteBot", chat)
    assert "Unknown command" in telegram_bot.handle_command("/dance", chat)
    assert telegram_bot.handle_command("hello there", chat) is None


def test_top_and_positions(monkeypatch):
    import scanner
    import telegram_bot
    _, chat = linked_user()
    monkeypatch.setitem(scanner._LATEST_SCAN, "top_setups", SETUPS)
    top = telegram_bot.handle_command("/top", chat)
    assert "EURUSD=X" in top and "LOSER" not in top
    assert "No open trades" in telegram_bot.handle_command("/positions", chat, price_fn=NO_PRICE)


def test_poll_once_replies_and_moves_offset():
    import telegram_bot
    _, chat = linked_user()
    updates = [{"update_id": 10, "message": {"chat": {"id": int(chat)}, "text": "/help"}},
               {"update_id": 11, "message": {"chat": {"id": int(chat)}, "photo": []}}]
    sent = []
    new_offset = telegram_bot.poll_once("tok", 0, fetch=lambda token, offset: updates,
                                        send=lambda token, c, text: sent.append((c, text)))
    assert new_offset == 12
    assert len(sent) == 1 and sent[0][0] == chat


def test_setup_lines_say_the_grade_and_candle_size():
    import daily_brief
    s = dict(SETUPS[0], interval="15m", grade={"level": "best", "why": [], "risks": []})
    line = daily_brief.setup_line(1, s)
    assert "best pick" in line and "15 min" in line


def test_best_picks_come_before_riskier_ones():
    import daily_brief
    risky = dict(SETUPS[0], symbol="RISKY", opportunity_score=50.0, grade={"level": "riskier"})
    best = dict(SETUPS[0], symbol="BEST", opportunity_score=5.0, grade={"level": "best"})
    top = daily_brief.best_setups({"top_setups": [risky, best]})
    assert [s["symbol"] for s in top] == ["BEST", "RISKY"]


def test_unlinked_chat_is_sent_to_settings():
    import telegram_bot
    msg = telegram_bot.handle_command("/help", "123456")
    assert "Settings" in msg and "Paper >" not in msg


def test_bot_loop_survives_a_failing_token_read(monkeypatch):
    import telegram_bot
    monkeypatch.setattr(telegram_bot.secrets_store, "load_app_secret",
                        lambda name: (_ for _ in ()).throw(RuntimeError("database is locked")))
    monkeypatch.setattr(telegram_bot.time, "sleep", lambda s: None)
    assert telegram_bot.loop_step(5) == 5
