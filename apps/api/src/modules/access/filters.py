"""`where` conditions that filter lists to what the caller may read.

Workspace, project and audit lists use these directly (spec project 5.3). The
own/assigned scope translation for work items belongs to M2 (plan P2), when the
work_item tables exist.
"""

from typing import Protocol
from uuid import UUID

from sqlalchemy import and_, exists, false, not_, or_, select, true
from sqlalchemy.sql.elements import ColumnElement

from src.modules.access.models import RoleGrant
from src.modules.audit.models import AuditLog
from src.modules.workspaces.models import (
    Project,
    ProjectMembership,
    Workspace,
    WorkspaceMembership,
)


class Actor(Protocol):
    id: UUID
    is_godmode: bool


# Every subquery below names its own FROM explicitly and correlates only that
# table: a caller may already join WorkspaceMembership/ProjectMembership, and
# without correlate_except SQLAlchemy would drop the FROM and fail to compile.
def _workspace_grant_exists(
    workspace, user_id: UUID, resource: str, action: str
) -> ColumnElement[bool]:
    """A grant in the workspace role of `user_id` for that `workspace`."""
    return exists(
        select(1)
        .select_from(WorkspaceMembership)
        .join(RoleGrant, RoleGrant.role_id == WorkspaceMembership.role_id)
        .correlate_except(WorkspaceMembership)
        .where(
            WorkspaceMembership.user_id == user_id,
            WorkspaceMembership.workspace_id == workspace,
            RoleGrant.resource == resource,
            RoleGrant.action == action,
            RoleGrant.scope == "all",
        )
    )


def _override_grant_exists(
    project, user_id: UUID, resource: str, action: str
) -> ColumnElement[bool]:
    """A grant in the override role of `user_id` in that `project`."""
    return exists(
        select(1)
        .select_from(ProjectMembership)
        .join(RoleGrant, RoleGrant.role_id == ProjectMembership.role_id)
        .correlate_except(ProjectMembership)
        .where(
            ProjectMembership.user_id == user_id,
            ProjectMembership.project_id == project,
            RoleGrant.resource == resource,
            RoleGrant.action == action,
            RoleGrant.scope == "all",
        )
    )


def _has_override(project, user_id: UUID) -> ColumnElement[bool]:
    return exists(
        select(1)
        .select_from(ProjectMembership)
        .correlate_except(ProjectMembership)
        .where(
            ProjectMembership.user_id == user_id,
            ProjectMembership.project_id == project,
        )
    )


def _effective_project_grant_exists(
    project_id,
    workspace_id,
    user_id: UUID,
    resource: str,
    action: str,
) -> ColumnElement[bool]:
    has_override = _has_override(project_id, user_id)
    return or_(
        and_(
            has_override,
            _override_grant_exists(project_id, user_id, resource, action),
        ),
        and_(
            not_(has_override),
            _workspace_grant_exists(workspace_id, user_id, resource, action),
        ),
    )


def visible_workspaces(actor: Actor) -> ColumnElement[bool]:
    """Membership, including a member with an empty role (spec M1 3.2, K5)."""
    if actor.is_godmode:
        return true()
    return exists(
        select(1)
        .select_from(WorkspaceMembership)
        .correlate_except(WorkspaceMembership)
        .where(
            WorkspaceMembership.user_id == actor.id,
            WorkspaceMembership.workspace_id == Workspace.id,
        )
    )


def visible_projects(actor: Actor, workspace_id: UUID) -> ColumnElement[bool]:
    """Projects where the effective role holds project:read.

    An override replaces the workspace role, so a project the override cannot
    read stays hidden even when the workspace role could read it.
    """
    in_workspace = Project.workspace_id == workspace_id
    if actor.is_godmode:
        return in_workspace
    return and_(
        in_workspace,
        _override_grant_exists(Project.id, actor.id, "project", "read")
        | and_(
            not_(_has_override(Project.id, actor.id)),
            _workspace_grant_exists(workspace_id, actor.id, "project", "read"),
        ),
    )


def visible_audit(
    actor: Actor, workspace_id: UUID | None = None
) -> ColumnElement[bool]:
    """Audit rows the caller may read (spec project 5.3).

    Project rows use the effective role in the project; workspace rows use the
    workspace role; instance rows (no workspace) are godmode-only.
    """
    if actor.is_godmode:
        return true() if workspace_id is None else AuditLog.workspace_id == workspace_id
    if workspace_id is None:
        return false()

    workspace_read = _workspace_grant_exists(
        workspace_id, actor.id, "audit_log", "read"
    )
    project_audit = and_(
        _effective_project_grant_exists(
            AuditLog.project_id,
            AuditLog.workspace_id,
            actor.id,
            "audit_log",
            "read",
        ),
        _effective_project_grant_exists(
            AuditLog.project_id,
            AuditLog.workspace_id,
            actor.id,
            "project",
            "read",
        ),
    )
    return and_(
        AuditLog.workspace_id == workspace_id,
        or_(
            and_(AuditLog.project_id.is_(None), workspace_read),
            and_(AuditLog.project_id.is_not(None), project_audit),
        ),
    )


def has_visible_audit_access(actor: Actor, workspace_id: UUID) -> ColumnElement[bool]:
    """Whether the caller may see audit rows in this workspace, even if empty."""
    if actor.is_godmode:
        return true()
    return or_(
        _workspace_grant_exists(workspace_id, actor.id, "audit_log", "read"),
        exists(
            select(1)
            .select_from(Project)
            .correlate_except(Project)
            .where(
                Project.workspace_id == workspace_id,
                _effective_project_grant_exists(
                    Project.id,
                    Project.workspace_id,
                    actor.id,
                    "audit_log",
                    "read",
                ),
                _effective_project_grant_exists(
                    Project.id,
                    Project.workspace_id,
                    actor.id,
                    "project",
                    "read",
                ),
            )
        ),
    )
