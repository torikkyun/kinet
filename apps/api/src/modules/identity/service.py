"""Identity service: first-run setup, sessions, login, reset and user admin."""

import hmac
from datetime import datetime

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.context import Actor, get_request_context
from src.core.errors import AppError, ErrorCode
from src.core.security import generate_token, hash_password, hash_token
from src.core.time import utcnow
from src.modules.audit import service as audit
from src.modules.identity.models import AppUser, UserSession
from src.modules.identity.rules import (
    SESSION_TTL,
    UNKNOWN_IP,
    normalize_email,
)
from src.modules.identity.schemas import MeRead, SetupCreate, SetupStatus

# Transaction-scoped advisory lock that serialises the "only one first user"
# check across concurrent /setup requests (plan 2.1, K6).
SETUP_LOCK_KEY = 7_202_061_203


def _set_actor(user: AppUser) -> None:
    # K2: assign on the live context object; a dependency runs in a threadpool
    # copy, so `set()` here would not reach the service.
    context = get_request_context()
    if context is not None:
        context.actor = Actor(actor_type="user", actor_id=user.id)


def _request_ip() -> str:
    context = get_request_context()
    return (context.ip if context is not None else None) or UNKNOWN_IP


def _user_view(user: AppUser) -> dict:
    """Fields safe to diff into the audit log; never the password hash."""
    return {
        "email": user.email,
        "name": user.name,
        "is_godmode": user.is_godmode,
        "status": user.status,
        "locale": user.locale,
    }


def me_read(user: AppUser) -> MeRead:
    return MeRead(
        id=user.id,
        email=user.email,
        name=user.name,
        locale=user.locale,
        is_godmode=user.is_godmode,
        kind=user.kind,
        status=user.status,
    )


def setup_status(session: Session) -> SetupStatus:
    has_user = session.scalar(select(AppUser.id).limit(1)) is not None
    return SetupStatus(closed=has_user, requires_token=bool(settings.setup_token))


def register_first_godmode(
    session: Session, payload: SetupCreate
) -> tuple[AppUser, str, datetime]:
    """Create the first user as an active godmode and open a session for it."""
    session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": SETUP_LOCK_KEY})
    if session.scalar(select(AppUser.id).limit(1)) is not None:
        raise AppError(ErrorCode.SETUP_CLOSED)

    expected = settings.setup_token or ""
    provided = payload.token or ""
    if expected and not hmac.compare_digest(provided, expected):
        raise AppError(ErrorCode.SETUP_TOKEN_INVALID)

    now = utcnow()
    user = AppUser(
        email=normalize_email(payload.email),
        name=payload.name,
        password_hash=hash_password(payload.password),
        is_godmode=True,
        status="active",
        locale=payload.locale,
        created_at=now,
        updated_at=now,
    )
    session.add(user)
    _set_actor(user)
    audit.record(session, "user", user.id, "register", None, _user_view(user))
    token, expires_at = new_session(session, user)
    return user, token, expires_at


def new_session(session: Session, user: AppUser) -> tuple[str, datetime]:
    """Add a session row and return the raw token (never stored) and its expiry."""
    context = get_request_context()
    now = utcnow()
    token = generate_token()
    expires_at = now + SESSION_TTL
    session.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(token),
            created_at=now,
            last_used_at=now,
            expires_at=expires_at,
            ip=_request_ip(),
            user_agent=context.user_agent if context is not None else None,
        )
    )
    return token, expires_at
