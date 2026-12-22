from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from src.core.db import SessionDep
from src.core.errors import AppError, ErrorCode
from src.core.pagination import CursorDep
from src.core.schemas import ActorType
from src.modules.access.deps import CurrentUserDep, Godmode, WorkspaceMember
from src.modules.audit import service
from src.modules.audit.schemas import (
    AuditActorList,
    AuditFilters,
    AuditLogList,
    AuditResourceType,
)

router = APIRouter(prefix="/api/v1", tags=["audit"])

_CSV = {"content": {"text/csv": {}}}


def _csv_response(body: AsyncIterator[bytes], filename: str) -> StreamingResponse:
    return StreamingResponse(
        body,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


def workspace_audit_filters(
    actor_id: UUID | None = None,
    actor_type: ActorType | None = None,
    resource_type: AuditResourceType | None = None,
    project: str | None = None,
    occurred_from: datetime | None = None,
    occurred_to: datetime | None = None,
    request_id: str | None = None,
) -> AuditFilters:
    return AuditFilters(
        actor_id=actor_id,
        actor_type=actor_type,
        resource_type=resource_type,
        project=project,
        occurred_from=occurred_from,
        occurred_to=occurred_to,
        request_id=request_id,
    )


def instance_audit_filters(
    actor_id: UUID | None = None,
    actor_type: ActorType | None = None,
    resource_type: AuditResourceType | None = None,
    workspace: str | None = None,
    project: str | None = None,
    occurred_from: datetime | None = None,
    occurred_to: datetime | None = None,
    request_id: str | None = None,
    instance_only: bool = False,
) -> AuditFilters:
    # A project key is only unique inside one workspace, so the instance-wide
    # filter has to name the workspace first.
    if project is not None and workspace is None:
        raise AppError(
            ErrorCode.VALIDATION_FAILED,
            params={
                "errors": [
                    {
                        "loc": ["query", "project"],
                        "type": "value_error",
                    }
                ]
            },
        )
    return AuditFilters(
        actor_id=actor_id,
        actor_type=actor_type,
        resource_type=resource_type,
        workspace=workspace,
        project=project,
        occurred_from=occurred_from,
        occurred_to=occurred_to,
        request_id=request_id,
        instance_only=instance_only,
    )


WorkspaceFiltersDep = Annotated[AuditFilters, Depends(workspace_audit_filters)]
InstanceFiltersDep = Annotated[AuditFilters, Depends(instance_audit_filters)]


@router.get(
    "/workspaces/{workspace_slug}/audit-logs",
    response_model=AuditLogList,
    dependencies=[Depends(WorkspaceMember)],
)
def list_workspace_audit_logs(
    workspace_slug: str,
    pagination: CursorDep,
    filters: WorkspaceFiltersDep,
    actor: CurrentUserDep,
    session: SessionDep,
) -> AuditLogList:
    return service.list_workspace_audit_logs(
        session, actor, workspace_slug, pagination, filters
    )


@router.get(
    "/workspaces/{workspace_slug}/audit-logs.csv",
    response_class=StreamingResponse,
    responses={200: _CSV},
    dependencies=[Depends(WorkspaceMember)],
)
def export_workspace_audit_logs(
    workspace_slug: str,
    filters: WorkspaceFiltersDep,
    actor: CurrentUserDep,
    session: SessionDep,
) -> StreamingResponse:
    return _csv_response(
        service.workspace_audit_csv(session, actor, workspace_slug, filters),
        f"audit-{workspace_slug}.csv",
    )


@router.get("/audit-logs", response_model=AuditLogList, dependencies=[Depends(Godmode)])
def list_instance_audit_logs(
    pagination: CursorDep,
    filters: InstanceFiltersDep,
    actor: CurrentUserDep,
    session: SessionDep,
) -> AuditLogList:
    return service.list_instance_audit_logs(session, actor, pagination, filters)


@router.get(
    "/audit-logs.csv",
    response_class=StreamingResponse,
    responses={200: _CSV},
    dependencies=[Depends(Godmode)],
)
def export_instance_audit_logs(
    filters: InstanceFiltersDep,
    actor: CurrentUserDep,
    session: SessionDep,
) -> StreamingResponse:
    return _csv_response(
        service.instance_audit_csv(session, actor, filters), "audit-instance.csv"
    )


@router.get(
    "/workspaces/{workspace_slug}/audit-actors",
    response_model=AuditActorList,
    dependencies=[Depends(WorkspaceMember)],
)
def list_workspace_audit_actors(
    workspace_slug: str,
    pagination: CursorDep,
    actor: CurrentUserDep,
    session: SessionDep,
) -> AuditActorList:
    return service.list_workspace_audit_actors(
        session, actor, workspace_slug, pagination
    )


@router.get(
    "/audit-actors",
    response_model=AuditActorList,
    dependencies=[Depends(Godmode)],
)
def list_instance_audit_actors(
    pagination: CursorDep,
    actor: CurrentUserDep,
    session: SessionDep,
    workspace: str | None = None,
) -> AuditActorList:
    return service.list_instance_audit_actors(session, actor, pagination, workspace)
