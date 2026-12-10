from datetime import datetime, timedelta, timezone

import jwt
from fastapi import BackgroundTasks, HTTPException
from pwdlib import PasswordHash
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.user.dtos import LoginSchema, UserDTO
from src.user.models import UserModel
from src.utils.mail import send_email
from src.utils.settings import settings


password_hash = PasswordHash.recommended()


def user_for_email(db: Session, email: str) -> UserModel | None:
    return db.scalars(select(UserModel).where(func.lower(UserModel.email) == email)).first()


def _check_registration(db: Session, username: str, email: str) -> None:
    if db.scalar(select(UserModel.id).where(UserModel.username == username)) is not None:
        raise HTTPException(400, detail="Username already exists.")
    if user_for_email(db, email):
        raise HTTPException(400, detail="Email already exists.")


def register(body: UserDTO, bg_task: BackgroundTasks, db: Session) -> UserModel:
    email = body.email.lower()
    _check_registration(db, body.username, email)
    user = UserModel(
        name=body.name, username=body.username, email=email,
        hashed_password=password_hash.hash(body.password),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        _check_registration(db, body.username, email)
        raise
    bg_task.add_task(send_email, [email])
    return user


def _login_user_by_email(db: Session, email: str) -> UserModel | None:
    matches = db.scalars(
        select(UserModel).where(func.lower(UserModel.email) == email.lower())
        .order_by((UserModel.email == email).desc()).limit(2),
    ).all()
    # Legacy addresses may differ only in case. Never pick one arbitrarily.
    if len(matches) == 1 or (matches and matches[0].email == email):
        return matches[0]
    return None


def authenticate_password(body: LoginSchema, db: Session) -> UserModel:
    username = body.username if body.username is not None else body.identifier
    email = body.email if body.email is not None else body.identifier
    by_username = db.scalar(select(UserModel).where(UserModel.username == username)) if username is not None else None
    by_email = _login_user_by_email(db, email) if email is not None else None
    candidates = {user.id: user for user in (by_username, by_email) if user is not None and user.has_password}

    if not candidates:
        password_hash.verify(body.password, _dummy_hash)
        if any(user and user.google_linked for user in (by_username, by_email)):
            raise HTTPException(
                401,
                detail="This account has no Taskboard password. Sign in with Google, then set a password in Account settings.",
            )
    matches = [user for user in candidates.values() if password_hash.verify(body.password, user.hashed_password)]
    if len(matches) > 1:
        raise HTTPException(409, detail="This login matches two accounts. Choose whether to use it as a username or email.")
    if not matches:
        raise HTTPException(401, detail="Invalid username, email, or password.")
    return matches[0]


_dummy_hash = password_hash.hash("unused password hash for constant-cost login checks")


def login_user(body: LoginSchema, db: Session) -> dict[str, str]:
    user = authenticate_password(body, db)
    expires = datetime.now(timezone.utc) + timedelta(minutes=settings.EXP_TIME)
    token = jwt.encode(
        {"_id": user.id, "exp": expires, "ver": user.auth_version},
        settings.SECRET_KEY, algorithm=settings.ALGORITHM,
    )
    return {"token": token}
