"""Broker keys, connection test, kill switch, Telegram alerts."""

from typing import Dict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

import brokers
import notifier
import risk_controls
import secrets_store
from broker_interface import BrokerError
from deps import admin_user, current_user

router = APIRouter(prefix="/api", tags=["brokers"])


class KeysBody(BaseModel):
    keys: Dict[str, str]


class KillBody(BaseModel):
    on: bool
    close_all: bool = False


class TokenBody(BaseModel):
    token: str


def _catalog_entry(name: str):
    entry = next((b for b in brokers.CATALOG if b["name"] == name and b["key_fields"]), None)
    if not entry:
        raise HTTPException(404, "Unknown broker.")
    return entry


@router.get("/brokers")
def list_brokers(user=Depends(current_user)):
    saved = {s["broker"]: s for s in secrets_store.list_saved(user["id"])}
    return {"brokers": [
        {**b, "has_keys": b["name"] in saved, "hint": saved.get(b["name"], {}).get("hint")}
        for b in brokers.CATALOG
    ]}


@router.post("/brokers/{name}/keys")
def save_keys(name: str, body: KeysBody, user=Depends(current_user)):
    entry = _catalog_entry(name)
    clean = {f: str(body.keys.get(f, "")).strip() for f in entry["key_fields"]}
    missing = [f for f, v in clean.items() if not v]
    if missing:
        raise HTTPException(400, f"Missing: {', '.join(missing)}")
    if any(len(v) > 300 for v in clean.values()):
        raise HTTPException(400, "A key is too long.")
    secrets_store.save_broker_keys(user["id"], name, clean)
    brokers.forget_adapter(user["id"], name)
    return {"ok": True}


@router.delete("/brokers/{name}/keys")
def delete_keys(name: str, user=Depends(current_user)):
    _catalog_entry(name)
    secrets_store.delete_broker_keys(user["id"], name)
    brokers.forget_adapter(user["id"], name)
    return {"ok": True}


@router.post("/brokers/{name}/test")
def test_broker(name: str, user=Depends(current_user)):
    _catalog_entry(name)
    try:
        return brokers.get_adapter(user["id"], name).test_connection()
    except BrokerError as e:
        raise HTTPException(502, str(e))


@router.post("/killswitch")
def kill(body: KillBody, user=Depends(current_user)):
    return risk_controls.kill_switch(user["id"], body.on, body.close_all)


@router.post("/notify/test")
def notify_test(user=Depends(current_user)):
    ok = notifier.notify_user(user["id"], "RUTE test alert: Telegram is connected.")
    if not ok:
        raise HTTPException(400, "Not sent. Check that the admin saved a bot token and your chat id is set.")
    return {"ok": True}


@router.get("/brain")
def brain_status(user=Depends(current_user)):
    import brain
    s = brain.status()
    return {k: v for k, v in s.items() if k != "folds"} | {"folds": s.get("folds", [])}


@router.post("/admin/brain/train")
def brain_train(admin=Depends(admin_user)):
    import brain
    return brain.train()


@router.get("/admin/telegram")
def telegram_status(admin=Depends(admin_user)):
    return {"configured": bool(secrets_store.load_app_secret("telegram_bot_token"))}


@router.post("/admin/telegram")
def set_telegram(body: TokenBody, admin=Depends(admin_user)):
    token = body.token.strip()
    if token and (":" not in token or len(token) > 100):
        raise HTTPException(400, "That does not look like a BotFather token (it has a colon in it).")
    if token:
        secrets_store.save_app_secret("telegram_bot_token", token)
    else:
        secrets_store.delete_app_secret("telegram_bot_token")
    return {"configured": bool(token)}
