"""Phase 4: logins, sessions, rate limiting, protected API."""

import uuid

import pytest
from fastapi.testclient import TestClient

import auth
import auth_api
import rute_db

H = {"X-RUTE": "1"}
PW = "correct-horse-battery"


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    import server
    import rute_db
    # A fresh, empty app database for this file, so first-run setup is really tested
    # no matter which other test files created users before.
    mp = pytest.MonkeyPatch()
    mp.setattr(rute_db, "APP_DB_PATH", str(tmp_path_factory.mktemp("p4") / "rute_app.db"))
    mp.setattr(rute_db, "_INITIALISED", False)
    auth_api.LOOPBACK.add("testclient")   # TestClient's address counts as "on the laptop"
    c = TestClient(server.app)            # no "with": the startup scan does not run
    yield c
    mp.undo()
    rute_db._INITIALISED = False


def fresh_name():
    return "t" + uuid.uuid4().hex[:10]


def test_hash_and_verify():
    h = auth.hash_password(PW)
    assert h.startswith("scrypt$") and PW not in h
    assert auth.verify_password(PW, h)
    assert not auth.verify_password("wrong-password", h)
    assert auth.hash_password(PW) != h          # random salt


def test_password_rules():
    assert auth.password_problem("short")
    assert auth.password_problem("alice-is-great-1", "alice")
    assert auth.password_problem(PW) is None
    assert auth.username_problem("a b")
    assert auth.username_problem("ok_name") is None


def test_session_token_is_hashed():
    uid = rute_db.create_user(fresh_name(), auth.hash_password(PW))
    token = auth.create_session(uid)
    assert auth.user_for_token(token)["id"] == uid
    conn = rute_db.connect()
    stored = [r[0] for r in conn.execute("SELECT token_hash FROM sessions").fetchall()]
    conn.close()
    assert token not in stored
    auth.delete_session(token)
    assert auth.user_for_token(token) is None


def test_lockout_after_failed_logins():
    name = fresh_name()
    rute_db.create_user(name, auth.hash_password(PW))
    for _ in range(auth.MAX_FAILS):
        assert not auth.login(name, "wrong-password", "10.0.0.9")["ok"]
    r = auth.login(name, PW, "10.0.0.9")          # right password, but locked
    assert r["status"] == 429


def test_api_needs_login(client):
    client.cookies.clear()
    assert client.get("/api/scan").status_code == 401
    assert client.get("/api/paper/account").status_code == 401
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login.html"
    assert client.get("/login.html").status_code == 200


def test_login_page_assets_load_without_login(client):
    # The login page's script and styles are built into /assets/; they hold no data, so they load before login.
    import re
    client.cookies.clear()
    assert client.get("/assets/not-there.js").status_code == 404      # public path: missing, not "log in"
    page = client.get("/login.html")
    assert page.status_code == 200
    for src in re.findall(r'(?:src|href)="(/assets/[^"]+)"', page.text):
        assert client.get(src).status_code == 200, src
    # The app page and its data still need a login.
    assert client.get("/index.html", follow_redirects=False).status_code in (303, 401)
    assert client.get("/api/scan").status_code == 401


def test_pages_are_revalidated_not_cached(client):
    # After an update the browser must not keep running old scripts next to new pages.
    client.cookies.clear()
    assert "no-cache" in client.get("/login.html").headers.get("cache-control", "")


def test_post_needs_header(client):
    r = client.post("/api/auth/login", json={"username": "x", "password": "y"})
    assert r.status_code == 403


def test_setup_login_flow(client):
    client.cookies.clear()
    st = client.get("/api/auth/status").json()
    if st["needs_setup"]:
        r = client.post("/api/auth/setup", json={"username": "admin1", "password": PW}, headers=H)
        assert r.status_code == 200, r.text
        assert r.json()["user"]["is_admin"]
    # A second setup is refused
    assert client.post("/api/auth/setup", json={"username": "admin2", "password": PW}, headers=H).status_code == 409

    client.cookies.clear()
    bad = client.post("/api/auth/login", json={"username": "admin1", "password": "nope-nope-nope"}, headers=H)
    assert bad.status_code == 401
    ok = client.post("/api/auth/login", json={"username": "admin1", "password": PW}, headers=H)
    assert ok.status_code == 200
    assert auth.SESSION_COOKIE in ok.headers.get("set-cookie", "")
    assert "httponly" in ok.headers["set-cookie"].lower()
    assert client.get("/api/paper/account").status_code == 200
    assert client.get("/api/auth/users").status_code == 200


def test_users_are_separate_and_not_admin(client):
    client.cookies.clear()
    client.post("/api/auth/login", json={"username": "admin1", "password": PW}, headers=H)
    name = fresh_name()
    r = client.post("/api/auth/users", json={"username": name, "password": PW}, headers=H)
    assert r.status_code == 200, r.text

    client.cookies.clear()
    client.post("/api/auth/login", json={"username": name, "password": PW}, headers=H)
    assert client.get("/api/paper/account").json()["balance"] == 10_000
    assert client.get("/api/auth/users").status_code == 403         # not admin
    assert client.post("/api/tunnel/start", headers=H).status_code == 403
    assert client.post("/api/journal/log", json={}, headers=H).status_code == 403

    # Closing someone else's position is refused
    import paper_engine as pe
    admin = rute_db.get_user_by_name("admin1")
    pos = pe.open_position(admin["id"], {"symbol": "BTC-USD", "type": "crypto", "action": "BUY", "entry": 100,
                                         "sl": 95, "tp1": 110, "cost_pct": 0}, 100.0, 1.0, price_fn=lambda s: 0.0)
    assert client.post(f"/api/paper/positions/{pos['id']}/close", headers=H).status_code == 404


def test_signup_closed_by_default(client):
    client.cookies.clear()
    r = client.post("/api/auth/signup", json={"username": fresh_name(), "password": PW}, headers=H)
    assert r.status_code == 403


def test_logout(client):
    client.cookies.clear()
    client.post("/api/auth/login", json={"username": "admin1", "password": PW}, headers=H)
    assert client.get("/api/auth/me").status_code == 200
    client.post("/api/auth/logout", headers=H)
    assert client.get("/api/auth/me").status_code == 401


def test_huge_passwords_are_refused_without_hashing(monkeypatch):
    assert auth.password_problem("x" * 129, "someone")
    called = []
    monkeypatch.setattr(auth, "verify_password", lambda *a: called.append(1) or False)
    out = auth.login("nobody-" + uuid.uuid4().hex[:6], "x" * 100_000, "10.9.9.9")
    assert out["ok"] is False and out["status"] == 401
    assert called == []


def test_tunnel_visitors_are_not_treated_as_the_laptop():
    """cloudflared connects from 127.0.0.1 and passes the visitor's address in CF-Connecting-IP."""
    from types import SimpleNamespace as NS
    via_tunnel = NS(client=NS(host="127.0.0.1"), headers={"cf-connecting-ip": "203.0.113.5"})
    on_laptop = NS(client=NS(host="127.0.0.1"), headers={})
    on_wifi_faking_it = NS(client=NS(host="192.168.1.20"), headers={"cf-connecting-ip": "127.0.0.1"})
    assert auth_api.client_ip(via_tunnel) == "203.0.113.5"
    assert auth_api.client_ip(on_laptop) == "127.0.0.1"
    assert auth_api.client_ip(on_wifi_faking_it) == "192.168.1.20"
