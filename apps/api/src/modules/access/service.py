"""DB-backed access reads for `can` blocks and the route dependencies.

Rules live in `access.policy`; this module only loads the grants they need. Every
function takes a list and loads its data in a handful of queries, so callers can
compute `can` for a whole page without a query per row.
"""

from collections.abc import Iterable, Sequence
from typing import Protocol
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from src.core.errors import AppError, ErrorCode
from src.core.pagination import CursorParams, parse_cursor_id
from src.core.time import utcnow
from src.modules.access import policy
from src.modules.access.catalog import DEFAULT_ROLE_GRANTS
from src.modules.access.filters import Actor, visible_projects
from src.modules.access.models import PermissionCatalog, Role, RoleGrant
from src.modules.access.schemas import (
    AssignableRoleList,
    AssignableRoleRead,
    MemberCan,
    OverrideCan,
    PermissionCatalogList,
    PermissionCatalogRead,
    ProjectCan,
    RoleCan,
    RoleClone,
    RoleCreate,
    RoleGrantInput,
    RoleGrantRead,
    RoleGrantsUpdate,
    RoleList,
    RoleRead,
    RoleUpdate,
    WorkspaceCan,
)
from src.modules.audit import service as audit
from src.modules.identity.models import AppUser
from src.modules.workspaces.models import (
    Project,
    ProjectMembership,
    Workspace,
    WorkspaceMembership,
)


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
        .order_by(RoleGrant.role_id, RoleGrant.resource, RoleGrant.action)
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
        .order_by(RoleGrant.role_id, RoleGrant.resource, RoleGrant.action)
        .execution_options(populate_existing=True)
    ).all()
    return _group_grants(rows)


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
        .order_by(RoleGrant.role_id, RoleGrant.resource, RoleGrant.action)
        .execution_options(populate_existing=True)
    ).all()
    return _group_grants(rows)


def lock_workspace_access(
    session: Session, workspace_id: UUID, actor: Actor
) -> tuple[Workspace, tuple[RoleGrant, ...]]:
    """Lock a workspace, then reload its current state and the caller's grants.

    Mutations call this before reading or locking project, membership,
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
    status, is_godmode = session.execute(
        select(AppUser.status, AppUser.is_godmode).where(AppUser.id == actor.id)
    ).one()
    if status != "active":
        raise AppError(ErrorCode.UNAUTHENTICATED)
    if actor.is_godmode and not is_godmode:
        raise AppError(ErrorCode.NOT_FOUND)
    if actor.is_godmode:
        return workspace, ()
    grants = workspace_grants(session, actor.id, [workspace_id]).get(workspace_id)
    if grants is None:
        raise AppError(ErrorCode.NOT_FOUND)
    return workspace, grants


def caller_project_grants(
    session: Session, actor: Actor, project: Project
) -> tuple[RoleGrant, ...]:
    """The caller's effective grants in the project; none means it is not visible."""
    grants = (
        ()
        if actor.is_godmode
        else project_grants(session, actor.id, [project.id]).get(project.id)
    )
    if grants is None:
        raise AppError(ErrorCode.NOT_FOUND)
    return grants


def visible_project(
    session: Session, actor: Actor, workspace: Workspace, key: str
) -> Project:
    project = session.scalars(
        select(Project)
        .where(
            Project.workspace_id == workspace.id,
            Project.key == key,
            visible_projects(actor, workspace.id),
        )
        .execution_options(populate_existing=True)
    ).one_or_none()
    if project is None:
        raise AppError(ErrorCode.NOT_FOUND)
    return project


def require_permission(
    grants: Iterable[RoleGrant],
    actor: Actor,
    *,
    resource: str,
    action: str,
    read_resource: str,
    read_action: str = "read",
    read_required: bool = True,
) -> None:
    if actor.is_godmode:
        return
    can_read = policy.is_allowed(grants, read_resource, read_action)
    if read_required and not can_read:
        raise AppError(ErrorCode.NOT_FOUND)
    if not policy.is_allowed(grants, resource, action):
        raise AppError(ErrorCode.FORBIDDEN if can_read else ErrorCode.NOT_FOUND)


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


def _group_grants(rows) -> dict[UUID, tuple[RoleGrant, ...]]:
    grouped: dict[UUID, list[RoleGrant]] = {}
    for row in rows:
        key = row[0]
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
        .order_by(RoleGrant.role_id, RoleGrant.resource, RoleGrant.action)
    ).all()
    return _group_grants(rows)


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
        .order_by(RoleGrant.role_id, RoleGrant.resource, RoleGrant.action)
    ).all()
    grouped: dict[tuple[UUID, UUID], list[RoleGrant]] = {}
    for user_id, project_id, grant in rows:
        key = (user_id, project_id)
        grouped.setdefault(key, [])
        if grant is not None:
            grouped[key].append(grant)
    return {key: tuple(grants) for key, grants in grouped.items()}


def assignable_user_ids(session: Session, project: Project) -> set[UUID]:
    """Users who can take work in the project (spec 3.5): active, a workspace
    member, and an effective role (override first) with project:read."""
    user_ids = list(
        session.scalars(
            select(WorkspaceMembership.user_id)
            .join(AppUser, AppUser.id == WorkspaceMembership.user_id)
            .where(
                WorkspaceMembership.workspace_id == project.workspace_id,
                AppUser.status == "active",
            )
        )
    )
    workspace_roles = _grants_for_users(session, user_ids, project.workspace_id)
    overrides = _override_grants(session, user_ids, project.workspace_id)
    return {
        user_id
        for user_id in user_ids
        if policy.is_allowed(
            overrides.get((user_id, project.id), workspace_roles.get(user_id, ())),
            "project",
            "read",
        )
    }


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
    """Roles the caller may assign at that scope."""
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
        select(Role).where(Role.workspace_id == workspace.id).order_by(Role.id.desc())
    ).all()
    grants = role_grants(session, [role.id for role in roles])
    return [
        role
        for role in roles
        if policy.role_is_assignable(
            grants.get(role.id, ()), actor_grants, godmode=actor.is_godmode
        )
    ]


def workspace_by_slug(session: Session, workspace_slug: str) -> Workspace:
    workspace = session.scalars(
        select(Workspace)
        .where(Workspace.slug == workspace_slug)
        .execution_options(populate_existing=True)
    ).one_or_none()
    if workspace is None:
        raise AppError(ErrorCode.NOT_FOUND)
    return workspace


def _lock_role_workspace(
    session: Session, actor: Actor, workspace_slug: str
) -> Workspace:
    candidate = workspace_by_slug(session, workspace_slug)
    workspace, _ = lock_workspace_access(session, candidate.id, actor)
    if not actor.is_godmode:
        raise AppError(ErrorCode.NOT_FOUND)
    if workspace.archived_at is not None:
        raise AppError(ErrorCode.ARCHIVED)
    return workspace


def _role_for_update(session: Session, workspace_id: UUID, role_id: UUID) -> Role:
    role = session.scalars(
        select(Role)
        .where(Role.id == role_id, Role.workspace_id == workspace_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one_or_none()
    if role is None:
        raise AppError(ErrorCode.NOT_FOUND)
    return role


def _constraint_name(exc: IntegrityError) -> str | None:
    return getattr(getattr(exc.orig, "diag", None), "constraint_name", None)


def _flush_role(session: Session) -> None:
    try:
        session.flush()
    except IntegrityError as exc:
        if _constraint_name(exc) == "ux_role_workspace_lower_name":
            raise AppError(ErrorCode.ROLE_NAME_TAKEN) from exc
        raise


def _role_counts(
    session: Session, role_ids: Sequence[UUID]
) -> tuple[dict[UUID, int], dict[UUID, int]]:
    if not role_ids:
        return {}, {}
    member_counts = dict(
        session.execute(
            select(WorkspaceMembership.role_id, func.count())
            .where(WorkspaceMembership.role_id.in_(role_ids))
            .group_by(WorkspaceMembership.role_id)
        ).all()
    )
    override_counts = dict(
        session.execute(
            select(ProjectMembership.role_id, func.count())
            .where(ProjectMembership.role_id.in_(role_ids))
            .group_by(ProjectMembership.role_id)
        ).all()
    )
    return member_counts, override_counts


def _role_reads(
    session: Session,
    actor: Actor,
    workspace: Workspace,
    roles: Sequence[Role],
) -> list[RoleRead]:
    if not roles:
        return []
    grants_by_role = role_grants(session, [role.id for role in roles])
    member_counts, override_counts = _role_counts(session, [role.id for role in roles])
    can = can_for_roles(actor, workspace)
    return [
        RoleRead(
            id=role.id,
            name=role.name,
            description=role.description,
            grants=[
                RoleGrantRead(
                    resource=grant.resource,
                    action=grant.action,
                    scope=grant.scope,
                    field_groups=list(grant.field_groups or ()),
                )
                for grant in grants_by_role.get(role.id, ())
            ],
            workspace_member_count=member_counts.get(role.id, 0),
            override_count=override_counts.get(role.id, 0),
            is_member_admin=policy.is_member_admin(grants_by_role.get(role.id, ())),
            can=can,
            created_at=role.created_at,
            updated_at=role.updated_at,
        )
        for role in roles
    ]


def list_roles(
    session: Session,
    actor: Actor,
    workspace_slug: str,
    pagination: CursorParams,
) -> RoleList:
    workspace = workspace_by_slug(session, workspace_slug)
    statement = select(Role).where(Role.workspace_id == workspace.id)
    if pagination.cursor:
        statement = statement.where(Role.id < parse_cursor_id(pagination.cursor))
    rows = list(
        session.scalars(
            statement.order_by(Role.id.desc()).limit(pagination.limit + 1)
        ).all()
    )
    has_more = len(rows) > pagination.limit
    roles = rows[: pagination.limit]
    return RoleList(
        items=_role_reads(session, actor, workspace, roles),
        next_cursor=str(roles[-1].id) if has_more else None,
    )


def create_role(
    session: Session, actor: Actor, workspace_slug: str, payload: RoleCreate
) -> RoleRead:
    workspace = _lock_role_workspace(session, actor, workspace_slug)
    role = Role(
        workspace_id=workspace.id,
        name=payload.name,
        description=payload.description,
    )
    session.add(role)
    _flush_role(session)
    audit.record(
        session,
        "role",
        role.id,
        "create",
        None,
        {"name": role.name, "description": role.description},
        workspace_id=workspace.id,
    )
    return _role_reads(session, actor, workspace, [role])[0]


def update_role(
    session: Session,
    actor: Actor,
    workspace_slug: str,
    role_id: UUID,
    payload: RoleUpdate,
) -> RoleRead:
    workspace = _lock_role_workspace(session, actor, workspace_slug)
    role = _role_for_update(session, workspace.id, role_id)
    before: dict[str, str | None] = {}
    after: dict[str, str | None] = {}
    for field in payload.model_fields_set:
        new_value = getattr(payload, field)
        old_value = getattr(role, field)
        if old_value != new_value:
            before[field] = old_value
            after[field] = new_value
            setattr(role, field, new_value)
    if after:
        role.updated_at = utcnow()
        _flush_role(session)
        audit.record(
            session,
            "role",
            role.id,
            "update",
            before,
            after,
            workspace_id=workspace.id,
        )
    return _role_reads(session, actor, workspace, [role])[0]


def _role_grant_values(
    resource: str, action: str, scope: str, field_groups: Sequence[str]
) -> dict[str, str | list[str]]:
    return {
        "resource": resource,
        "action": action,
        "scope": scope,
        "field_groups": list(field_groups),
    }


def delete_role(
    session: Session,
    actor: Actor,
    workspace_slug: str,
    role_id: UUID,
) -> None:
    workspace = _lock_role_workspace(session, actor, workspace_slug)
    role = _role_for_update(session, workspace.id, role_id)
    if (
        session.scalar(
            select(WorkspaceMembership.user_id)
            .where(WorkspaceMembership.role_id == role.id)
            .limit(1)
        )
        is not None
        or session.scalar(
            select(ProjectMembership.user_id)
            .where(ProjectMembership.role_id == role.id)
            .limit(1)
        )
        is not None
    ):
        raise AppError(ErrorCode.ROLE_IN_USE)

    grants = role_grants(session, [role.id]).get(role.id, ())
    for grant in grants:
        audit.record(
            session,
            "role_grant",
            f"{role.id}:{grant.resource}:{grant.action}",
            "delete",
            _role_grant_values(
                grant.resource,
                grant.action,
                grant.scope,
                grant.field_groups or (),
            ),
            None,
            workspace_id=workspace.id,
        )
    audit.record(
        session,
        "role",
        role.id,
        "delete",
        {"name": role.name, "description": role.description},
        None,
        workspace_id=workspace.id,
    )
    session.delete(role)
    try:
        session.flush()
    except IntegrityError as exc:
        if _constraint_name(exc) in {
            "fk_workspace_membership_role",
            "fk_project_membership_role",
        }:
            raise AppError(ErrorCode.ROLE_IN_USE) from exc
        raise


def _validated_role_grants(
    session: Session, grants: Sequence[RoleGrantInput]
) -> dict[tuple[str, str], tuple[str, list[str]]]:
    catalog = {
        (entry.resource, entry.action): entry
        for entry in session.scalars(select(PermissionCatalog)).all()
    }
    validated: dict[tuple[str, str], tuple[str, list[str]]] = {}
    for grant in grants:
        pair = (grant.resource, grant.action)
        entry = catalog.get(pair)
        if (
            pair in validated
            or entry is None
            or grant.scope not in entry.scopes
            or (grant.field_groups and not entry.has_field_groups)
        ):
            raise AppError(ErrorCode.GRANT_INVALID)
        field_groups = sorted(set(grant.field_groups))
        if set(field_groups) == policy.FIELD_GROUPS:
            field_groups = []
        validated[pair] = (grant.scope, field_groups)
    return validated


def replace_role_grants(
    session: Session,
    actor: Actor,
    workspace_slug: str,
    role_id: UUID,
    payload: RoleGrantsUpdate,
) -> RoleRead:
    workspace = _lock_role_workspace(session, actor, workspace_slug)
    role = _role_for_update(session, workspace.id, role_id)
    incoming = _validated_role_grants(session, payload.grants)
    existing = {
        (grant.resource, grant.action): grant
        for grant in role_grants(session, [role.id]).get(role.id, ())
    }
    changed = False
    for resource, action in sorted(set(existing) | set(incoming)):
        old_grant = existing.get((resource, action))
        new_value = incoming.get((resource, action))
        if old_grant is None:
            scope, field_groups = incoming[(resource, action)]
            new_grant = RoleGrant(
                role_id=role.id,
                resource=resource,
                action=action,
                scope=scope,
                field_groups=field_groups,
            )
            session.add(new_grant)
            audit.record(
                session,
                "role_grant",
                f"{role.id}:{resource}:{action}",
                "create",
                None,
                _role_grant_values(resource, action, scope, field_groups),
                workspace_id=workspace.id,
            )
            changed = True
        elif new_value is None:
            audit.record(
                session,
                "role_grant",
                f"{role.id}:{resource}:{action}",
                "delete",
                _role_grant_values(
                    resource,
                    action,
                    old_grant.scope,
                    old_grant.field_groups or (),
                ),
                None,
                workspace_id=workspace.id,
            )
            session.delete(old_grant)
            changed = True
        else:
            scope, field_groups = new_value
            if old_grant.scope != scope or list(old_grant.field_groups) != field_groups:
                before = _role_grant_values(
                    resource,
                    action,
                    old_grant.scope,
                    old_grant.field_groups or (),
                )
                old_grant.scope = scope
                old_grant.field_groups = field_groups
                audit.record(
                    session,
                    "role_grant",
                    f"{role.id}:{resource}:{action}",
                    "update",
                    before,
                    _role_grant_values(resource, action, scope, field_groups),
                    workspace_id=workspace.id,
                )
                changed = True
    if changed:
        role.updated_at = utcnow()
        session.flush()
    return _role_reads(session, actor, workspace, [role])[0]


def clone_role(
    session: Session,
    actor: Actor,
    workspace_slug: str,
    role_id: UUID,
    payload: RoleClone,
) -> RoleRead:
    workspace = _lock_role_workspace(session, actor, workspace_slug)
    source = _role_for_update(session, workspace.id, role_id)
    if payload.name is None:
        suffix = " (bản sao)"
        name = f"{source.name[: 80 - len(suffix)]}{suffix}"
    else:
        name = payload.name
    role = Role(
        workspace_id=workspace.id,
        name=name,
        description=source.description,
    )
    session.add(role)
    _flush_role(session)
    grants = role_grants(session, [source.id]).get(source.id, ())
    for grant in grants:
        copied = RoleGrant(
            role_id=role.id,
            resource=grant.resource,
            action=grant.action,
            scope=grant.scope,
            field_groups=list(grant.field_groups or ()),
        )
        session.add(copied)
        audit.record(
            session,
            "role_grant",
            f"{role.id}:{grant.resource}:{grant.action}",
            "create",
            None,
            _role_grant_values(
                grant.resource,
                grant.action,
                grant.scope,
                grant.field_groups or (),
            ),
            workspace_id=workspace.id,
        )
    audit.record(
        session,
        "role",
        role.id,
        "create",
        None,
        {"name": role.name, "description": role.description},
        workspace_id=workspace.id,
    )
    session.flush()
    return _role_reads(session, actor, workspace, [role])[0]


def list_assignable_roles(
    session: Session,
    actor: Actor,
    workspace_slug: str,
    pagination: CursorParams,
    *,
    project_key: str | None,
) -> AssignableRoleList:
    workspace = workspace_by_slug(session, workspace_slug)
    project = None
    if project_key is not None:
        if "\x00" in project_key:
            raise AppError(ErrorCode.NOT_FOUND)
        project = session.scalars(
            select(Project)
            .where(
                Project.workspace_id == workspace.id,
                Project.key == project_key,
                visible_projects(actor, workspace.id),
            )
            .execution_options(populate_existing=True)
        ).one_or_none()
        if project is None:
            raise AppError(ErrorCode.NOT_FOUND)

    roles = assignable_roles(session, actor, workspace, project=project)
    if pagination.cursor:
        cursor_id = parse_cursor_id(pagination.cursor)
        roles = [role for role in roles if role.id < cursor_id]
    has_more = len(roles) > pagination.limit
    items = roles[: pagination.limit]
    return AssignableRoleList(
        items=[
            AssignableRoleRead(id=role.id, name=role.name, description=role.description)
            for role in items
        ],
        next_cursor=str(items[-1].id) if has_more else None,
    )


def list_permission_catalog(
    session: Session, pagination: CursorParams
) -> PermissionCatalogList:
    statement = select(PermissionCatalog)
    if pagination.cursor:
        if "\x00" in pagination.cursor or ":" not in pagination.cursor:
            raise AppError(ErrorCode.BAD_REQUEST)
        resource, action = pagination.cursor.split(":", 1)
        if not resource or not action:
            raise AppError(ErrorCode.BAD_REQUEST)
        statement = statement.where(
            or_(
                PermissionCatalog.resource > resource,
                and_(
                    PermissionCatalog.resource == resource,
                    PermissionCatalog.action > action,
                ),
            )
        )
    rows = list(
        session.scalars(
            statement.order_by(
                PermissionCatalog.resource, PermissionCatalog.action
            ).limit(pagination.limit + 1)
        ).all()
    )
    has_more = len(rows) > pagination.limit
    items = rows[: pagination.limit]
    return PermissionCatalogList(
        items=[
            PermissionCatalogRead(
                resource=entry.resource,
                action=entry.action,
                scopes=list(entry.scopes),
                has_field_groups=entry.has_field_groups,
            )
            for entry in items
        ],
        next_cursor=(f"{items[-1].resource}:{items[-1].action}" if has_more else None),
    )
