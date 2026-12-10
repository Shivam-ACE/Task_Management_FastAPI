from functools import partial
from hmac import compare_digest
from secrets import token_urlsafe

from fastapi import HTTPException, Request, Response
from google.auth.exceptions import GoogleAuthError, TransportError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.user.controller import password_hash, user_for_email
from src.user.models import UserModel
from src.utils.settings import settings


NONCE_COOKIE = "task_google_nonce"
NONCE_PATH = "/users/google"
EMAIL_CONFLICT = "An account already uses this email. Log in with your password and link Google in your account settings."


def config(response: Response) -> dict[str, str]:
    response.headers["Cache-Control"] = "no-store"
    if not settings.GOOGLE_CLIENT_ID:
        return {"client_id": "", "nonce": ""}

    nonce = token_urlsafe(32)
    response.set_cookie(
        NONCE_COOKIE, nonce, max_age=600, path=NONCE_PATH, httponly=True,
        secure=settings.SESSION_COOKIE_SECURE, samesite="lax",
    )
    return {"client_id": settings.GOOGLE_CLIENT_ID, "nonce": nonce}


def clear_nonce(response: Response) -> None:
    response.delete_cookie(NONCE_COOKIE, path=NONCE_PATH, secure=settings.SESSION_COOKIE_SECURE, httponly=True)


def verify_credential(credential: str, request: Request) -> dict:
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(503, detail="Google sign-in is not configured.")
    nonce = request.cookies.get(NONCE_COOKIE)
    if not nonce:
        raise HTTPException(401, detail="Google sign-in expired. Close and reopen the prompt, or reload the page.")

    try:
        claims = id_token.verify_oauth2_token(
            credential, partial(GoogleRequest(), timeout=5), settings.GOOGLE_CLIENT_ID,
        )
    except TransportError:
        raise HTTPException(503, detail="Google sign-in is temporarily unavailable.") from None
    except (ValueError, GoogleAuthError):
        raise HTTPException(401, detail="Google couldn't verify that sign-in. Please try again.") from None

    credential_nonce = claims.get("nonce")
    if not isinstance(credential_nonce, str) or not compare_digest(credential_nonce.encode(), nonce.encode()):
        raise HTTPException(401, detail="Google sign-in expired. Close and reopen the prompt, or reload the page.")
    if not isinstance(claims.get("sub"), str) or not claims["sub"]:
        raise HTTPException(401, detail="Google didn't return an account identifier.")
    return claims


def sign_in(claims: dict, username: str | None, db: Session) -> UserModel | None:
    user = db.scalar(select(UserModel).where(UserModel.google_sub == claims["sub"]))
    if user:
        return user

    email = claims.get("email")
    if claims.get("email_verified") is not True or not isinstance(email, str) or not email:
        raise HTTPException(400, detail="Use a Google account with a verified email address.")
    email = email.lower()
    if user_for_email(db, email):
        raise HTTPException(409, detail=EMAIL_CONFLICT)
    if username is None:
        return None

    name = claims.get("name")
    name = name.strip()[:120] if isinstance(name, str) else ""
    user = UserModel(name=name or username, username=username, email=email, google_sub=claims["sub"])
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(select(UserModel).where(UserModel.google_sub == claims["sub"]))
        if existing:
            return existing
        if user_for_email(db, email):
            raise HTTPException(409, detail=EMAIL_CONFLICT) from None
        if db.scalar(select(UserModel.id).where(UserModel.username == username)) is not None:
            raise HTTPException(409, detail="Username already exists. Choose another one.") from None
        raise
    return user


def link_account(user: UserModel, password: str, claims: dict, db: Session) -> UserModel:
    subject = claims["sub"]
    if user.google_sub == subject:
        return user
    if user.google_sub:
        raise HTTPException(409, detail="This account already has a Google sign-in.")
    if not user.hashed_password or not password_hash.verify(password, user.hashed_password):
        raise HTTPException(400, detail="Your current password is incorrect.")

    try:
        result = db.execute(
            update(UserModel).where(UserModel.id == user.id, UserModel.google_sub.is_(None))
            .values(google_sub=subject),
        )
        if not result.rowcount:
            db.refresh(user)
            if user.google_sub != subject:
                raise HTTPException(409, detail="This account already has a Google sign-in.")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, detail="That Google account is already linked to another account.") from None
    return user


def set_password(user: UserModel, password: str, claims: dict, db: Session) -> UserModel:
    subject = claims["sub"]
    if user.google_sub != subject:
        raise HTTPException(403, detail="Confirm with the Google account linked to your Taskboard account.")
    if user.has_password:
        raise HTTPException(409, detail="You already have a password. Use Forgot password to reset it.")

    hashed = password_hash.hash(password)
    updated = db.scalar(
        update(UserModel)
        .where(UserModel.id == user.id, UserModel.google_sub == subject, UserModel.hashed_password.is_(None))
        .values(hashed_password=hashed)
        .returning(UserModel.id),
    )
    if updated is None:
        raise HTTPException(409, detail="Unable to set a first password. Reload your account settings and try again.")
    db.commit()
    return user
