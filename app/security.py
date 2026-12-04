"""Sessiya, CSRF va rol tekshiruvlari."""
from __future__ import annotations

import secrets

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User


class LoginRequired(Exception):
    pass


def current_user_optional(request: Request, db: Session = Depends(get_db)) -> User | None:
    uid = request.session.get("uid")
    if not uid:
        return None
    user = db.get(User, uid)
    if not user or not user.is_active:
        request.session.clear()
        return None
    return user


def current_user(user: User | None = Depends(current_user_optional)) -> User:
    if not user:
        raise LoginRequired()
    return user


def require_roles(*roles: str):
    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Bu sahifaga kirish huquqingiz yo'q")
        return user

    return dep


def csrf_token(request: Request) -> str:
    tok = request.session.get("csrf")
    if not tok:
        tok = secrets.token_urlsafe(24)
        request.session["csrf"] = tok
    return tok


async def verify_csrf(request: Request) -> None:
    form = await request.form()
    sent = form.get("csrf") or request.headers.get("x-csrf-token")
    if not sent or not secrets.compare_digest(str(sent), request.session.get("csrf", "")):
        raise HTTPException(status_code=400, detail="Sahifa eskirgan, qaytadan urinib ko'ring (CSRF)")


def login_user(request: Request, user: User) -> None:
    nxt = request.session.get("next")
    request.session.clear()
    request.session["uid"] = user.id
    if nxt:
        request.session["next"] = nxt
    csrf_token(request)


def after_login(request: Request, user: User) -> str:
    """Kirishdan oldin ochilgan sahifa bo'lsa (masalan QR havola), o'sha yerga qaytaradi."""
    nxt = request.session.pop("next", None)
    return nxt if nxt and nxt.startswith("/") and not nxt.startswith("//") else home_for(user)


def home_for(user: User) -> str:
    return {"student": "/me", "teacher": "/teacher", "tutor": "/teacher", "dean": "/dean/panel", "admin": "/dean/panel"}.get(user.role, "/")
