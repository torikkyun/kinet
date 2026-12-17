from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.security import generate_token, hash_token
from src.core.time import utcnow
from src.modules.identity.models import AppUser, PasswordResetToken
from src.modules.identity.rules import RESET_REQUEST_COOLDOWN
from src.modules.instance.service import send_email
from src.modules.outbox.service import register_handler

RESET_TOKEN_TTL = timedelta(hours=1)


@register_handler("password_reset")
def handle_password_reset(session: Session, payload: dict[str, Any]) -> None:
    email = payload.get("email")
    if not isinstance(email, str):
        raise ValueError("password_reset job requires an email")

    user = session.scalars(
        select(AppUser)
        .where(AppUser.email == email)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one_or_none()
    if user is None or user.status != "active":
        return

    now = utcnow()
    recent = session.scalar(
        select(PasswordResetToken.id)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.created_at > now - RESET_REQUEST_COOLDOWN,
        )
        .limit(1)
    )
    if recent is not None:
        return

    token = generate_token()
    expires_at = now + RESET_TOKEN_TTL
    session.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(token),
            created_at=now,
            expires_at=expires_at,
        )
    )
    session.flush()
    send_email(
        session,
        "password_reset",
        user.locale,
        user.email,
        {
            "user_name": user.name,
            "reset_url": f"{settings.public_url}/reset#token={token}",
            "expires_at": expires_at.strftime("%Y-%m-%d %H:%M UTC"),
        },
        secrets=[token],
    )
