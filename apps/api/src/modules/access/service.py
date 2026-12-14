"""DB-backed access reads for `can` blocks and the route dependencies.

Rules live in `access.policy`; this module only loads the grants they need. Every
function takes a list and loads its data in a handful of queries, so callers can
compute `can` for a whole page without a query per row (spec M1 3.6).
"""

from collections.abc import Iterable, Sequence
from typing import Protocol
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session, aliased

from src.core.errors import AppError, ErrorCode
from src.modules.access import policy
from src.modules.access.catalog import DEFAULT_ROLE_GRANTS
from src.modules.access.models import Role, RoleGrant
from src.modules.access.schemas import (
    MemberCan,
    OverrideCan,
    ProjectCan,
    RoleCan,
    WorkspaceCan,
)
from src.modules.audit import service as audit
from src.modules.workspaces.models import (
    Project,
    ProjectMembership,
    Workspace,
    WorkspaceMembership,
)


class Actor(Protocol):
    """A resolved caller; `access.deps.CurrentUser` satisfies it."""

    id: UUID
    is_godmode: bool


class MemberFact(Protocol):
    """One member row whose `can` is being computed."""

    user_id: UUID
    status: str


def role_grants(
    session: Session, role_ids: Iterable[UUID]
) -> dict[UUID, tuple[RoleGrant, ...]]:
    """Load grants for many roles at once; roles without grants map to ()."""
    ids = set(role_ids)
    if not ids:
        return {}
    rows = session.scalars(
        select(RoleGrant)
        .where(RoleGrant.role_id.in_(ids))
        .execution_options(populate_existing=True)
    ).all()
    grouped: dict[UUID, list[RoleGrant]] = {role_id: [] for role_id in ids}
    for row in rows:
        grouped[row.role_id].append(row)
    return {role_id: tuple(grants) for role_id, grants in grouped.items()}


def workspace_grants(
    session: Session, user_id: UUID, workspace_ids: Iterable[UUID]
) -> dict[UUID, tuple[RoleGrant, ...]]:
    """Workspace-role grants per workspace the user belongs to, in one query."""
    ids = set(workspace_ids)
    if not ids:
        return {}
    rows = session.execute(
        select(WorkspaceMembership.workspace_id, RoleGrant)
        .outerjoin(RoleGrant, RoleGrant.role_id == WorkspaceMembership.role_id)
        .where(
            WorkspaceMembership.user_id == user_id,
            WorkspaceMembership.workspace_id.in_(ids),
        )
        .execution_options(populate_existing=True)
    ).all()
    return _group_grants(rows, key_index=0)


def project_grants(
    session: Session, user_id: UUID, project_ids: Iterable[UUID]
) -> dict[UUID, tuple[RoleGrant, ...]]:
    """Effective project grants: the override role, else the workspace role."""
    ids = set(project_ids)
    if not ids:
        return {}
    rows = session.execute(
        select(Project.id, RoleGrant)
        .select_from(Project)
        .join(
            WorkspaceMembership,
            and_(
                WorkspaceMembership.workspace_id == Project.workspace_id,
                WorkspaceMembership.user_id == user_id,
            ),
        )
        .outerjoin(
            ProjectMembership,
            and_(
                ProjectMembership.project_id == Project.id,
                ProjectMembership.user_id == user_id,
            ),
        )
        .outerjoin(
            RoleGrant,
            RoleGrant.role_id
            == func.coalesce(ProjectMembership.role_id, WorkspaceMembership.role_id),
        )
        .where(Project.id.in_(ids))
        .execution_options(populate_existing=True)
    ).all()
    return _group_grants(rows, key_index=0)


def lock_workspace_access(
    session: Session, workspace_id: UUID, actor: Actor
) -> tuple[Workspace, tuple[RoleGrant, ...]]:
    """Lock a workspace, then reload its current state and the caller's grants.

    Slice-4 mutations call this before reading or locking project, membership,
    role, or grant rows. The order is workspace (`FOR NO KEY UPDATE`) before
    those rows; if identity rows also need locks, take them first in their
    existing user-to-token/session order. The returned workspace is refreshed
    (including `archived_at`); callers must reject archived writes except for
    the contract's allowed operations. Permission queries refresh ORM grants
    so an earlier Can dependency cannot supply stale rights.
    """
    workspace = session.scalars(
        select(Workspace)
        .where(Workspace.id == workspace_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    ).one_or_none()
    if workspace is None:
        raise AppError(ErrorCode.NOT_FOUND)
    if actor.is_godmode:
        return workspace, ()
    grants = workspace_grants(session, actor.id, [workspace_id]).get(workspace_id)
    if grants is None:
        raise AppError(ErrorCode.NOT_FOUND)
    return workspace, grants


def seed_workspace_roles(session: Session, workspace_id: UUID) -> list[Role]:
    """Create the four catalog-based roles and their individual audit records."""
    roles: list[Role] = []
    for name, grants in DEFAULT_ROLE_GRANTS.items():
        role = Role(workspace_id=workspace_id, name=name)
        session.add(role)
        session.flush()
        audit.record(
            session,
            "role",
            role.id,
            "create",
            None,
            {"name": role.name},
            workspace_id=workspace_id,
        )
        for grant in grants:
            session.add(
                RoleGrant(
                    role_id=role.id,
                    resource=grant.resource,
                    action=grant.action,
                    scope=grant.scope,
                    field_groups=list(grant.field_groups),
                )
            )
            audit.record(
                session,
                "role_grant",
                f"{role.id}:{grant.resource}:{grant.action}",
                "create",
                None,
                {
                    "resource": grant.resource,
                    "action": grant.action,
                    "scope": grant.scope,
                    "field_groups": list(grant.field_groups),
                },
                workspace_id=workspace_id,
            )
        roles.append(role)
    return roles


def _group_grants(rows, *, key_index: int) -> dict[UUID, tuple[RoleGrant, ...]]:
    grouped: dict[UUID, list[RoleGrant]] = {}
    for row in rows:
        key = row[key_index]
        grouped.setdefault(key, [])
        grant = row[1]
        if grant is not None:
            grouped[key].append(grant)
    return {key: tuple(grants) for key, grants in grouped.items()}


def _grants_for_users(
    session: Session, user_ids: Sequence[UUID], workspace_id: UUID
) -> dict[UUID, tuple[RoleGrant, ...]]:
    if not user_ids:
        return {}
    rows = session.execute(
        select(WorkspaceMembership.user_id, RoleGrant)
        .outerjoin(RoleGrant, RoleGrant.role_id == WorkspaceMembership.role_id)
        .where(
            WorkspaceMembership.workspace_id == workspace_id,
            WorkspaceMembership.user_id.in_(user_ids),
        )
    ).all()
    return _group_grants(rows, key_index=0)


def _override_grants(
    session: Session, user_ids: Sequence[UUID], workspace_id: UUID
) -> dict[tuple[UUID, UUID], tuple[RoleGrant, ...]]:
    """Override grants keyed by (user_id, project_id); absent means no override."""
    if not user_ids:
        return {}
    rows = session.execute(
        select(ProjectMembership.user_id, ProjectMembership.project_id, RoleGrant)
        .outerjoin(RoleGrant, RoleGrant.role_id == ProjectMembership.role_id)
        .where(
            ProjectMembership.workspace_id == workspace_id,
            ProjectMembership.user_id.in_(user_ids),
        )
    ).all()
    grouped: dict[tuple[UUID, UUID], list[RoleGrant]] = {}
    for user_id, project_id, grant in rows:
        key = (user_id, project_id)
        grouped.setdefault(key, [])
        if grant is not None:
            grouped[key].append(grant)
    return {key: tuple(grants) for key, grants in grouped.items()}


def _audit_through_project(
    session: Session, user_id: UUID, workspace_ids: Iterable[UUID]
) -> set[UUID]:
    """Workspaces where a readable project grants access to project audit rows."""
    ids = set(workspace_ids)
    if not ids:
        return set()
    audit_grant = aliased(RoleGrant)
    project_grant = aliased(RoleGrant)
    effective_role_id = func.coalesce(
        ProjectMembership.role_id, WorkspaceMembership.role_id
    )
    rows = session.scalars(
        select(Project.workspace_id)
        .distinct()
        .select_from(Project)
        .join(
            WorkspaceMembership,
            and_(
                WorkspaceMembership.workspace_id == Project.workspace_id,
                WorkspaceMembership.user_id == user_id,
            ),
        )
        .outerjoin(
            ProjectMembership,
            and_(
                ProjectMembership.project_id == Project.id,
                ProjectMembership.user_id == user_id,
            ),
        )
        .join(audit_grant, audit_grant.role_id == effective_role_id)
        .join(project_grant, project_grant.role_id == effective_role_id)
        .where(
            Project.workspace_id.in_(ids),
            audit_grant.resource == "audit_log",
            audit_grant.action == "read",
            audit_grant.scope == "all",
            project_grant.resource == "project",
            project_grant.action == "read",
            project_grant.scope == "all",
        )
    ).all()
    return set(rows)


def can_for_workspaces(
    session: Session, actor: Actor, workspaces: Sequence[Workspace]
) -> dict[UUID, WorkspaceCan]:
    workspace_ids = [workspace.id for workspace in workspaces]
    grants = (
        {} if actor.is_godmode else workspace_grants(session, actor.id, workspace_ids)
    )
    audit_through_project = (
        set()
        if actor.is_godmode
        else _audit_through_project(session, actor.id, workspace_ids)
    )
    return {
        workspace.id: policy.workspace_can(
            grants.get(workspace.id, ()),
            archived=workspace.archived_at is not None,
            godmode=actor.is_godmode,
            read_audit_through_project=workspace.id in audit_through_project,
        )
        for workspace in workspaces
    }


def can_for_projects(
    session: Session,
    actor: Actor,
    projects: Sequence[Project],
    *,
    workspace_archived: bool,
) -> dict[UUID, ProjectCan]:
    grants = (
        {}
        if actor.is_godmode
        else project_grants(session, actor.id, [project.id for project in projects])
    )
    return {
        project.id: policy.project_can(
            grants.get(project.id, ()),
            archived=project.archived_at is not None,
            workspace_archived=workspace_archived,
            godmode=actor.is_godmode,
        )
        for project in projects
    }


def can_for_roles(actor: Actor, workspace: Workspace) -> RoleCan:
    return policy.role_can(
        godmode=actor.is_godmode, archived=workspace.archived_at is not None
    )


def can_for_members(
    session: Session,
    actor: Actor,
    workspace: Workspace,
    members: Sequence[MemberFact],
) -> dict[UUID, MemberCan]:
    if not members:
        return {}
    user_ids = [member.user_id for member in members]
    member_grants = _grants_for_users(session, user_ids, workspace.id)
    overrides = _override_grants(session, user_ids, workspace.id)
    actor_workspace = (
        ()
        if actor.is_godmode
        else workspace_grants(session, actor.id, [workspace.id]).get(workspace.id, ())
    )
    actor_projects = project_grants(
        session, actor.id, [project_id for (_, project_id) in overrides]
    )
    return {
        member.user_id: policy.member_can(
            actor_workspace_grants=actor_workspace,
            actor_project_grants=actor_projects,
            member_workspace_grants=member_grants.get(member.user_id, ()),
            member_override_grants={
                project_id: grants
                for (user_id, project_id), grants in overrides.items()
                if user_id == member.user_id
            },
            is_self=member.user_id == actor.id,
            is_invited=member.status == "invited",
            workspace_archived=workspace.archived_at is not None,
            godmode=actor.is_godmode,
        )
        for member in members
    }


def can_for_project_members(
    session: Session,
    actor: Actor,
    project: Project,
    members: Sequence[MemberFact],
    *,
    workspace_archived: bool,
) -> dict[UUID, OverrideCan]:
    if not members:
        return {}
    user_ids = [member.user_id for member in members]
    member_grants = _grants_for_users(session, user_ids, project.workspace_id)
    overrides = _override_grants(session, user_ids, project.workspace_id)
    actor_grants = (
        ()
        if actor.is_godmode
        else project_grants(session, actor.id, [project.id]).get(project.id, ())
    )
    result: dict[UUID, OverrideCan] = {}
    for member in members:
        override = overrides.get((member.user_id, project.id))
        result[member.user_id] = policy.project_member_can(
            actor_project_grants=actor_grants,
            member_effective_grants=(
                override
                if override is not None
                else member_grants.get(member.user_id, ())
            ),
            member_workspace_grants=member_grants.get(member.user_id, ()),
            member_override_grants=override,
            is_self=member.user_id == actor.id,
            archived=project.archived_at is not None,
            workspace_archived=workspace_archived,
            godmode=actor.is_godmode,
        )
    return result


def assignable_roles(
    session: Session,
    actor: Actor,
    workspace: Workspace,
    *,
    project: Project | None = None,
) -> list[Role]:
    """Roles the caller may assign at that scope (spec M1 3.3, 4.5)."""
    if project is None:
        actor_grants = (
            ()
            if actor.is_godmode
            else workspace_grants(session, actor.id, [workspace.id]).get(
                workspace.id, ()
            )
        )
    else:
        actor_grants = (
            ()
            if actor.is_godmode
            else project_grants(session, actor.id, [project.id]).get(project.id, ())
        )

    if not actor.is_godmode and not (
        policy.is_allowed(actor_grants, "member", "create")
        or policy.is_allowed(actor_grants, "member", "update")
    ):
        return []

    roles = session.scalars(
        select(Role).where(Role.workspace_id == workspace.id).order_by(Role.name)
    ).all()
    grants = role_grants(session, [role.id for role in roles])
    return [
        role
        for role in roles
        if policy.role_is_assignable(
            grants.get(role.id, ()), actor_grants, godmode=actor.is_godmode
        )
    ]
