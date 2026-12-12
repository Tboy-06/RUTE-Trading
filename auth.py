"""
RUTE logins (Phase 4). Standard library only.

- Passwords: hashlib.scrypt with a random salt per user (never stored in plain text).
- Sessions: a random token in an HttpOnly, SameSite=Strict cookie. Only a SHA-256
  of the token is stored, so a copied database cannot be used to log in.
- Login attempts are rate-limited per username and per IP address.
- State-changing requests must carry the X-RUTE header, which other websites
  cannot add (no CORS), so they cannot trick a logged-in browser into trading.
"""

import base64
import hashlib
import hmac
import secrets
import time
from typing import Any, Dict, Optional

import rute_db

SESSION_COOKIE = "rute_session"
SESSION_DAYS = 7
MAX_FAILS = 5
FAIL_WINDOW = 15 * 60
MIN_PASSWORD_LEN = 10
MAX_PASSWORD_LEN = 128   # hashing is slow on purpose; a huge "password" would tie the laptop up

_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 2 ** 14, 8, 1


# ---------------------------------------------------------------
# Passwords
# ---------------------------------------------------------------

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=32)
    return "scrypt${}${}${}${}${}".format(_SCRYPT_N, _SCRYPT_R, _SCRYPT_P,
                                          base64.b64encode(salt).decode(), base64.b64encode(dk).decode())


def verify_password(password: str, stored: Optional[str]) -> bool:
    if not stored or not stored.startswith("scrypt$"):
        return False
    try:
        _, n, r, p, salt_b64, dk_b64 = stored.split("$")
        salt, expected = base64.b64decode(salt_b64), base64.b64decode(dk_b64)
        dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=int(n), r=int(r), p=int(p), dklen=len(expected))
        return hmac.compare_digest(dk, expected)
    except Exception:
        return False


def password_problem(password: str, username: str = "") -> Optional[str]:
    if len(password) < MIN_PASSWORD_LEN:
        return f"Password must be at least {MIN_PASSWORD_LEN} characters."
    if len(password) > MAX_PASSWORD_LEN:
        return f"Password must be at most {MAX_PASSWORD_LEN} characters."
    if username and username.lower() in password.lower():
        return "Password must not contain the username."
    if password.lower() in ("password123", "1234567890", "qwertyuiop", "rutescanner"):
        return "That password is too common."
    return None


def username_problem(username: str) -> Optional[str]:
    u = username.strip()
    if not 3 <= len(u) <= 32:
        return "Username must be 3 to 32 characters."
    if not all(ch.isalnum() or ch in "._-" for ch in u):
        return "Username may only use letters, numbers, dot, dash and underscore."
    return None


# ---------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------

def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    conn = rute_db.connect()
    conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
    conn.execute("INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                 (_token_hash(token), user_id, now, now + SESSION_DAYS * 86400))
    conn.commit()
    conn.close()
    return token


def user_for_token(token: Optional[str]) -> Optional[Dict[str, Any]]:
    if not token:
        return None
    conn = rute_db.connect()
    row = conn.execute(
        "SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id "
        "WHERE s.token_hash = ? AND s.expires_at > ? AND u.is_active = 1",
        (_token_hash(token), int(time.time()))).fetchone()
    conn.close()
    return dict(row) if row else None


def delete_session(token: Optional[str]) -> None:
    if not token:
        return
    conn = rute_db.connect()
    conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))
    conn.commit()
    conn.close()


# ---------------------------------------------------------------
# Rate limiting
# ---------------------------------------------------------------

def _fail_count(key: str, now: float) -> int:
    conn = rute_db.connect()
    conn.execute("DELETE FROM login_attempts WHERE ts < ?", (int(now - FAIL_WINDOW),))
    conn.commit()
    n = conn.execute("SELECT COUNT(*) FROM login_attempts WHERE key = ?", (key,)).fetchone()[0]
    conn.close()
    return int(n)


def is_locked(username: str, ip: str, now: Optional[float] = None) -> bool:
    now = time.time() if now is None else now
    return (_fail_count(f"user:{username.lower()}", now) >= MAX_FAILS
            or _fail_count(f"ip:{ip}", now) >= MAX_FAILS * 4)


def record_fail(username: str, ip: str, now: Optional[float] = None) -> None:
    now = int(time.time() if now is None else now)
    conn = rute_db.connect()
    conn.executemany("INSERT INTO login_attempts (key, ts) VALUES (?, ?)",
                     [(f"user:{username.lower()}", now), (f"ip:{ip}", now)])
    conn.commit()
    conn.close()


def clear_fails(username: str) -> None:
    conn = rute_db.connect()
    conn.execute("DELETE FROM login_attempts WHERE key = ?", (f"user:{username.lower()}",))
    conn.commit()
    conn.close()


_DUMMY_HASH = None


def login(username: str, password: str, ip: str) -> Dict[str, Any]:
    """Returns {"ok": True, "token", "user"} or {"ok": False, "error", "status"}."""
    global _DUMMY_HASH
    if is_locked(username, ip):
        return {"ok": False, "status": 429, "error": "Too many failed attempts. Wait 15 minutes."}
    if len(password) > MAX_PASSWORD_LEN or len(username) > 64:
        record_fail(username[:64], ip)
        return {"ok": False, "status": 401, "error": "Wrong username or password."}
    user = rute_db.get_user_by_name(username.strip())
    if not user or not user.get("pw_hash") or not user.get("is_active"):
        # Spend the same time as a real check so usernames cannot be guessed by timing.
        _DUMMY_HASH = _DUMMY_HASH or hash_password("not-a-real-password")
        verify_password(password, _DUMMY_HASH)
        record_fail(username, ip)
        return {"ok": False, "status": 401, "error": "Wrong username or password."}
    if not verify_password(password, user["pw_hash"]):
        record_fail(username, ip)
        return {"ok": False, "status": 401, "error": "Wrong username or password."}
    clear_fails(username)
    return {"ok": True, "token": create_session(user["id"]), "user": user}


# ---------------------------------------------------------------
# First-run setup
# ---------------------------------------------------------------

def needs_setup() -> bool:
    """True until an admin with a password exists."""
    conn = rute_db.connect()
    n = conn.execute("SELECT COUNT(*) FROM users WHERE is_admin = 1 AND pw_hash IS NOT NULL").fetchone()[0]
    conn.close()
    return n == 0


def create_first_admin(username: str, password: str) -> int:
    """Creates the admin. If the pre-login 'local' user exists, it becomes the admin (keeps its paper trades)."""
    pw_hash = hash_password(password)
    local = rute_db.get_user_by_name("local")
    if local and not local.get("pw_hash"):
        conn = rute_db.connect()
        conn.execute("UPDATE users SET username = ?, pw_hash = ?, is_admin = 1, is_active = 1 WHERE id = ?",
                     (username.strip(), pw_hash, local["id"]))
        conn.commit()
        conn.close()
        return int(local["id"])
    return rute_db.create_user(username, pw_hash, is_admin=True)


def public_user(user: Dict[str, Any]) -> Dict[str, Any]:
    return {"id": user["id"], "username": user["username"], "is_admin": bool(user["is_admin"]),
            "is_active": bool(user.get("is_active", 1))}
