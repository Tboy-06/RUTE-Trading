"""
Encrypted storage for broker API keys and app secrets (Telegram bot token).

- Values are encrypted with Fernet (AES + HMAC) from the `cryptography` package.
- The master key lives in Windows Credential Manager (via `keyring`), not next to
  the database, so a copied database file is useless on its own.
- If keyring is unavailable, or RUTE_SECRET_KEY_FILE is set (tests), the key is
  kept in a file instead.
- Keys are never sent back to the browser: list_saved() returns only a hint
  (last 4 characters of the key id).
"""

import json
import os
import threading
import time
from typing import Any, Dict, List, Optional

from cryptography.fernet import Fernet, InvalidToken
import logging

logger = logging.getLogger("secrets_store")

import rute_db
from rute_config import DATA_DIR

KEYRING_SERVICE = "RUTE-Scanner"
KEYRING_NAME = "master-key"
_lock = threading.Lock()
_fernet: Optional[Fernet] = None


def _key_file() -> str:
    return os.environ.get("RUTE_SECRET_KEY_FILE") or os.path.join(DATA_DIR, ".rute_secret.key")


def _load_or_create_key() -> bytes:
    use_file = bool(os.environ.get("RUTE_SECRET_KEY_FILE"))
    if not use_file:
        try:
            import keyring
            existing = keyring.get_password(KEYRING_SERVICE, KEYRING_NAME)
            if existing:
                return existing.encode()
            if not os.path.exists(_key_file()):
                key = Fernet.generate_key()
                keyring.set_password(KEYRING_SERVICE, KEYRING_NAME, key.decode())
                return key
        except Exception:
            pass  # fall back to the file
    path = _key_file()
    if os.path.exists(path):
        with open(path, "rb") as fh:
            return fh.read().strip()
    key = Fernet.generate_key()
    with open(path, "wb") as fh:
        fh.write(key)
    return key


def _f() -> Fernet:
    global _fernet
    with _lock:
        if _fernet is None:
            _fernet = Fernet(_load_or_create_key())
        return _fernet


def encrypt(text: str) -> str:
    return _f().encrypt(text.encode("utf-8")).decode("ascii")


def decrypt(token: str) -> str:
    return _f().decrypt(token.encode("ascii")).decode("utf-8")


def _try_decrypt(token: str, what: str) -> Optional[str]:
    """None when the value was locked with another master key (a data folder copied from another
    laptop, or a reset Windows credential store). The value has to be saved again."""
    try:
        return decrypt(token)
    except (InvalidToken, ValueError, UnicodeError):
        logger.warning(f"{what} cannot be read with this laptop's master key; save it again")
        return None


# ---------------------------------------------------------------
# Broker keys (per user)
# ---------------------------------------------------------------

def save_broker_keys(user_id: int, broker: str, data: Dict[str, str]) -> None:
    conn = rute_db.connect()
    conn.execute(
        "INSERT INTO broker_keys (user_id, broker, encrypted, updated_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(user_id, broker) DO UPDATE SET encrypted = excluded.encrypted, updated_at = excluded.updated_at",
        (user_id, broker, encrypt(json.dumps(data)), int(time.time())))
    conn.commit()
    conn.close()


def load_broker_keys(user_id: int, broker: str) -> Optional[Dict[str, str]]:
    conn = rute_db.connect()
    row = conn.execute("SELECT encrypted FROM broker_keys WHERE user_id = ? AND broker = ?",
                       (user_id, broker)).fetchone()
    conn.close()
    if not row:
        return None
    text = _try_decrypt(row[0], f"{broker} keys")
    return json.loads(text) if text is not None else None


def delete_broker_keys(user_id: int, broker: str) -> None:
    conn = rute_db.connect()
    conn.execute("DELETE FROM broker_keys WHERE user_id = ? AND broker = ?", (user_id, broker))
    conn.commit()
    conn.close()


def list_saved(user_id: int) -> List[Dict[str, Any]]:
    conn = rute_db.connect()
    rows = conn.execute("SELECT broker, updated_at FROM broker_keys WHERE user_id = ?", (user_id,)).fetchall()
    conn.close()
    out = []
    for broker, updated in rows:
        data = load_broker_keys(user_id, broker)
        if data is None:
            out.append({"broker": broker, "hint": "cannot be read here: save them again", "unreadable": True,
                        "updated_at": updated})
            continue
        ident = str(data.get("key_id") or data.get("api_key") or data.get("login") or "")
        out.append({"broker": broker, "hint": f"...{ident[-4:]}" if ident else "saved", "updated_at": updated})
    return out


# ---------------------------------------------------------------
# App-wide secrets (admin)
# ---------------------------------------------------------------

def save_app_secret(name: str, value: str) -> None:
    rute_db.set_app_setting(f"secret:{name}", encrypt(value))


def load_app_secret(name: str) -> Optional[str]:
    token = rute_db.get_app_setting(f"secret:{name}")
    return _try_decrypt(token, name) if token else None


def delete_app_secret(name: str) -> None:
    conn = rute_db.connect()
    conn.execute("DELETE FROM app_settings WHERE key = ?", (f"secret:{name}",))
    conn.commit()
    conn.close()
