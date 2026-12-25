from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy import select, update

from src.core.context import Actor, get_request_context
from src.core.db import SessionDep
from src.core.errors import AppError, ErrorCode
from src.core.security import hash_token
from src.core.time import utcnow
from src.modules.access import policy, service
from src.modules.identity.models import AppUser, UserSession
from src.modules.workspaces.models import Project, Workspace

ACCESS_MARKER = "__kinet_access_rule__"

# Session cookie set by the login endpoint. The session row is the only
# source of truth: the cookie carries an opaque token, nothing else.
SESSION_COOKIE = "kinet_session"
# A session expires after 7 idle days; expires_at caps it at 30 days from creation.
SESSION_MAX_IDLE = timedelta(days=7)
# Refreshing last_used_at locks the row, so do it at most every 5 minutes.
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
    any_scope: bool = False
    allow_archived: bool = False


def _mark(function, rule: AccessRule):
    setattr(function, ACCESS_MARKER, rule)
    return function


def access_rule_of(function) -> AccessRule | None:
    return getattr(function, ACCESS_MARKER, None)


def Public() -> None:
    """Route dependency: the endpoint is reachable without a session."""
    return None


_mark(Public, AccessRule("public"))


def current_user(request: Request, session: SessionDep) -> Iterator[CurrentUser]:
    """Resolve the session cookie to an active user, or deny with 401.

    The session row and the user are read from the database on every request, so
    a disabled user or a revoked session stops working on the very next request.
    Every invalid reason returns the same 401.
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

    # Sync dependencies run in a threadpool with a copy of the contextvars
    # state, so ContextVar.set() here would not reach the service. Mutate the
    # shared object instead.
    context = get_request_context()
    if context is not None:
        context.actor = Actor(actor_type="user", actor_id=user.id)
        context.locale = user.locale

    yield CurrentUser(id=user.id, is_godmode=user.is_godmode)

    if row.last_used_at < now - SESSION_TOUCH_AFTER:
        # Written after the handler, not during it: the row lock lasts until
        # commit, and revoking a session locks the user before the session, so
        # holding the session row while waiting for the user row would deadlock.
        # A direct UPDATE ignores a row deleted between read and commit (the
        # ORM would raise StaleDataError), and SKIP LOCKED keeps
        # parallel requests of the same user from queueing on the row.
        session.flush()
        session.execute(
            update(UserSession)
            .where(
                UserSession.id
                == select(UserSession.id)
                .where(UserSession.id == row.id)
                .with_for_update(skip_locked=True)
                .scalar_subquery()
            )
            .values(last_used_at=now)
            .execution_options(synchronize_session=False)
        )


CurrentUserDep = Annotated[CurrentUser, Depends(current_user, scope="function")]


def Authenticated(_: CurrentUserDep) -> None:
    """Route dependency: a valid session of an active user is required."""
    return None


_mark(Authenticated, AccessRule("authenticated"))


def _workspace_by_slug(session, slug: str) -> Workspace:
    workspace = session.scalars(
        select(Workspace).where(Workspace.slug == slug)
    ).one_or_none()
    if workspace is None:
        raise AppError(ErrorCode.NOT_FOUND)
    return workspace


def _project_by_key(session, workspace_id: UUID, key: str) -> Project:
    # Scoping by workspace is what makes a project of another workspace 404.
    project = session.scalars(
        select(Project).where(Project.workspace_id == workspace_id, Project.key == key)
    ).one_or_none()
    if project is None:
        raise AppError(ErrorCode.NOT_FOUND)
    return project


def _path_param(request: Request, name: str) -> str:
    value = request.path_params.get(name)
    # PostgreSQL cannot compare a NUL byte, so treat it as a missing resource
    # instead of letting the query fail with a 500.
    if not value or "\x00" in str(value):
        raise AppError(ErrorCode.NOT_FOUND)
    return str(value)


def _workspace_membership_grants(session, user_id: UUID, workspace_id: UUID):
    """The workspace role grants, or None when the caller is not a member."""
    return service.workspace_grants(session, user_id, [workspace_id]).get(workspace_id)


def _can_level(resource: str, action: str, has_project: bool) -> str:
    """Which role decides the (resource, action)."""
    if resource in ("workspace", "role"):
        return "workspace"
    if resource == "project":
        return "workspace" if action == "create" else "project"
    if resource == "member":
        return "project" if has_project else "workspace"
    return "project"


def _read_requirement(resource: str, action: str) -> tuple[str, str]:
    """The read grant that decides 404 instead of 403."""
    if resource == "project" and action == "create":
        return ("workspace", "read")
    if resource in ("workspace", "member", "role"):
        return (resource, "read")
    return ("project", "read")


def _is_write(action: str) -> bool:
    return action in ("create", "update", "delete")


def WorkspaceMember(
    user: CurrentUserDep, request: Request, session: SessionDep
) -> None:
    """Route dependency: membership (including an empty role), or godmode.

    A non-member sees the same 404 as a workspace that does not exist.
    """
    workspace = _workspace_by_slug(session, _path_param(request, "workspace_slug"))
    if user.is_godmode:
        return
    if _workspace_membership_grants(session, user.id, workspace.id) is None:
        raise AppError(ErrorCode.NOT_FOUND)


_mark(WorkspaceMember, AccessRule("workspace_member"))


def Godmode(user: CurrentUserDep) -> None:
    """Route dependency: the caller must be godmode; otherwise 404."""
    if not user.is_godmode:
        raise AppError(ErrorCode.NOT_FOUND)


_mark(Godmode, AccessRule("godmode"))


def GodmodeRoleAdmin(
    user: CurrentUserDep, request: Request, session: SessionDep
) -> None:
    """`Godmode` for role edits: a caller with `role:read` gets 403, not 404.

    The workspace is resolved first, so godmode gets 404 for a missing workspace
    and 409 for an archived one; role CRUD is a write. A non-godmode caller who
    can see the role list is told the action is forbidden instead.
    """
    workspace = _workspace_by_slug(session, _path_param(request, "workspace_slug"))
    if user.is_godmode:
        if workspace.archived_at is not None:
            raise AppError(ErrorCode.ARCHIVED)
        return
    grants = _workspace_membership_grants(session, user.id, workspace.id)
    if grants is not None and policy.is_allowed(grants, "role", "read"):
        raise AppError(ErrorCode.FORBIDDEN)
    raise AppError(ErrorCode.NOT_FOUND)


_mark(GodmodeRoleAdmin, AccessRule("godmode"))


def Can(
    resource: str,
    action: str,
    *,
    allow_archived: bool = False,
    any_scope: bool = False,
):
    """Route dependency factory: `dependencies=[Depends(Can("project", "read"))]`.

    Order is 401 (no session) -> 404 (workspace/project/read not available) ->
    403 (readable but the grant is missing) -> 409 (archived on a write). Routes
    that stay useful on archived resources pass `allow_archived=True`.

    By default the grant must be at scope `all`. `any_scope=True` only asks that
    a grant of the pair exists at some scope; work item and comment routes use it
    and decide the effective scope in their service. Such a route must not rely
    on this gate alone: it also needs the read on related items for comments or
    structure changes.
    """

    def dependency(user: CurrentUserDep, request: Request, session: SessionDep) -> None:
        workspace = _workspace_by_slug(session, _path_param(request, "workspace_slug"))
        project_key = request.path_params.get("project_key")
        level = _can_level(resource, action, has_project=bool(project_key))
        project = None
        if level == "project":
            project = _project_by_key(
                session, workspace.id, _path_param(request, "project_key")
            )
        if user.is_godmode:
            grants = ()
        elif level == "project":
            grants = service.project_grants(session, user.id, [project.id]).get(
                project.id
            )
        else:
            grants = _workspace_membership_grants(session, user.id, workspace.id)

        if grants is None:
            raise AppError(ErrorCode.NOT_FOUND)

        # A project-create grant is checked at workspace level and does not
        # require workspace:read; project-level resources still require read.
        hidden = level == "project" or resource == "workspace"
        if (
            hidden
            and not user.is_godmode
            and not policy.is_allowed(grants, level, "read")
        ):
            raise AppError(ErrorCode.NOT_FOUND)

        if (
            resource == "member"
            and action in ("update", "delete")
            and not user.is_godmode
            and not policy.is_allowed(grants, "member", "read")
        ):
            raise AppError(ErrorCode.NOT_FOUND)

        if not user.is_godmode and not (
            policy.has_grant(grants, resource, action)
            if any_scope
            else policy.is_allowed(grants, resource, action)
        ):
            read_resource, read_action = _read_requirement(resource, action)
            if policy.is_allowed(grants, read_resource, read_action):
                raise AppError(ErrorCode.FORBIDDEN)
            raise AppError(ErrorCode.NOT_FOUND)

        if allow_archived or not _is_write(action):
            return
        if workspace.archived_at is not None or (
            project is not None and project.archived_at is not None
        ):
            raise AppError(ErrorCode.ARCHIVED)

    dependency.__name__ = f"can_{resource}_{action}"
    rule = AccessRule("can", resource, action, any_scope, allow_archived)
    return _mark(dependency, rule)
