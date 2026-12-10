import logging

from fastapi_mail import ConnectionConfig, FastMail, MessageSchema, MessageType
from fastapi_mail.errors import ConnectionErrors

from src.utils.settings import settings


async def send_email(emails: list[str]) -> None:
    await _send(emails, "Welcome to Taskboard", "Your Taskboard account is ready.")


async def send_password_reset_email(email: str, url: str) -> None:
    await _send(
        [email],
        "Reset your Taskboard password",
        f"Use this link to reset your Taskboard password:\n\n{url}\n\n"
        "This link expires in 30 minutes. If you didn't request a reset, you can ignore this email.",
    )


async def _send(emails: list[str], subject: str, body: str) -> None:
    if not settings.MAIL_USERNAME or not settings.MAIL_PASSWORD:
        return

    config = ConnectionConfig(
        MAIL_USERNAME=settings.MAIL_USERNAME,
        MAIL_PASSWORD=settings.MAIL_PASSWORD,
        MAIL_FROM=settings.MAIL_USERNAME,
        MAIL_PORT=587,
        MAIL_SERVER="smtp.gmail.com",
        MAIL_FROM_NAME="Taskboard",
        MAIL_STARTTLS=True,
        MAIL_SSL_TLS=False,
        USE_CREDENTIALS=True,
        VALIDATE_CERTS=True,
    )
    message = MessageSchema(
        subject=subject,
        recipients=emails,
        body=body,
        subtype=MessageType.plain,
    )
    try:
        await FastMail(config).send_message(message)
    except ConnectionErrors:
        logging.getLogger(__name__).warning("Could not send email: %s", subject)
