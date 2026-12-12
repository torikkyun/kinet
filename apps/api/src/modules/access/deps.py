from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy import select

from src.core.context import Actor, get_request_context
from src.core.db import SessionDep
from src.core.errors import AppError, ErrorCode
from src.core.security import hash_token
from src.core.time import utcnow
from src.modules.identity.models import AppUser, UserSession

ACCESS_MARKER = "__kinet_access_rule__"

# Session cookie set by the login endpoint (A-04). The session row is the only
# source of truth: the cookie carries an opaque token, nothing else.
SESSION_COOKIE = "kinet_session"
# O1: a session expires after 7 idle days and hard-stops 30 days after creation.
SESSION_MAX_IDLE = timedelta(days=7)
# K11: refreshing last_used_at locks the row, so do it at most every 5 minutes.
SESSION_TOUCH_AFTER = timedelta(minutes=5)


@dataclass(frozen=True, slots=True)
class CurrentUser:
    """The authenticated user resolved from the session cookie."""

    id: UUID
    is_godmode: bool


@dataclass(frozen=True, slots=True)
class AccessRule:
    kind: str
    resource: str | None = None
    action: str | None = None


def _mark(function, rule: AccessRule):
    setattr(function, ACCESS_MARKER, rule)
    return function


def access_rule_of(function) -> AccessRule | None:
    return getattr(function, ACCESS_MARKER, None)


def Public() -> None:
    """Route dependency: the endpoint is reachable without a session."""
    return None


_mark(Public, AccessRule("public"))


def current_user(request: Request, session: SessionDep) -> CurrentUser:
    """Resolve the session cookie to an active user, or deny with 401.

    The session row and the user are read from the database on every request, so
    a disabled user or a revoked session stops working on the very next request
    (spec M1 3.1, A-08). Every invalid reason returns the same 401.
    """
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise AppError(ErrorCode.UNAUTHENTICATED)

    row = session.scalars(
        select(UserSession).where(UserSession.token_hash == hash_token(token))
    ).one_or_none()
    now = utcnow()
    if (
        row is None
        or row.expires_at <= now
        or row.last_used_at <= now - SESSION_MAX_IDLE
    ):
        raise AppError(ErrorCode.UNAUTHENTICATED)

    user = session.get(AppUser, row.user_id)
    if user is None or user.status != "active":
        raise AppError(ErrorCode.UNAUTHENTICATED)

    if row.last_used_at < now - SESSION_TOUCH_AFTER:
        row.last_used_at = now
        session.add(row)

    # K2: sync dependencies run in a threadpool with a copy of the contextvars
    # state, so ContextVar.set() here would not reach the service. Mutate the
    # shared object instead.
    context = get_request_context()
    if context is not None:
        context.actor = Actor(actor_type="user", actor_id=user.id)
        context.locale = user.locale

    return CurrentUser(id=user.id, is_godmode=user.is_godmode)


CurrentUserDep = Annotated[CurrentUser, Depends(current_user)]


def Authenticated(_: CurrentUserDep) -> None:
    """Route dependency: a valid session of an active user is required."""
    return None


_mark(Authenticated, AccessRule("authenticated"))


def WorkspaceMember() -> None:
    """Route dependency: membership (or godmode) in the workspace on the URL.

    TODO(M1 slice 2): resolve the workspace from the path and return 404 when
    the caller has no membership.
    """
    raise AppError(ErrorCode.UNAUTHENTICATED)


_mark(WorkspaceMember, AccessRule("workspace_member"))


def Godmode(user: CurrentUserDep) -> None:
    """Route dependency: the caller must be godmode; otherwise 404 (spec M1 2.2).

    The role-editing exception (403 when the caller has role:read) lands with the
    real policy in M1 slice 2.
    """
    if not user.is_godmode:
        raise AppError(ErrorCode.NOT_FOUND)


_mark(Godmode, AccessRule("godmode"))


def Can(resource: str, action: str):
    """Route dependency factory: `dependencies=[Depends(Can("work_item", "read"))]`.

    TODO(M1): replace the body with modules/access/policy.py. Until the real
    policy exists every guarded route denies, as the plan requires.
    """

    def dependency() -> None:
        raise AppError(ErrorCode.FORBIDDEN)

    dependency.__name__ = f"can_{resource}_{action}"
    return _mark(dependency, AccessRule("can", resource, action))
