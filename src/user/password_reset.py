from hashlib import sha256
from secrets import token_urlsafe
from time import time

from fastapi import BackgroundTasks, HTTPException
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from src.user.controller import password_hash
from src.user.models import UserModel, UserSession
from src.utils.mail import send_password_reset_email
from src.utils.settings import settings


RESET_LIFETIME = 30 * 60
RESET_COOLDOWN = 60
REQUEST_ACCEPTED = {"message": "If that email belongs to a password account, a reset link will be sent."}


def request_reset(email: str, tasks: BackgroundTasks, db: Session) -> dict[str, str]:
    if not settings.APP_BASE_URL or not settings.MAIL_USERNAME or not settings.MAIL_PASSWORD:
        raise HTTPException(503, detail="Password reset email is not available on this server.")

    # Match the stored address without allowing case variants to pick an arbitrary account.
    users = db.scalars(
        select(UserModel).where(func.lower(UserModel.email) == email.lower()).limit(2),
    ).all()
    if len(users) != 1 or not users[0].hashed_password:
        return REQUEST_ACCEPTED
    user = users[0]
    recipient = user.email
    token = token_urlsafe(32)
    now = int(time())
    expiry = now + RESET_LIFETIME
    issued = db.scalar(
        update(UserModel)
        .where(
            UserModel.id == user.id, UserModel.auth_version == user.auth_version,
            or_(
                UserModel.password_reset_expires_at.is_(None),
                UserModel.password_reset_expires_at <= expiry - RESET_COOLDOWN,
            ),
        )
        .values(password_reset_digest=sha256(token.encode()).hexdigest(), password_reset_expires_at=expiry)
        .returning(UserModel.id),
    )
    db.commit()
    if issued is not None:
        url = f"{str(settings.APP_BASE_URL).rstrip('/')}/#reset={token}"
        tasks.add_task(send_password_reset_email, recipient, url)
    return REQUEST_ACCEPTED


def reset_password(token: str, password: str, db: Session) -> None:
    digest = sha256(token.encode()).hexdigest()
    reset_digest = UserModel.password_reset_digest == digest
    if db.scalar(select(UserModel.id).where(reset_digest, UserModel.password_reset_expires_at > int(time()))) is None:
        raise HTTPException(400, detail="That password reset link is invalid or expired. Request a new one.")

    hashed = password_hash.hash(password)
    user_id = db.scalar(
        update(UserModel)
        .where(reset_digest, UserModel.password_reset_expires_at > int(time()))
        .values(
            hashed_password=hashed, auth_version=UserModel.auth_version + 1,
            password_reset_digest=None, password_reset_expires_at=None,
        )
        .returning(UserModel.id),
    )
    if user_id is None:
        raise HTTPException(400, detail="That password reset link is invalid or expired. Request a new one.")
    db.execute(delete(UserSession).where(UserSession.user_id == user_id))
    db.commit()
