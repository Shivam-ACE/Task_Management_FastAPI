from hashlib import sha256
from secrets import token_urlsafe
from time import time

import jwt
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import delete
from sqlalchemy.orm import Session

from src.user.models import UserModel, UserSession
from src.utils.db import get_db
from src.utils.settings import settings


SESSION_COOKIE = "task_session"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def require_browser_request(request: Request) -> None:
    # A cross-origin page cannot send this header without an allowed CORS preflight.
    if request.headers.get("X-Task-CSRF") != "1":
        raise HTTPException(403, detail="Missing browser request header.")


def _hash_token(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def _session_cookie(request: Request) -> str | None:
    token = request.cookies.get(SESSION_COOKIE)
    return _hash_token(token) if token else None


def set_browser_session(request: Request, response: Response, user: UserModel, db: Session) -> None:
    token = token_urlsafe(32)
    now = int(time())
    lifetime = settings.EXP_TIME * 60
    previous = _session_cookie(request)
    if previous:
        db.execute(delete(UserSession).where(UserSession.token_hash == previous))
    db.execute(delete(UserSession).where(UserSession.user_id == user.id, UserSession.expires_at <= now))
    db.add(UserSession(
        token_hash=_hash_token(token), user_id=user.id,
        expires_at=now + lifetime, auth_version=user.auth_version,
    ))
    db.commit()
    response.set_cookie(
        SESSION_COOKIE, token, max_age=lifetime, httponly=True,
        secure=settings.SESSION_COOKIE_SECURE, samesite="lax",
    )
    response.headers["Cache-Control"] = "no-store"


def clear_browser_session(request: Request, response: Response, db: Session) -> None:
    token_hash = _session_cookie(request)
    if token_hash:
        db.execute(delete(UserSession).where(UserSession.token_hash == token_hash))
        db.commit()
    response.delete_cookie(SESSION_COOKIE, secure=settings.SESSION_COOKIE_SECURE, httponly=True)
    response.headers["Cache-Control"] = "no-store"


def is_authenticated(request: Request, db: Session = Depends(get_db)) -> UserModel:
    authorization = request.headers.get("Authorization")
    if authorization is not None:
        parts = authorization.split()
        if len(parts) == 1:
            token = parts[0]  # Preserve clients that send the token without the Bearer scheme.
        elif len(parts) == 2 and parts[0].lower() == "bearer":
            token = parts[1]
        else:
            raise HTTPException(401, detail="Invalid authorization header.")
        try:
            claims = jwt.decode(token, settings.SECRET_KEY, [settings.ALGORITHM], options={"require": ["exp", "_id"]})
        except jwt.ExpiredSignatureError:
            raise HTTPException(401, detail="Token expired.") from None
        except jwt.InvalidTokenError:
            raise HTTPException(401, detail="Invalid token.") from None
        user_id = claims["_id"]
        auth_version = claims.get("ver", 0)
        user = db.get(UserModel, user_id) if type(user_id) is int else None
    else:
        token_hash = _session_cookie(request)
        session = db.get(UserSession, token_hash) if token_hash else None
        user = db.get(UserModel, session.user_id) if session and session.expires_at > time() else None
        auth_version = session.auth_version if session else None

    if not user or user.auth_version != auth_version:
        raise HTTPException(401, detail="Please log in.")
    if authorization is None and request.method not in SAFE_METHODS:
        require_browser_request(request)
    return user
