"""Phase 5 API: broker keys never leave the server, kill switch, Telegram token admin-only."""

import uuid

import pytest
from fastapi.testclient import TestClient

import auth
import paper_engine as pe
import rute_db

H = {"X-RUTE": "1"}
PW = "correct-horse-battery"


@pytest.fixture()
def client():
    import server
    c = TestClient(server.app)
    name = "p5" + uuid.uuid4().hex[:8]
    uid = rute_db.create_user(name, auth.hash_password(PW))
    pe.ensure_account(uid)
    assert c.post("/api/auth/login", json={"username": name, "password": PW}, headers=H).status_code == 200
    c.uid = uid
    return c


def test_broker_list_and_keys_never_returned(client):
    r = client.post("/api/brokers/alpaca_paper/keys", json={"keys": {"key_id": "PKABCDEF1234", "secret": "topsecret99"}},
                    headers=H)
    assert r.status_code == 200, r.text
    listing = client.get("/api/brokers").text
    assert "topsecret99" not in listing and "PKABCDEF1234" not in listing and "1234" in listing
    assert client.delete("/api/brokers/alpaca_paper/keys", headers=H).status_code == 200
    assert '"has_keys":true' not in client.get("/api/brokers").text.replace(" ", "")


def test_missing_key_field_rejected(client):
    r = client.post("/api/brokers/alpaca_paper/keys", json={"keys": {"key_id": "x"}}, headers=H)
    assert r.status_code == 400


def test_unknown_broker_rejected(client):
    r = client.post("/api/brokers/real_money_bank/keys", json={"keys": {"a": "b"}}, headers=H)
    assert r.status_code == 404


def test_kill_switch_endpoint(client):
    r = client.post("/api/killswitch", json={"on": True, "close_all": False}, headers=H)
    assert r.status_code == 200 and r.json()["kill_switch"] is True
    assert rute_db.get_settings(client.uid)["kill_switch"] is True


def test_telegram_token_admin_only(client):
    assert client.post("/api/admin/telegram", json={"token": "1:x"}, headers=H).status_code == 403
