"""Identity service: first-run setup, sessions, login, reset and user admin."""

import hmac
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.context import Actor, get_request_context
from src.core.errors import AppError, ErrorCode
from src.core.security import (
    generate_token,
    hash_password,
    hash_token,
    verify_password,
)
from src.core.time import utcnow
from src.modules.audit import service as audit
from src.modules.identity.models import (
    AppUser,
    LoginThrottle,
    PasswordResetToken,
    UserSession,
)
from src.modules.identity.rules import (
    RESET_REQUEST_COOLDOWN,
    SESSION_TTL,
    THROTTLE_LOCK,
    THROTTLE_MAX_FAILURES,
    THROTTLE_WINDOW,
    UNKNOWN_IP,
    normalize_email,
)
from src.modules.identity.schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    MeRead,
    ResetPasswordRequest,
    SetupCreate,
    SetupStatus,
)
from src.modules.outbox import service as outbox

# Transaction-scoped advisory lock that serialises the "only one first user"
# check across concurrent /setup requests (plan 2.1, K6).
SETUP_LOCK_KEY = 7_202_061_203


@dataclass(frozen=True)
class LoginSuccess:
    user: AppUser
    token: str
    expires_at: datetime


@dataclass(frozen=True)
class LoginFailure:
    """A failed login the route turns into a response (K1: never raise)."""

    code: ErrorCode


LoginResult = LoginSuccess | LoginFailure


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


def _lock_throttle(session: Session, email: str, now: datetime) -> LoginThrottle:
    """Insert-if-missing and lock the (email, IP) throttle row before the check.

    Two first attempts race on the primary key; INSERT ON CONFLICT DO NOTHING
    turns that into a wait instead of a unique violation, and the later SELECT
    FOR UPDATE serialises the count (K1).
    """
    ip = _request_ip()
    session.execute(
        pg_insert(LoginThrottle)
        .values(email=email, ip=ip, failed_count=0, window_started_at=now)
        .on_conflict_do_nothing(index_elements=["email", "ip"])
    )
    return session.scalars(
        select(LoginThrottle)
        .where(LoginThrottle.email == email, LoginThrottle.ip == ip)
        .with_for_update()
    ).one()


def _reset_throttle(row: LoginThrottle, now: datetime) -> None:
    row.failed_count = 0
    row.window_started_at = now
    row.locked_until = None


def login(session: Session, payload: LoginRequest) -> LoginResult:
    email = normalize_email(payload.email)
    now = utcnow()
    throttle = _lock_throttle(session, email, now)

    if throttle.locked_until is not None and throttle.locked_until > now:
        # No password check and no audit while locked (spec M1 3.5).
        return LoginFailure(ErrorCode.LOGIN_THROTTLED)
    if (
        throttle.locked_until is not None
        or now - throttle.window_started_at >= THROTTLE_WINDOW
    ):
        _reset_throttle(throttle, now)

    user = session.scalars(select(AppUser).where(AppUser.email == email)).first()
    password_ok = verify_password(
        payload.password, user.password_hash if user is not None else None
    )
    if user is not None and user.status == "active" and password_ok:
        _reset_throttle(throttle, now)
        _set_actor(user)
        audit.record(session, "user", user.id, "login", None, None)
        token, expires_at = new_session(session, user)
        return LoginSuccess(user, token, expires_at)

    # Invalid password, an unknown email, invited or disabled: one unchanged
    # answer, after one scrypt run in every case (K7).
    throttle.failed_count += 1
    if throttle.failed_count >= THROTTLE_MAX_FAILURES:
        throttle.locked_until = now + THROTTLE_LOCK
    audit.record(
        session,
        "user",
        user.id if user is not None else None,
        "login_failed",
        None,
        {"email": email},
    )
    return LoginFailure(ErrorCode.INVALID_CREDENTIALS)


def request_password_reset(session: Session, payload: ForgotPasswordRequest) -> None:
    """Queue one reset email for an active user, at most once per five minutes.

    Always returns normally: the caller answers 204 whether or not the email
    exists or is throttled (spec M1 3.1, P3).
    """
    email = normalize_email(payload.email)
    user = session.scalars(
        select(AppUser).where(AppUser.email == email).with_for_update()
    ).first()
    if user is None or user.status != "active":
        return

    now = utcnow()
    recent = session.scalars(
        select(PasswordResetToken.id)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.created_at > now - RESET_REQUEST_COOLDOWN,
        )
        .limit(1)
    ).first()
    if recent is not None:
        return

    # K3: the row starts without a hash or expiry; the worker creates the token
    # and the outbox payload carries only the row id.
    reset = PasswordResetToken(user_id=user.id, created_at=now)
    session.add(reset)
    outbox.enqueue(session, "password_reset", {"reset_id": str(reset.id)})


def reset_password(session: Session, payload: ResetPasswordRequest) -> None:
    now = utcnow()
    reset = session.scalars(
        select(PasswordResetToken)
        .where(
            PasswordResetToken.token_hash == hash_token(payload.token),
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at > now,
        )
        .with_for_update()
    ).first()
    if reset is None:
        raise AppError(ErrorCode.TOKEN_INVALID)

    user = session.scalars(
        select(AppUser).where(AppUser.id == reset.user_id).with_for_update()
    ).first()
    if user is None or user.status != "active":
        raise AppError(ErrorCode.TOKEN_INVALID)

    # One-time: mark every unused reset row of the user used, including this
    # one. Rows are kept for the five-minute request window (plan 4.3).
    session.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    user.password_hash = hash_password(payload.password)
    user.updated_at = now
    session.execute(delete(UserSession).where(UserSession.user_id == user.id))
    _set_actor(user)
    audit.record(session, "user", user.id, "password_reset", None, None)
