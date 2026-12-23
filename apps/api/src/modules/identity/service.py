"""Identity service: first-run setup, sessions, login, reset and user admin."""

import hmac
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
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
    FORGOT_PASSWORD_MAX_REQUESTS,
    FORGOT_PASSWORD_THROTTLE_KEY,
    SESSION_TTL,
    THROTTLE_LOCK,
    THROTTLE_MAX_FAILURES,
    THROTTLE_WINDOW,
    UNKNOWN_IP,
    normalize_email,
)
from src.modules.identity.schemas import (
    ActivateRequest,
    ForgotPasswordRequest,
    LoginRequest,
    MeRead,
    PasswordChange,
    ProfileUpdate,
    ResetPasswordRequest,
    SetupCreate,
    SetupStatus,
    UserList,
    UserPatch,
    UserRead,
)
from src.modules.outbox import service as outbox
from src.modules.workspaces.models import Invitation

# Transaction-scoped advisory lock that serialises the "only one first user"
# check across concurrent /setup requests (plan 2.1, K6).
SETUP_LOCK_KEY = 7_202_061_203
# Same idea for the "at least one active godmode" invariant: count only after
# taking this lock and locking the godmode rows (K6).
GODMODE_LOCK_KEY = 7_202_061_204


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
    # hmac.compare_digest compares bytes, not str: a non-ASCII token in either
    # side would raise TypeError (a 500, and no way to set up the instance).
    if expected and not hmac.compare_digest(provided.encode(), expected.encode()):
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


def _open_throttle(session: Session, email: str, now: datetime) -> LoginThrottle | None:
    """Lock the (email, IP) counter for one attempt; None when it is throttled.

    Login and password change share this counter. Callers take it before any
    user row, which keeps the lock order the same in both.
    """
    throttle = _lock_throttle(session, email, now)
    if throttle.locked_until is not None and throttle.locked_until > now:
        # No password check and no audit while locked (spec M1 3.5).
        return None

    ip = _request_ip()
    if ip != UNKNOWN_IP:
        session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:ip, 0))"),
            {"ip": ip},
        )
        ip_failures = session.scalar(
            select(func.coalesce(func.sum(LoginThrottle.failed_count), 0)).where(
                LoginThrottle.ip == ip,
                LoginThrottle.email != FORGOT_PASSWORD_THROTTLE_KEY,
                LoginThrottle.window_started_at > now - THROTTLE_WINDOW,
            )
        )
        if ip_failures >= 100:
            return None

    if (
        throttle.locked_until is not None
        or now - throttle.window_started_at >= THROTTLE_WINDOW
    ):
        _reset_throttle(throttle, now)
    return throttle


def _count_failure(throttle: LoginThrottle, now: datetime) -> None:
    throttle.failed_count += 1
    if throttle.failed_count >= THROTTLE_MAX_FAILURES:
        throttle.locked_until = now + THROTTLE_LOCK


def login(session: Session, payload: LoginRequest) -> LoginResult:
    email = normalize_email(payload.email)
    now = utcnow()
    throttle = _open_throttle(session, email, now)
    if throttle is None:
        return LoginFailure(ErrorCode.LOGIN_THROTTLED)

    user = session.scalars(select(AppUser).where(AppUser.email == email)).first()
    password_ok = verify_password(
        payload.password, user.password_hash if user is not None else None
    )
    if user is not None and user.status == "active" and password_ok:
        # C1: password verification ran without a lock, so a concurrent password
        # change/reset or disable may have committed since. Re-read the user
        # under its row lock and reject a hash that changed; the session insert
        # must not outlive a session purge that already committed.
        checked_hash = user.password_hash
        user = _lock_user(session, user.id)
        password_ok = user.password_hash == checked_hash
    if user is not None and user.status == "active" and password_ok:
        _reset_throttle(throttle, now)
        _set_actor(user)
        audit.record(session, "user", user.id, "login", None, None)
        token, expires_at = new_session(session, user)
        return LoginSuccess(user, token, expires_at)

    # Invalid password, an unknown email, invited or disabled: one unchanged
    # answer, after one scrypt run in every case (K7).
    _count_failure(throttle, now)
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
    """Queue the same normalized-email job regardless of account existence."""
    # Checked before the job is queued and without reading the user, so the
    # answer cannot reveal whether the email exists.
    ip = _request_ip()
    if ip != UNKNOWN_IP:
        now = utcnow()
        counter = _lock_throttle(session, FORGOT_PASSWORD_THROTTLE_KEY, now)
        if now - counter.window_started_at >= THROTTLE_WINDOW:
            _reset_throttle(counter, now)
        if counter.failed_count >= FORGOT_PASSWORD_MAX_REQUESTS:
            raise AppError(ErrorCode.TOO_MANY_REQUESTS)
        counter.failed_count += 1
    email = normalize_email(payload.email)
    outbox.enqueue(session, "password_reset", {"email": email})


def reset_password(session: Session, payload: ResetPasswordRequest) -> None:
    token_hash = hash_token(payload.token)
    # N3: find the owner without locking the token, then take the user lock
    # first. Every other path that touches both rows (disable, email change,
    # another reset) locks the user first, so this order cannot deadlock.
    owner = session.execute(
        select(PasswordResetToken.id, PasswordResetToken.user_id).where(
            PasswordResetToken.token_hash == token_hash
        )
    ).first()
    if owner is None:
        raise AppError(ErrorCode.TOKEN_INVALID)
    reset_id, user_id = owner

    user = session.scalars(
        select(AppUser)
        .where(AppUser.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one_or_none()
    if user is None or user.status != "active":
        raise AppError(ErrorCode.TOKEN_INVALID)

    now = utcnow()
    # The token may have expired, been used or been cancelled while this request
    # waited for the user lock: re-check it under its own row lock.
    reset = session.scalars(
        select(PasswordResetToken)
        .where(
            PasswordResetToken.id == reset_id,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at > now,
        )
        .with_for_update()
    ).one_or_none()
    if reset is None:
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


def activate(session: Session, payload: ActivateRequest) -> LoginSuccess:
    token_hash = hash_token(payload.token)
    # Resolve the owner without locking the invitation; identity changes lock user first.
    owner = session.execute(
        select(Invitation.id, Invitation.user_id).where(
            Invitation.token_hash == token_hash
        )
    ).first()
    if owner is None:
        raise AppError(ErrorCode.TOKEN_INVALID)
    invitation_id, user_id = owner

    user = _lock_user(session, user_id)
    if user.status != "invited":
        raise AppError(ErrorCode.TOKEN_INVALID)

    now = utcnow()
    invitation = session.scalars(
        select(Invitation)
        .where(
            Invitation.id == invitation_id,
            Invitation.user_id == user_id,
            Invitation.token_hash == token_hash,
            Invitation.used_at.is_(None),
            Invitation.expires_at > now,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one_or_none()
    if invitation is None:
        raise AppError(ErrorCode.TOKEN_INVALID)

    session.execute(
        update(Invitation)
        .where(Invitation.user_id == user.id, Invitation.used_at.is_(None))
        .values(used_at=now)
    )
    before = _user_view(user)
    user.password_hash = hash_password(payload.password)
    user.name = payload.name
    user.status = "active"
    user.updated_at = now
    _set_actor(user)
    audit.record(session, "user", user.id, "activate", before, _user_view(user))
    token, expires_at = new_session(session, user)
    return LoginSuccess(user, token, expires_at)


def user_read(user: AppUser) -> UserRead:
    return UserRead(
        id=user.id,
        email=user.email,
        name=user.name,
        kind=user.kind,
        is_godmode=user.is_godmode,
        status=user.status,
        locale=user.locale,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def _load_user(session: Session, user_id: UUID) -> AppUser:
    user = session.get(AppUser, user_id)
    if user is None:
        raise AppError(ErrorCode.UNAUTHENTICATED)
    return user


def _lock_user(session: Session, user_id: UUID) -> AppUser:
    user = session.scalars(
        select(AppUser)
        .where(AppUser.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one_or_none()
    if user is None:
        raise AppError(ErrorCode.NOT_FOUND)
    return user


def me(session: Session, user_id: UUID) -> MeRead:
    return me_read(_load_user(session, user_id))


def logout(session: Session, user_id: UUID, token: str | None) -> None:
    if token:
        session.execute(
            delete(UserSession).where(
                UserSession.user_id == user_id,
                UserSession.token_hash == hash_token(token),
            )
        )
    audit.record(session, "user", user_id, "logout", None, None)


def update_profile(session: Session, user_id: UUID, payload: ProfileUpdate) -> MeRead:
    user = _lock_user(session, user_id)
    before = _user_view(user)
    if payload.name is not None:
        user.name = payload.name
    if payload.locale is not None:
        user.locale = payload.locale
    after = _user_view(user)
    if before != after:
        user.updated_at = utcnow()
        audit.record(session, "user", user.id, "update", before, after)
    return me_read(user)


def change_password(
    session: Session,
    user_id: UUID,
    current_token: str | None,
    payload: PasswordChange,
) -> LoginFailure | None:
    # The email is read without a lock. If it changes before the user lock, the
    # counter already taken for the old email still applies.
    email = session.scalar(select(AppUser.email).where(AppUser.id == user_id))
    now = utcnow()
    throttle = _open_throttle(session, email, now)
    if throttle is None:
        return LoginFailure(ErrorCode.LOGIN_THROTTLED)
    user = _lock_user(session, user_id)
    if not verify_password(payload.current_password, user.password_hash):
        # Returned, not raised: an AppError would roll back this count.
        _count_failure(throttle, now)
        return LoginFailure(ErrorCode.INVALID_CREDENTIALS)
    _reset_throttle(throttle, now)

    user.password_hash = hash_password(payload.new_password)
    user.updated_at = utcnow()
    others = delete(UserSession).where(UserSession.user_id == user.id)
    if current_token:
        others = others.where(UserSession.token_hash != hash_token(current_token))
    session.execute(others)
    _cancel_pending_tokens(session, user.id, now)
    audit.record(session, "user", user.id, "password_change", None, None)
    return None


def _cancel_pending_tokens(session: Session, user_id: UUID, now: datetime) -> None:
    session.execute(
        update(Invitation)
        .where(
            Invitation.user_id == user_id,
            Invitation.used_at.is_(None),
        )
        .values(used_at=now)
    )
    session.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user_id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )


def _lock_godmode_rows(session: Session) -> list[AppUser]:
    return list(
        session.scalars(
            select(AppUser)
            .where(AppUser.is_godmode.is_(True))
            .order_by(AppUser.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).all()
    )


def _require_another_active_godmode(session: Session, target: AppUser) -> None:
    godmodes = _lock_godmode_rows(session)
    if not any(user.id != target.id and user.status == "active" for user in godmodes):
        raise AppError(ErrorCode.LAST_GODMODE)


def _take_godmode_lock(session: Session) -> None:
    session.execute(
        text("SELECT pg_advisory_xact_lock(:key)"), {"key": GODMODE_LOCK_KEY}
    )


def _set_disabled(
    session: Session, caller_id: UUID, target_row: AppUser, disabled: bool
) -> UserRead:
    if target_row.id == caller_id:
        raise AppError(ErrorCode.SELF_MODIFY_FORBIDDEN)

    if not disabled:
        target = _lock_user(session, target_row.id)
        if target.status != "disabled":
            return user_read(target)
        before = _user_view(target)
        # D24: a user with a password comes back active, one without goes back
        # to invited and must be sent a fresh invitation.
        target.status = "active" if target.password_hash else "invited"
        target.updated_at = utcnow()
        audit.record(
            session, "user", target.id, "user_enable", before, _user_view(target)
        )
        return user_read(target)

    target = _lock_user(session, target_row.id)
    if target.status == "disabled":
        return user_read(target)
    if target.is_godmode and target.status == "active":
        _require_another_active_godmode(session, target)
    before = _user_view(target)
    target.status = "disabled"
    target.updated_at = utcnow()
    session.execute(delete(UserSession).where(UserSession.user_id == target.id))
    _cancel_pending_tokens(session, target.id, target.updated_at)
    audit.record(session, "user", target.id, "user_disable", before, _user_view(target))
    return user_read(target)


def _set_godmode(
    session: Session, caller_id: UUID, target_row: AppUser, value: bool
) -> UserRead:
    if value is False and target_row.id == caller_id:
        raise AppError(ErrorCode.SELF_MODIFY_FORBIDDEN)

    target = _lock_user(session, target_row.id)
    # N4: the no-op comparison has to run on the locked row. Compared before the
    # lock, two concurrent grants both passed it and each wrote an audit row
    # (the second with an empty diff), which breaks spec 3.5.
    if target.is_godmode == value:
        return user_read(target)
    if value is False and target.status == "active":
        _require_another_active_godmode(session, target)
    before = _user_view(target)
    target.is_godmode = value
    target.updated_at = utcnow()
    action = "godmode_grant" if value else "godmode_revoke"
    audit.record(session, "user", target.id, action, before, _user_view(target))
    return user_read(target)


def _change_email(session: Session, target: AppUser, email: str) -> UserRead:
    email = normalize_email(email)
    if email != target.email:
        taken = session.scalars(
            select(AppUser.id).where(AppUser.email == email)
        ).first()
        if taken is not None:
            raise AppError(ErrorCode.EMAIL_TAKEN)

    target = _lock_user(session, target.id)
    before = _user_view(target)
    if target.email != email:
        target.email = email
        target.updated_at = utcnow()
        try:
            # N2: the pre-check races another change to the same address, so the
            # unique constraint is the real arbiter; surface it as EMAIL_TAKEN
            # instead of letting the commit fail with a 500.
            session.flush()
        except IntegrityError as exc:
            raise AppError(ErrorCode.EMAIL_TAKEN) from exc
        _cancel_pending_tokens(session, target.id, target.updated_at)
    after = _user_view(target)
    if before != after:
        audit.record(session, "user", target.id, "update", before, after)
    return user_read(target)


def update_user(
    session: Session, caller_id: UUID, target_id: UUID, payload: UserPatch
) -> UserRead:
    # Taken before the caller is re-read so a revoke that is still uncommitted
    # blocks this request instead of letting a revoked caller act on stale state.
    _take_godmode_lock(session)
    caller_status, caller_is_godmode = session.execute(
        select(AppUser.status, AppUser.is_godmode).where(AppUser.id == caller_id)
    ).one()
    if caller_status != "active":
        raise AppError(ErrorCode.UNAUTHENTICATED)
    if not caller_is_godmode:
        raise AppError(ErrorCode.NOT_FOUND)
    target = session.get(AppUser, target_id)
    if target is None:
        raise AppError(ErrorCode.NOT_FOUND)
    if payload.email is not None:
        return _change_email(session, target, payload.email)
    if payload.disabled is not None:
        return _set_disabled(session, caller_id, target, payload.disabled)
    return _set_godmode(session, caller_id, target, bool(payload.is_godmode))


def _cursor_id(cursor: str) -> UUID:
    try:
        return UUID(cursor)
    except ValueError as exc:
        raise AppError(ErrorCode.BAD_REQUEST) from exc


def list_users(session: Session, cursor: str | None, limit: int) -> UserList:
    statement = select(AppUser).order_by(AppUser.id.desc()).limit(limit + 1)
    if cursor:
        statement = statement.where(AppUser.id < _cursor_id(cursor))
    rows = list(session.scalars(statement).all())
    has_more = len(rows) > limit
    items = rows[:limit]
    return UserList(
        items=[user_read(user) for user in items],
        next_cursor=str(items[-1].id) if has_more else None,
    )
