"""Workspace and project reads and mutations."""

from collections.abc import Iterable
from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core.errors import AppError, ErrorCode
from src.core.pagination import CursorParams
from src.core.time import utcnow
from src.modules.access import policy
from src.modules.access import service as access
from src.modules.access.deps import CurrentUser
from src.modules.access.filters import visible_projects, visible_workspaces
from src.modules.access.models import RoleGrant
from src.modules.audit import service as audit
from src.modules.workspaces.models import Project, Workspace
from src.modules.workspaces.schemas import (
    ProjectCreate,
    ProjectList,
    ProjectRead,
    ProjectUpdate,
    WorkspaceCreate,
    WorkspaceList,
    WorkspaceRead,
    WorkspaceUpdate,
)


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
            before[field] = _audit_value(old_value)
            after[field] = _audit_value(new_value)
    if after:
        for field, value in after.items():
            setattr(project, field, value)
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
