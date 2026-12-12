"""
RUTE application database (users, paper accounts, positions, settings, broker keys).
Separate from the trade journal so either can be reset on its own.
"""

import json
import os
import sqlite3
import threading
import time
from typing import Any, Dict, Optional

from rute_config import DATA_DIR

APP_DB_PATH = os.path.join(DATA_DIR, "rute_app.db")
_INIT_LOCK = threading.Lock()
_INITIALISED = False

DEFAULT_SETTINGS: Dict[str, Any] = {
    "risk_pct": 1.0,                 # % of balance risked per trade
    "daily_loss_limit_pct": 3.0,     # stop trading for the day after losing this % of the day's starting balance
    "max_open_positions": 8,
    "max_same_currency": 3,          # correlated exposure warning threshold
    "allowed_markets": ["crypto", "forex", "stock", "index", "commodity"],
    "breakeven_at_r": 1.0,           # move stop to entry once price is this many R in profit (0 = off)
    "trailing_enabled": False,
    "trailing_start_r": 1.5,
    "trailing_distance_r": 1.0,
    "max_entry_drift_r": 0.5,        # block if price already moved this many R from the setup entry
    "default_broker": "paper",       # paper | alpaca_paper | binance_testnet | mt5_demo
    "auto_mode": False,
    "auto_min_score": 10.0,          # minimum opportunity_score for auto trades
    "auto_max_trades_per_day": 5,
    "auto_require_brain": False,
    "telegram_chat_id": "",
    "kill_switch": False,
    # Protections (0 turns a rule off)
    "loss_streak_limit": 3,          # pause after this many losing trades in a row
    "loss_streak_pause_hours": 12.0,
    "symbol_cooldown_hours": 4.0,    # no new trade on a market for this long after losing on it
    "max_drawdown_pct": 15.0,        # stop when the paper account is this far below its best level
    "brief_hour_utc": 6,             # daily Telegram brief at this UTC hour (6 = 7am Lagos); -1 = off
    "watchlist": [],                 # starred markets, shown first
    "blacklist": [],                 # hidden markets: not shown, not traded
}


def connect() -> sqlite3.Connection:
    global _INITIALISED
    if _INITIALISED and not os.path.exists(APP_DB_PATH):
        _INITIALISED = False  # file was deleted while running: rebuild the tables
    init_db()
    conn = sqlite3.connect(APP_DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    global _INITIALISED
    if _INITIALISED:
        return
    with _INIT_LOCK:
        if _INITIALISED:
            return
        conn = sqlite3.connect(APP_DB_PATH, timeout=15)
        c = conn.cursor()
        c.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                pw_hash TEXT,
                is_admin INTEGER NOT NULL DEFAULT 0,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at INTEGER NOT NULL,
                settings_json TEXT NOT NULL DEFAULT '{}'
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at INTEGER NOT NULL,
                expires_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS login_attempts (
                key TEXT NOT NULL,
                ts INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS paper_accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
                currency TEXT NOT NULL DEFAULT 'USD',
                starting_balance REAL NOT NULL,
                cash_balance REAL NOT NULL,
                created_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS positions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                broker TEXT NOT NULL DEFAULT 'paper',
                broker_order_id TEXT,
                symbol TEXT NOT NULL,
                name TEXT,
                asset_type TEXT,
                action TEXT NOT NULL,
                qty REAL NOT NULL,
                entry_price REAL NOT NULL,
                initial_sl REAL NOT NULL,
                sl REAL NOT NULL,
                tp REAL NOT NULL,
                risk_amount REAL NOT NULL,
                cost_pct REAL NOT NULL DEFAULT 0,
                strategy TEXT,
                source TEXT NOT NULL DEFAULT 'manual',
                status TEXT NOT NULL DEFAULT 'OPEN',
                opened_at INTEGER NOT NULL,
                closed_at INTEGER,
                exit_price REAL,
                exit_reason TEXT,
                pnl REAL,
                r_result REAL,
                last_price REAL,
                max_favorable_r REAL DEFAULT 0,
                breakeven_done INTEGER NOT NULL DEFAULT 0,
                checks_json TEXT,
                setup_json TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_positions_user_status ON positions(user_id, status);
            CREATE TABLE IF NOT EXISTS broker_keys (
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                broker TEXT NOT NULL,
                encrypted TEXT NOT NULL,
                updated_at INTEGER NOT NULL,
                PRIMARY KEY (user_id, broker)
            );
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
        """)
        conn.commit()
        conn.close()
        _INITIALISED = True


# ---------------------------------------------------------------
# Users & settings
# ---------------------------------------------------------------

def get_user(user_id: int) -> Optional[Dict[str, Any]]:
    conn = connect()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_by_name(username: str) -> Optional[Dict[str, Any]]:
    conn = connect()
    row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    conn.close()
    return dict(row) if row else None


def count_users() -> int:
    conn = connect()
    n = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    conn.close()
    return int(n)


def create_user(username: str, pw_hash: Optional[str], is_admin: bool = False) -> int:
    conn = connect()
    try:
        cur = conn.execute(
            "INSERT INTO users (username, pw_hash, is_admin, created_at, settings_json) VALUES (?, ?, ?, ?, ?)",
            (username.strip(), pw_hash, 1 if is_admin else 0, int(time.time()), json.dumps({})),
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def list_users() -> list:
    conn = connect()
    rows = [dict(r) for r in conn.execute(
        "SELECT id, username, is_admin, is_active, created_at FROM users ORDER BY id").fetchall()]
    conn.close()
    return rows


def set_user_active(user_id: int, active: bool) -> None:
    conn = connect()
    conn.execute("UPDATE users SET is_active = ? WHERE id = ?", (1 if active else 0, user_id))
    if not active:
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()


def set_password_hash(user_id: int, pw_hash: str) -> None:
    conn = connect()
    conn.execute("UPDATE users SET pw_hash = ? WHERE id = ?", (pw_hash, user_id))
    conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()


def get_settings(user_id: int) -> Dict[str, Any]:
    user = get_user(user_id)
    stored = json.loads(user["settings_json"]) if user and user.get("settings_json") else {}
    merged = dict(DEFAULT_SETTINGS)
    merged.update({k: v for k, v in stored.items() if k in DEFAULT_SETTINGS})
    return merged


def update_settings(user_id: int, changes: Dict[str, Any]) -> Dict[str, Any]:
    current = get_settings(user_id)
    for k, v in changes.items():
        if k in DEFAULT_SETTINGS:
            current[k] = v
    conn = connect()
    conn.execute("UPDATE users SET settings_json = ? WHERE id = ?", (json.dumps(current), user_id))
    conn.commit()
    conn.close()
    return current


def get_app_setting(key: str, default: Optional[str] = None) -> Optional[str]:
    conn = connect()
    row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
    conn.close()
    return row[0] if row else default


def set_app_setting(key: str, value: str) -> None:
    conn = connect()
    conn.execute("INSERT INTO app_settings (key, value) VALUES (?, ?) "
                 "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))
    conn.commit()
    conn.close()


def ensure_local_user() -> int:
    """Before logins exist (or for tests): a single local admin user."""
    u = get_user_by_name("local")
    if u:
        return int(u["id"])
    return create_user("local", None, is_admin=True)
