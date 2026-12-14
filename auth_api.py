"""Login, logout, first-run setup and user management routes."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

import auth
import paper_engine
import rute_db
from deps import admin_user, current_user

router = APIRouter(prefix="/api/auth", tags=["auth"])

LOOPBACK = {"127.0.0.1", "::1", "localhost"}


class Credentials(BaseModel):
    username: str
    password: str


class NewUser(BaseModel):
    username: str
    password: str
    is_admin: bool = False


class PasswordChange(BaseModel):
    current_password: str
    new_password: str


class ActiveChange(BaseModel):
    is_active: bool


class SignupToggle(BaseModel):
    allow_signup: bool


def client_ip(request: Request) -> str:
    """The visitor's address. The Cloudflare tunnel connects from this laptop (127.0.0.1) and passes
    the real visitor in CF-Connecting-IP; that header is trusted only on loopback connections, so
    nobody on the Wi-Fi can pretend to be the laptop."""
    host = request.client.host if request.client else "unknown"
    if host in LOOPBACK:
        forwarded = (request.headers.get("cf-connecting-ip") or "").strip()
        if forwarded:
            return forwarded[:64]
    return host


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(auth.SESSION_COOKIE, token, max_age=auth.SESSION_DAYS * 86400,
                        httponly=True, samesite="strict", secure=False, path="/")


def signup_allowed() -> bool:
    return rute_db.get_app_setting("allow_signup", "0") == "1"


@router.get("/status")
def status(request: Request):
    user = getattr(request.state, "user", None)
    return {
        "needs_setup": auth.needs_setup(),
        "setup_allowed_here": client_ip(request) in LOOPBACK,
        "logged_in": bool(user),
        "user": auth.public_user(user) if user else None,
        "allow_signup": signup_allowed(),
    }


@router.post("/setup")
def setup(body: Credentials, request: Request, response: Response):
    if not auth.needs_setup():
        raise HTTPException(409, "Setup is already done. Log in instead.")
    if client_ip(request) not in LOOPBACK:
        raise HTTPException(403, "The first admin account can only be created on the laptop running RUTE.")
    problem = auth.username_problem(body.username) or auth.password_problem(body.password, body.username)
    if problem:
        raise HTTPException(400, problem)
    uid = auth.create_first_admin(body.username, body.password)
    paper_engine.ensure_account(uid)
    _set_cookie(response, auth.create_session(uid))
    return {"ok": True, "user": auth.public_user(rute_db.get_user(uid))}


@router.post("/login")
def login(body: Credentials, request: Request, response: Response):
    result = auth.login(body.username, body.password, client_ip(request))
    if not result["ok"]:
        raise HTTPException(result["status"], result["error"])
    _set_cookie(response, result["token"])
    return {"ok": True, "user": auth.public_user(result["user"])}


@router.post("/signup")
def signup(body: Credentials, request: Request, response: Response):
    if not signup_allowed():
        raise HTTPException(403, "Sign-up is closed. Ask the admin for an account.")
    if auth.is_locked(body.username, client_ip(request)):
        raise HTTPException(429, "Too many attempts. Wait 15 minutes.")
    problem = auth.username_problem(body.username) or auth.password_problem(body.password, body.username)
    if problem:
        raise HTTPException(400, problem)
    if rute_db.get_user_by_name(body.username):
        auth.record_fail(body.username, client_ip(request))
        raise HTTPException(409, "That username is taken.")
    uid = rute_db.create_user(body.username, auth.hash_password(body.password))
    paper_engine.ensure_account(uid)
    _set_cookie(response, auth.create_session(uid))
    return {"ok": True, "user": auth.public_user(rute_db.get_user(uid))}


@router.post("/logout")
def logout(request: Request, response: Response):
    auth.delete_session(request.cookies.get(auth.SESSION_COOKIE))
    response.delete_cookie(auth.SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(user=Depends(current_user)):
    return auth.public_user(user)


@router.post("/password")
def change_password(body: PasswordChange, request: Request, response: Response, user=Depends(current_user)):
    if not auth.verify_password(body.current_password, user.get("pw_hash")):
        auth.record_fail(user["username"], client_ip(request))
        raise HTTPException(401, "Current password is wrong.")
    problem = auth.password_problem(body.new_password, user["username"])
    if problem:
        raise HTTPException(400, problem)
    rute_db.set_password_hash(user["id"], auth.hash_password(body.new_password))  # logs out everywhere
    _set_cookie(response, auth.create_session(user["id"]))
    return {"ok": True}


# ---------------- Admin ----------------

@router.get("/users")
def list_users(admin=Depends(admin_user)):
    return {"users": rute_db.list_users(), "allow_signup": signup_allowed()}


@router.post("/users")
def create_user(body: NewUser, admin=Depends(admin_user)):
    problem = auth.username_problem(body.username) or auth.password_problem(body.password, body.username)
    if problem:
        raise HTTPException(400, problem)
    if rute_db.get_user_by_name(body.username):
        raise HTTPException(409, "That username is taken.")
    uid = rute_db.create_user(body.username, auth.hash_password(body.password), is_admin=body.is_admin)
    paper_engine.ensure_account(uid)
    return auth.public_user(rute_db.get_user(uid))


@router.post("/users/{user_id}/active")
def set_active(user_id: int, body: ActiveChange, admin=Depends(admin_user)):
    if user_id == admin["id"] and not body.is_active:
        raise HTTPException(400, "You cannot switch off your own account.")
    if not rute_db.get_user(user_id):
        raise HTTPException(404, "No such user.")
    rute_db.set_user_active(user_id, body.is_active)
    return {"ok": True}


@router.post("/signup-setting")
def set_signup(body: SignupToggle, admin=Depends(admin_user)):
    rute_db.set_app_setting("allow_signup", "1" if body.allow_signup else "0")
    return {"allow_signup": body.allow_signup}
