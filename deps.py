"""
Request dependencies shared by the API routers.
The login middleware in server.py puts the logged-in user on request.state.user.
"""

from typing import Any, Dict

from fastapi import HTTPException, Request


def current_user(request: Request) -> Dict[str, Any]:
    user = getattr(request.state, "user", None)
    if not user:
        raise HTTPException(401, "Please log in.")
    return user


def admin_user(request: Request) -> Dict[str, Any]:
    user = current_user(request)
    if not user.get("is_admin"):
        raise HTTPException(403, "Admins only.")
    return user
