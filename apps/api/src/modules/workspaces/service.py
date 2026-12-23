"""Workspace, project, and membership reads and mutations."""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core.errors import AppError, ErrorCode
from src.core.pagination import CursorParams
from src.core.time import utcnow
from src.modules.access import policy
from src.modules.access import service as access
from src.modules.access.deps import CurrentUser
from src.modules.access.filters import visible_projects, visible_workspaces
from src.modules.access.models import Role, RoleGrant
from src.modules.audit import service as audit
from src.modules.identity.models import AppUser
from src.modules.instance.service import smtp_is_configured
from src.modules.outbox import service as outbox
from src.modules.outbox.models import Outbox
from src.modules.workspaces.models import (
    Invitation,
    Project,
    ProjectMembership,
    Workspace,
    WorkspaceMembership,
)
from src.modules.workspaces.schemas import (
    MemberInvite,
    MemberInviteStatus,
    MemberList,
    MemberProjectRead,
    MemberRead,
    MemberUpdate,
    OverridePut,
    ProjectCreate,
    ProjectList,
    ProjectMemberList,
    ProjectMemberRead,
    ProjectRead,
    ProjectUpdate,
    WorkspaceCreate,
    WorkspaceList,
    WorkspaceRead,
    WorkspaceUpdate,
)

# Minimum gap between two sends of one invitation. The send time is the uuid7
# `Invitation.id`, which every send mints again, so no extra column is needed.
RESEND_COOLDOWN_MS = 60_000


def _cursor_id(cursor: str) -> UUID:
    try:
        return UUID(cursor)
    except ValueError as exc:
        raise AppError(ErrorCode.BAD_REQUEST) from exc


def _workspace_by_slug(session: Session, slug: str) -> Workspace:
    workspace = session.scalars(
        select(Workspace)
        .where(Workspace.slug == slug)
        .execution_options(populate_existing=True)
    ).one_or_none()
    if workspace is None:
        raise AppError(ErrorCode.NOT_FOUND)
    return workspace


def _workspace_read(
    session: Session, actor: CurrentUser, workspace: Workspace
) -> WorkspaceRead:
    can = access.can_for_workspaces(session, actor, [workspace])[workspace.id]
    return WorkspaceRead(
        id=workspace.id,
        name=workspace.name,
        slug=workspace.slug,
        archived_at=workspace.archived_at,
        can=can,
        created_at=workspace.created_at,
        updated_at=workspace.updated_at,
    )


def _project_read(
    session: Session,
    actor: CurrentUser,
    workspace: Workspace,
    project: Project,
) -> ProjectRead:
    can = access.can_for_projects(
        session,
        actor,
        [project],
        workspace_archived=workspace.archived_at is not None,
    )[project.id]
    return ProjectRead(
        id=project.id,
        workspace_id=project.workspace_id,
        key=project.key,
        name=project.name,
        description=project.description,
        start_date=project.start_date,
        target_date=project.target_date,
        archived_at=project.archived_at,
        can=can,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


def _visible_project(
    session: Session, actor: CurrentUser, workspace: Workspace, key: str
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


def _require_permission(
    grants: Iterable[RoleGrant],
    actor: CurrentUser,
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


def _constraint_name(exc: IntegrityError) -> str | None:
    return getattr(getattr(exc.orig, "diag", None), "constraint_name", None)


def _audit_value(value: date | str | None) -> str | None:
    return value.isoformat() if isinstance(value, date) else value


def list_workspaces(
    session: Session,
    actor: CurrentUser,
    pagination: CursorParams,
    *,
    include_archived: bool,
) -> WorkspaceList:
    statement = select(Workspace).where(visible_workspaces(actor))
    if not include_archived:
        statement = statement.where(Workspace.archived_at.is_(None))
    if pagination.cursor:
        statement = statement.where(Workspace.id < _cursor_id(pagination.cursor))

    rows = list(
        session.scalars(
            statement.order_by(Workspace.id.desc()).limit(pagination.limit + 1)
        ).all()
    )
    has_more = len(rows) > pagination.limit
    items = rows[: pagination.limit]
    can = access.can_for_workspaces(session, actor, items)
    return WorkspaceList(
        items=[
            WorkspaceRead(
                id=workspace.id,
                name=workspace.name,
                slug=workspace.slug,
                archived_at=workspace.archived_at,
                can=can[workspace.id],
                created_at=workspace.created_at,
                updated_at=workspace.updated_at,
            )
            for workspace in items
        ],
        next_cursor=str(items[-1].id) if has_more else None,
    )


def create_workspace(
    session: Session, actor: CurrentUser, payload: WorkspaceCreate
) -> WorkspaceRead:
    workspace = Workspace(name=payload.name, slug=payload.slug)
    session.add(workspace)
    try:
        session.flush()
    except IntegrityError as exc:
        if _constraint_name(exc) == "uq_workspace_slug":
            raise AppError(ErrorCode.SLUG_TAKEN) from exc
        raise

    audit.record(
        session,
        "workspace",
        workspace.id,
        "create",
        None,
        {"name": workspace.name, "slug": workspace.slug},
        workspace_id=workspace.id,
    )
    access.seed_workspace_roles(session, workspace.id)
    return _workspace_read(session, actor, workspace)


def get_workspace(
    session: Session, actor: CurrentUser, workspace_slug: str
) -> WorkspaceRead:
    workspace = session.scalars(
        select(Workspace)
        .where(
            Workspace.slug == workspace_slug,
            visible_workspaces(actor),
        )
        .execution_options(populate_existing=True)
    ).one_or_none()
    if workspace is None:
        raise AppError(ErrorCode.NOT_FOUND)
    can = access.can_for_workspaces(session, actor, [workspace])[workspace.id]
    if not can.read:
        raise AppError(ErrorCode.NOT_FOUND)
    return WorkspaceRead(
        id=workspace.id,
        name=workspace.name,
        slug=workspace.slug,
        archived_at=workspace.archived_at,
        can=can,
        created_at=workspace.created_at,
        updated_at=workspace.updated_at,
    )


def update_workspace(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    payload: WorkspaceUpdate,
) -> WorkspaceRead:
    candidate = _workspace_by_slug(session, workspace_slug)
    workspace, grants = access.lock_workspace_access(session, candidate.id, actor)
    _require_permission(
        grants,
        actor,
        resource="workspace",
        action="update",
        read_resource="workspace",
    )
    if workspace.archived_at is not None:
        raise AppError(ErrorCode.ARCHIVED)

    before = {"name": workspace.name}
    after = {"name": payload.name}
    if before != after:
        workspace.name = payload.name
        workspace.updated_at = utcnow()
        audit.record(
            session,
            "workspace",
            workspace.id,
            "update",
            before,
            after,
            workspace_id=workspace.id,
        )
    return _workspace_read(session, actor, workspace)


def _set_archive_state(
    session: Session,
    resource_type: str,
    resource: Workspace | Project,
    *,
    archived: bool,
    workspace_id: UUID,
    project_id: UUID | None = None,
) -> None:
    if archived and resource.archived_at is not None:
        raise AppError(ErrorCode.ARCHIVED)
    if not archived and resource.archived_at is None:
        return
    before = {"archived_at": _audit_value(resource.archived_at)}
    now = utcnow()
    resource.archived_at = now if archived else None
    resource.updated_at = now
    audit.record(
        session,
        resource_type,
        resource.id,
        "archive" if archived else "unarchive",
        before,
        {"archived_at": _audit_value(resource.archived_at)},
        workspace_id=workspace_id,
        project_id=project_id,
    )


def archive_workspace(
    session: Session, actor: CurrentUser, workspace_slug: str
) -> WorkspaceRead:
    candidate = _workspace_by_slug(session, workspace_slug)
    workspace, grants = access.lock_workspace_access(session, candidate.id, actor)
    _require_permission(
        grants,
        actor,
        resource="workspace",
        action="archive",
        read_resource="workspace",
    )
    _set_archive_state(
        session,
        "workspace",
        workspace,
        archived=True,
        workspace_id=workspace.id,
    )
    return _workspace_read(session, actor, workspace)


def unarchive_workspace(
    session: Session, actor: CurrentUser, workspace_slug: str
) -> WorkspaceRead:
    candidate = _workspace_by_slug(session, workspace_slug)
    workspace, grants = access.lock_workspace_access(session, candidate.id, actor)
    _require_permission(
        grants,
        actor,
        resource="workspace",
        action="archive",
        read_resource="workspace",
    )
    _set_archive_state(
        session,
        "workspace",
        workspace,
        archived=False,
        workspace_id=workspace.id,
    )
    return _workspace_read(session, actor, workspace)


def list_projects(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    pagination: CursorParams,
    *,
    include_archived: bool,
) -> ProjectList:
    workspace = _workspace_by_slug(session, workspace_slug)
    statement = select(Project).where(
        Project.workspace_id == workspace.id,
        visible_projects(actor, workspace.id),
    )
    if not include_archived:
        statement = statement.where(Project.archived_at.is_(None))
    if pagination.cursor:
        statement = statement.where(Project.id < _cursor_id(pagination.cursor))
    rows = list(
        session.scalars(
            statement.order_by(Project.id.desc()).limit(pagination.limit + 1)
        ).all()
    )
    has_more = len(rows) > pagination.limit
    items = rows[: pagination.limit]
    can = access.can_for_projects(
        session,
        actor,
        items,
        workspace_archived=workspace.archived_at is not None,
    )
    return ProjectList(
        items=[
            ProjectRead(
                id=project.id,
                workspace_id=project.workspace_id,
                key=project.key,
                name=project.name,
                description=project.description,
                start_date=project.start_date,
                target_date=project.target_date,
                archived_at=project.archived_at,
                can=can[project.id],
                created_at=project.created_at,
                updated_at=project.updated_at,
            )
            for project in items
        ],
        next_cursor=str(items[-1].id) if has_more else None,
    )


def create_project(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    payload: ProjectCreate,
) -> ProjectRead:
    candidate = _workspace_by_slug(session, workspace_slug)
    workspace, grants = access.lock_workspace_access(session, candidate.id, actor)
    _require_permission(
        grants,
        actor,
        resource="project",
        action="create",
        read_resource="workspace",
        read_required=False,
    )
    if workspace.archived_at is not None:
        raise AppError(ErrorCode.ARCHIVED)

    project = Project(
        workspace_id=workspace.id,
        key=payload.key,
        name=payload.name,
        description=payload.description,
        start_date=payload.start_date,
        target_date=payload.target_date,
    )
    session.add(project)
    try:
        session.flush()
    except IntegrityError as exc:
        if _constraint_name(exc) == "uq_project_workspace_key":
            raise AppError(ErrorCode.PROJECT_KEY_TAKEN) from exc
        raise
    audit.record(
        session,
        "project",
        project.id,
        "create",
        None,
        {
            "key": project.key,
            "name": project.name,
            "description": project.description,
            "start_date": _audit_value(project.start_date),
            "target_date": _audit_value(project.target_date),
        },
        workspace_id=workspace.id,
        project_id=project.id,
    )
    return _project_read(session, actor, workspace, project)


def get_project(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
) -> ProjectRead:
    workspace = _workspace_by_slug(session, workspace_slug)
    project = _visible_project(session, actor, workspace, project_key)
    return _project_read(session, actor, workspace, project)


def update_project(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
    payload: ProjectUpdate,
) -> ProjectRead:
    candidate = _workspace_by_slug(session, workspace_slug)
    workspace, _ = access.lock_workspace_access(session, candidate.id, actor)
    project = _visible_project(session, actor, workspace, project_key)
    grants = (
        ()
        if actor.is_godmode
        else access.project_grants(session, actor.id, [project.id]).get(project.id)
    )
    if grants is None:
        raise AppError(ErrorCode.NOT_FOUND)
    _require_permission(
        grants,
        actor,
        resource="project",
        action="update",
        read_resource="project",
    )
    if workspace.archived_at is not None or project.archived_at is not None:
        raise AppError(ErrorCode.ARCHIVED)

    before = {}
    after = {}
    for field in payload.model_fields_set:
        old_value = getattr(project, field)
        new_value = getattr(payload, field)
        if old_value != new_value:
            setattr(project, field, new_value)
            before[field] = _audit_value(old_value)
            after[field] = _audit_value(new_value)
    if after:
        project.updated_at = utcnow()
        audit.record(
            session,
            "project",
            project.id,
            "update",
            before,
            after,
            workspace_id=workspace.id,
            project_id=project.id,
        )
    return _project_read(session, actor, workspace, project)


def archive_project(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
) -> ProjectRead:
    candidate = _workspace_by_slug(session, workspace_slug)
    workspace, _ = access.lock_workspace_access(session, candidate.id, actor)
    project = _visible_project(session, actor, workspace, project_key)
    grants = (
        ()
        if actor.is_godmode
        else access.project_grants(session, actor.id, [project.id]).get(project.id)
    )
    if grants is None:
        raise AppError(ErrorCode.NOT_FOUND)
    _require_permission(
        grants,
        actor,
        resource="project",
        action="delete",
        read_resource="project",
    )
    if workspace.archived_at is not None:
        raise AppError(ErrorCode.ARCHIVED)
    _set_archive_state(
        session,
        "project",
        project,
        archived=True,
        workspace_id=workspace.id,
        project_id=project.id,
    )
    return _project_read(session, actor, workspace, project)


def unarchive_project(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
) -> ProjectRead:
    candidate = _workspace_by_slug(session, workspace_slug)
    workspace, _ = access.lock_workspace_access(session, candidate.id, actor)
    project = _visible_project(session, actor, workspace, project_key)
    grants = (
        ()
        if actor.is_godmode
        else access.project_grants(session, actor.id, [project.id]).get(project.id)
    )
    if grants is None:
        raise AppError(ErrorCode.NOT_FOUND)
    _require_permission(
        grants,
        actor,
        resource="project",
        action="delete",
        read_resource="project",
    )
    _set_archive_state(
        session,
        "project",
        project,
        archived=False,
        workspace_id=workspace.id,
        project_id=project.id,
    )
    return _project_read(session, actor, workspace, project)


@dataclass(frozen=True)
class _Member:
    membership: WorkspaceMembership
    user: AppUser

    @property
    def user_id(self) -> UUID:
        return self.user.id

    @property
    def status(self) -> str:
        return self.user.status


def _member_query(workspace_id: UUID):
    return (
        select(WorkspaceMembership, AppUser)
        .join(AppUser, AppUser.id == WorkspaceMembership.user_id)
        .where(WorkspaceMembership.workspace_id == workspace_id)
        .execution_options(populate_existing=True)
    )


def _member_by_id(session: Session, workspace_id: UUID, user_id: UUID) -> _Member:
    row = session.execute(
        _member_query(workspace_id).where(WorkspaceMembership.user_id == user_id)
    ).one_or_none()
    if row is None:
        raise AppError(ErrorCode.NOT_FOUND)
    return _Member(*row)


def _role_by_id(
    session: Session, workspace_id: UUID, role_id: UUID | None
) -> Role | None:
    if role_id is None:
        return None
    role = session.scalars(
        select(Role)
        .where(Role.id == role_id, Role.workspace_id == workspace_id)
        .execution_options(populate_existing=True)
    ).one_or_none()
    if role is None:
        raise AppError(ErrorCode.NOT_FOUND)
    return role


def _check_change(
    actor: CurrentUser,
    target_id: UUID,
    workspace_grants: Iterable[RoleGrant],
    *,
    workspace_change: policy.RoleChange | None = None,
    project_changes: Iterable[tuple[Iterable[RoleGrant], policy.RoleChange]] = (),
) -> None:
    if not actor.is_godmode and actor.id == target_id:
        raise AppError(ErrorCode.SELF_MODIFY_FORBIDDEN)
    if not policy.can_change_member(
        is_self=actor.id == target_id,
        workspace_grants=workspace_grants,
        workspace_change=workspace_change,
        project_changes=project_changes,
        godmode=actor.is_godmode,
    ):
        raise AppError(ErrorCode.ESCALATION_FORBIDDEN)


def _member_reads(
    session: Session, actor: CurrentUser, workspace: Workspace, members: list[_Member]
) -> list[MemberRead]:
    if not members:
        return []
    user_ids = [member.user_id for member in members]
    projects = list(
        session.scalars(
            select(Project)
            .where(
                Project.workspace_id == workspace.id,
                Project.archived_at.is_(None),
                visible_projects(actor, workspace.id),
            )
            .order_by(Project.key)
        ).all()
    )
    overrides = {
        (override.user_id, override.project_id): override
        for override in session.scalars(
            select(ProjectMembership).where(
                ProjectMembership.workspace_id == workspace.id,
                ProjectMembership.user_id.in_(user_ids),
                ProjectMembership.project_id.in_([project.id for project in projects]),
            )
        ).all()
    }
    role_ids = {
        member.membership.role_id
        for member in members
        if member.membership.role_id is not None
    }
    role_ids.update(override.role_id for override in overrides.values())
    roles = {
        role.id: role
        for role in session.scalars(select(Role).where(Role.id.in_(role_ids))).all()
    }
    role_grants = access.role_grants(session, role_ids)
    actor_projects = (
        {}
        if actor.is_godmode
        else access.project_grants(
            session, actor.id, [project.id for project in projects]
        )
    )
    actor_workspace = (
        ()
        if actor.is_godmode
        else access.workspace_grants(session, actor.id, [workspace.id]).get(
            workspace.id, ()
        )
    )
    invitations = {}
    if actor.is_godmode or policy.is_allowed(actor_workspace, "member", "create"):
        invitations = {
            invitation.user_id: invitation
            for invitation in session.scalars(
                select(Invitation).where(
                    Invitation.workspace_id == workspace.id,
                    Invitation.user_id.in_(user_ids),
                    Invitation.used_at.is_(None),
                )
            ).all()
        }
    jobs = {}
    if invitations:
        invitation_ids = [str(invitation.id) for invitation in invitations.values()]
        jobs = {
            job.payload["invitation_id"]: job
            for job in session.scalars(
                select(Outbox).where(
                    Outbox.kind == "invite",
                    Outbox.payload["invitation_id"].astext.in_(invitation_ids),
                )
            ).all()
        }
    can = access.can_for_members(session, actor, workspace, members)
    if any(item.resend_invite for item in can.values()) and not smtp_is_configured(
        session
    ):
        for item in can.values():
            item.resend_invite = False
    result = []
    for member in members:
        invite = None
        invitation = invitations.get(member.user_id)
        if member.status == "invited" and invitation is not None:
            job = jobs.get(str(invitation.id))
            status = None
            if job is not None and job.status == "pending":
                status = "sending"
            elif job is not None and job.status == "failed":
                status = "failed"
            elif invitation.token_hash is not None:
                status = "sent"
            if status is not None:
                invite = MemberInviteStatus(
                    status=status,
                    sent_at=invitation.expires_at - timedelta(days=7)
                    if invitation.expires_at
                    else None,
                    expires_at=invitation.expires_at,
                )
        workspace_role = roles.get(member.membership.role_id)
        workspace_role_grants = role_grants.get(member.membership.role_id, ())
        project_rows = []
        for project in projects:
            override = overrides.get((member.user_id, project.id))
            role = roles.get(override.role_id) if override else workspace_role
            effective = role_grants.get(role.id, ()) if role else ()
            has_access = policy.is_allowed(effective, "project", "read")
            project_can = policy.project_member_can(
                actor_project_grants=actor_projects.get(project.id, ()),
                member_effective_grants=effective,
                member_workspace_grants=workspace_role_grants,
                member_override_grants=effective if override else None,
                is_self=member.user_id == actor.id,
                workspace_archived=workspace.archived_at is not None,
                godmode=actor.is_godmode,
            )
            if (
                not actor.is_godmode
                and not policy.is_allowed(actor_workspace, "member", "read")
                and override is None
                and not has_access
            ):
                project_can.update = False
            project_rows.append(
                MemberProjectRead(
                    project_key=project.key,
                    project_name=project.name,
                    role_id=role.id if role else None,
                    role_name=role.name if role else None,
                    is_override=override is not None,
                    has_access=has_access,
                    can=project_can,
                )
            )
        result.append(
            MemberRead(
                user_id=member.user_id,
                email=member.user.email,
                name=member.user.name,
                status=member.user.status,
                role_id=workspace_role.id if workspace_role else None,
                role_name=workspace_role.name if workspace_role else None,
                invite=invite,
                projects=project_rows,
                can=can[member.user_id],
            )
        )
    return result


def _lock_user_by_email(session: Session, email: str) -> AppUser | None:
    return session.scalar(
        select(AppUser)
        .where(AppUser.email == email)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    )


def _enqueue_invitation(session: Session, invitation: Invitation) -> None:
    outbox.enqueue(
        session,
        "invite",
        {"invitation_id": str(invitation.id), "user_id": str(invitation.user_id)},
    )


def invite_member(
    session: Session, actor: CurrentUser, workspace_slug: str, payload: MemberInvite
) -> MemberRead:
    email = payload.email
    user = _lock_user_by_email(session, email)
    candidate = _workspace_by_slug(session, workspace_slug)
    workspace, grants = access.lock_workspace_access(session, candidate.id, actor)
    _require_permission(
        grants,
        actor,
        resource="member",
        action="create",
        read_resource="member",
        read_required=False,
    )
    if workspace.archived_at is not None:
        raise AppError(ErrorCode.ARCHIVED)
    if user is not None and session.get(WorkspaceMembership, (user.id, workspace.id)):
        raise AppError(ErrorCode.ALREADY_MEMBER)

    role = _role_by_id(session, workspace.id, payload.role_id)
    projects = []
    seen = set()
    for override in payload.overrides:
        if override.project_key in seen:
            raise AppError(ErrorCode.BAD_REQUEST)
        seen.add(override.project_key)
        project = _visible_project(session, actor, workspace, override.project_key)
        if project.archived_at is not None:
            raise AppError(ErrorCode.ARCHIVED)
        project_role = _role_by_id(session, workspace.id, override.role_id)
        project_grants = (
            ()
            if actor.is_godmode
            else access.project_grants(session, actor.id, [project.id]).get(
                project.id, ()
            )
        )
        _require_permission(
            project_grants,
            actor,
            resource="member",
            action="update",
            read_resource="member",
            read_required=False,
        )
        projects.append((project, project_role, project_grants))

    role_ids = [r.id for r in [role, *(item[1] for item in projects)] if r]
    by_role = access.role_grants(session, role_ids)
    target_id = user.id if user is not None else uuid.uuid7()
    _check_change(
        actor,
        target_id,
        grants,
        workspace_change=policy.RoleChange(after=by_role.get(payload.role_id, ())),
        project_changes=[
            (
                project_grants,
                policy.RoleChange(
                    after=by_role.get(project_role.id, ()),
                ),
            )
            for _, project_role, project_grants in projects
        ],
    )
    needs_email = user is None or user.status == "invited"
    if needs_email and not smtp_is_configured(session):
        raise AppError(ErrorCode.SMTP_NOT_CONFIGURED)
    actor_user = session.get(AppUser, actor.id)
    assert actor_user is not None
    locale = payload.locale or actor_user.locale
    if user is None:
        user = AppUser(
            id=target_id, email=email, name=payload.name or "", locale=locale
        )
        session.add(user)
        try:
            session.flush()
        except IntegrityError as exc:
            if _constraint_name(exc) == "uq_app_user_email":
                raise AppError(ErrorCode.EMAIL_TAKEN) from exc
            raise
        audit.record(
            session,
            "user",
            user.id,
            "create",
            None,
            {"email": user.email, "name": user.name, "status": user.status},
        )
    membership = WorkspaceMembership(
        user_id=user.id, workspace_id=workspace.id, role_id=payload.role_id
    )
    session.add(membership)
    session.flush()
    audit.record(
        session,
        "workspace_membership",
        user.id,
        "invite" if needs_email else "create",
        None,
        {"role_id": str(payload.role_id) if payload.role_id else None},
        workspace_id=workspace.id,
    )
    for project, project_role, _ in projects:
        session.add(
            ProjectMembership(
                user_id=user.id,
                workspace_id=workspace.id,
                project_id=project.id,
                role_id=project_role.id,
            )
        )
        audit.record(
            session,
            "project_membership",
            user.id,
            "create",
            None,
            {"role_id": str(project_role.id)},
            workspace_id=workspace.id,
            project_id=project.id,
        )
    if needs_email:
        invitation = Invitation(
            user_id=user.id,
            workspace_id=workspace.id,
            invited_by_id=actor.id,
            locale=locale,
        )
        session.add(invitation)
        _enqueue_invitation(session, invitation)
    session.flush()
    return _member_reads(session, actor, workspace, [_Member(membership, user)])[0]


def resend_member_invite(
    session: Session, actor: CurrentUser, workspace_slug: str, user_id: UUID
) -> MemberRead:
    user = session.scalar(
        select(AppUser)
        .where(AppUser.id == user_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    )
    candidate = _workspace_by_slug(session, workspace_slug)
    workspace, grants = access.lock_workspace_access(session, candidate.id, actor)
    _require_permission(
        grants,
        actor,
        resource="member",
        action="create",
        read_resource="member",
        read_required=True,
    )
    if workspace.archived_at is not None:
        raise AppError(ErrorCode.ARCHIVED)
    member = _member_by_id(session, workspace.id, user_id)
    if user is None or user.status != "invited":
        raise AppError(ErrorCode.CONFLICT)
    if not smtp_is_configured(session):
        raise AppError(ErrorCode.SMTP_NOT_CONFIGURED)
    # The user row is only KEY SHARE locked, which does not serialise two resends;
    # this row lock makes the second request wait and then see the first send's id.
    invitation = session.scalars(
        select(Invitation)
        .where(Invitation.user_id == user_id, Invitation.workspace_id == workspace.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one_or_none()
    if (
        invitation is not None
        and int(utcnow().timestamp() * 1000) - invitation.id.time < RESEND_COOLDOWN_MS
    ):
        raise AppError(ErrorCode.RESEND_TOO_SOON)
    if invitation is None:
        actor_user = session.get(AppUser, actor.id)
        assert actor_user is not None
        invitation = Invitation(
            user_id=user_id,
            workspace_id=workspace.id,
            invited_by_id=actor.id,
            locale=actor_user.locale,
        )
        session.add(invitation)
    else:
        invitation.id = uuid.uuid7()
        invitation.invited_by_id = actor.id
        invitation.token_hash = None
        invitation.expires_at = None
        invitation.used_at = None
    _enqueue_invitation(session, invitation)
    audit.record(
        session,
        "workspace_membership",
        user_id,
        "invite_resend",
        None,
        None,
        workspace_id=workspace.id,
    )
    session.flush()
    return _member_reads(session, actor, workspace, [member])[0]


def list_members(
    session: Session, actor: CurrentUser, workspace_slug: str, pagination: CursorParams
) -> MemberList:
    workspace = _workspace_by_slug(session, workspace_slug)
    statement = _member_query(workspace.id)
    if pagination.cursor:
        statement = statement.where(
            WorkspaceMembership.user_id < _cursor_id(pagination.cursor)
        )
    rows = session.execute(
        statement.order_by(WorkspaceMembership.user_id.desc()).limit(
            pagination.limit + 1
        )
    ).all()
    members = [_Member(*row) for row in rows[: pagination.limit]]
    return MemberList(
        items=_member_reads(session, actor, workspace, members),
        next_cursor=str(members[-1].user_id) if len(rows) > pagination.limit else None,
    )


def update_member(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    user_id: UUID,
    payload: MemberUpdate,
) -> MemberRead:
    candidate = _workspace_by_slug(session, workspace_slug)
    workspace, grants = access.lock_workspace_access(session, candidate.id, actor)
    _require_permission(
        grants,
        actor,
        resource="member",
        action="update",
        read_resource="member",
        read_required=True,
    )
    if workspace.archived_at is not None:
        raise AppError(ErrorCode.ARCHIVED)
    member = _member_by_id(session, workspace.id, user_id)
    role = _role_by_id(session, workspace.id, payload.role_id)
    role_ids = {
        role_id for role_id in (member.membership.role_id, payload.role_id) if role_id
    }
    by_role = access.role_grants(session, role_ids)
    _check_change(
        actor,
        user_id,
        grants,
        workspace_change=policy.RoleChange(
            before=by_role.get(member.membership.role_id, ()),
            after=by_role.get(role.id, ()) if role else (),
        ),
    )
    previous = member.membership.role_id
    if previous != payload.role_id:
        member.membership.role_id = payload.role_id
        audit.record(
            session,
            "workspace_membership",
            user_id,
            "update",
            {"role_id": str(previous) if previous else None},
            {"role_id": str(payload.role_id) if payload.role_id else None},
            workspace_id=workspace.id,
        )
        session.flush()
    return _member_reads(session, actor, workspace, [member])[0]


def remove_member(
    session: Session, actor: CurrentUser, workspace_slug: str, user_id: UUID
) -> None:
    candidate = _workspace_by_slug(session, workspace_slug)
    workspace, grants = access.lock_workspace_access(session, candidate.id, actor)
    _require_permission(
        grants,
        actor,
        resource="member",
        action="delete",
        read_resource="member",
        read_required=True,
    )
    member = _member_by_id(session, workspace.id, user_id)
    overrides = list(
        session.scalars(
            select(ProjectMembership)
            .where(
                ProjectMembership.workspace_id == workspace.id,
                ProjectMembership.user_id == user_id,
            )
            .execution_options(populate_existing=True)
        ).all()
    )
    role_ids = {override.role_id for override in overrides}
    if member.membership.role_id is not None:
        role_ids.add(member.membership.role_id)
    by_role = access.role_grants(session, role_ids)
    actor_projects = (
        {}
        if actor.is_godmode
        else access.project_grants(
            session, actor.id, [override.project_id for override in overrides]
        )
    )
    _check_change(
        actor,
        user_id,
        grants,
        workspace_change=policy.RoleChange(
            before=by_role.get(member.membership.role_id, ()),
        ),
        project_changes=[
            (
                actor_projects.get(override.project_id, ()),
                policy.RoleChange(before=by_role.get(override.role_id, ())),
            )
            for override in overrides
        ],
    )
    for override in overrides:
        audit.record(
            session,
            "project_membership",
            user_id,
            "delete",
            {"role_id": str(override.role_id)},
            None,
            workspace_id=workspace.id,
            project_id=override.project_id,
        )
    audit.record(
        session,
        "workspace_membership",
        user_id,
        "delete",
        {
            "role_id": str(member.membership.role_id)
            if member.membership.role_id
            else None
        },
        None,
        workspace_id=workspace.id,
    )
    session.delete(member.membership)
    session.flush()


def _project_member_rows(session: Session, workspace: Workspace, project: Project):
    effective_role = func.coalesce(
        ProjectMembership.role_id, WorkspaceMembership.role_id
    )
    has_read = exists().where(
        RoleGrant.role_id == effective_role,
        RoleGrant.resource == "project",
        RoleGrant.action == "read",
        RoleGrant.scope == "all",
    )
    return (
        select(WorkspaceMembership, AppUser, ProjectMembership, Role)
        .join(AppUser, AppUser.id == WorkspaceMembership.user_id)
        .outerjoin(
            ProjectMembership,
            and_(
                ProjectMembership.user_id == WorkspaceMembership.user_id,
                ProjectMembership.project_id == project.id,
            ),
        )
        .join(Role, Role.id == effective_role)
        .where(
            WorkspaceMembership.workspace_id == workspace.id,
            or_(ProjectMembership.user_id.is_not(None), has_read),
        )
        .execution_options(populate_existing=True)
    )


def _project_member_reads(
    session: Session, actor: CurrentUser, workspace: Workspace, project: Project, rows
) -> list[ProjectMemberRead]:
    members = [_Member(membership, user) for membership, user, _, _ in rows]
    can = access.can_for_project_members(
        session,
        actor,
        project,
        members,
        workspace_archived=workspace.archived_at is not None,
    )
    return [
        ProjectMemberRead(
            user_id=user.id,
            email=user.email,
            name=user.name,
            status=user.status,
            project_key=project.key,
            role_id=role.id,
            role_name=role.name,
            is_override=override is not None,
            can=can[user.id],
        )
        for _, user, override, role in rows
    ]


def list_project_members(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
    pagination: CursorParams,
) -> ProjectMemberList:
    workspace = _workspace_by_slug(session, workspace_slug)
    project = _visible_project(session, actor, workspace, project_key)
    statement = _project_member_rows(session, workspace, project)
    if pagination.cursor:
        statement = statement.where(
            WorkspaceMembership.user_id < _cursor_id(pagination.cursor)
        )
    rows = session.execute(
        statement.order_by(WorkspaceMembership.user_id.desc()).limit(
            pagination.limit + 1
        )
    ).all()
    page = rows[: pagination.limit]
    return ProjectMemberList(
        items=_project_member_reads(session, actor, workspace, project, page),
        next_cursor=str(page[-1][1].id) if len(rows) > pagination.limit else None,
    )


def _locked_project_member_access(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
    action: str,
) -> tuple[Workspace, Project, tuple[RoleGrant, ...], tuple[RoleGrant, ...]]:
    candidate = _workspace_by_slug(session, workspace_slug)
    workspace, workspace_grants = access.lock_workspace_access(
        session, candidate.id, actor
    )
    project = _visible_project(session, actor, workspace, project_key)
    grants = (
        ()
        if actor.is_godmode
        else access.project_grants(session, actor.id, [project.id]).get(project.id, ())
    )
    _require_permission(
        grants,
        actor,
        resource="member",
        action=action,
        read_resource="member",
        read_required=True,
    )
    if workspace.archived_at is not None or project.archived_at is not None:
        raise AppError(ErrorCode.ARCHIVED)
    return workspace, project, workspace_grants, grants


def put_project_member(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
    user_id: UUID,
    payload: OverridePut,
) -> ProjectMemberRead:
    workspace, project, workspace_grants, project_grants = (
        _locked_project_member_access(
            session, actor, workspace_slug, project_key, "update"
        )
    )
    member = _member_by_id(session, workspace.id, user_id)
    override = session.get(
        ProjectMembership, (user_id, project.id), populate_existing=True
    )
    if not actor.is_godmode and not policy.is_allowed(
        workspace_grants, "member", "read"
    ):
        visible = session.execute(
            _project_member_rows(session, workspace, project).where(
                WorkspaceMembership.user_id == user_id
            )
        ).one_or_none()
        if visible is None:
            raise AppError(ErrorCode.NOT_FOUND)
    role = _role_by_id(session, workspace.id, payload.role_id)
    assert role is not None
    current_role_id = override.role_id if override else member.membership.role_id
    by_role = access.role_grants(
        session, [role_id for role_id in (current_role_id, role.id) if role_id]
    )
    _check_change(
        actor,
        user_id,
        workspace_grants,
        project_changes=[
            (
                project_grants,
                policy.RoleChange(
                    before=by_role.get(current_role_id, ()),
                    after=by_role.get(role.id, ()),
                ),
            )
        ],
    )
    previous = override.role_id if override else None
    if override is None:
        override = ProjectMembership(
            user_id=user_id,
            project_id=project.id,
            workspace_id=workspace.id,
            role_id=role.id,
        )
        session.add(override)
    elif override.role_id != role.id:
        override.role_id = role.id
    if previous != role.id:
        audit.record(
            session,
            "project_membership",
            user_id,
            "create" if previous is None else "update",
            {"role_id": str(previous)} if previous else None,
            {"role_id": str(role.id)},
            workspace_id=workspace.id,
            project_id=project.id,
        )
        session.flush()
    return _project_member_reads(
        session,
        actor,
        workspace,
        project,
        [(member.membership, member.user, override, role)],
    )[0]


def delete_project_member(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
    user_id: UUID,
) -> None:
    workspace, project, workspace_grants, project_grants = (
        _locked_project_member_access(
            session, actor, workspace_slug, project_key, "delete"
        )
    )
    member = _member_by_id(session, workspace.id, user_id)
    override = session.get(
        ProjectMembership, (user_id, project.id), populate_existing=True
    )
    if override is None:
        raise AppError(ErrorCode.NOT_FOUND)
    role_ids = [override.role_id]
    if member.membership.role_id is not None:
        role_ids.append(member.membership.role_id)
    by_role = access.role_grants(session, role_ids)
    _check_change(
        actor,
        user_id,
        workspace_grants,
        project_changes=[
            (
                project_grants,
                policy.RoleChange(
                    before=by_role.get(override.role_id, ()),
                    after=by_role.get(member.membership.role_id, ()),
                ),
            )
        ],
    )
    audit.record(
        session,
        "project_membership",
        user_id,
        "delete",
        {"role_id": str(override.role_id)},
        None,
        workspace_id=workspace.id,
        project_id=project.id,
    )
    session.delete(override)
    session.flush()
