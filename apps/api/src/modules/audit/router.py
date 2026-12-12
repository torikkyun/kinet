from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from src.core.errors import AppError, ErrorCode
from src.core.pagination import CursorDep
from src.modules.access.deps import Godmode, WorkspaceMember
from src.modules.audit.schemas import AuditFilters, AuditLogList

router = APIRouter(prefix="/api/v1", tags=["audit"])

_CSV = {"content": {"text/csv": {}}}


def audit_filters(
    actor_id: UUID | None = None,
    resource_type: str | None = None,
    project: str | None = None,
    occurred_from: datetime | None = None,
    occurred_to: datetime | None = None,
    request_id: str | None = None,
    include_instance: bool = False,
) -> AuditFilters:
    return AuditFilters(
        actor_id=actor_id,
        resource_type=resource_type,
        project=project,
        occurred_from=occurred_from,
        occurred_to=occurred_to,
        request_id=request_id,
        include_instance=include_instance,
    )


AuditFiltersDep = Annotated[AuditFilters, Depends(audit_filters)]


@router.get(
    "/workspaces/{workspace_slug}/audit-logs",
    response_model=AuditLogList,
    dependencies=[Depends(WorkspaceMember)],
)
def list_workspace_audit_logs(
    workspace_slug: str, pagination: CursorDep, filters: AuditFiltersDep
) -> AuditLogList:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.get(
    "/workspaces/{workspace_slug}/audit-logs.csv",
    response_class=StreamingResponse,
    responses={200: _CSV},
    dependencies=[Depends(WorkspaceMember)],
)
def export_workspace_audit_logs(
    workspace_slug: str, filters: AuditFiltersDep
) -> StreamingResponse:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.get("/audit-logs", response_model=AuditLogList, dependencies=[Depends(Godmode)])
def list_instance_audit_logs(
    pagination: CursorDep, filters: AuditFiltersDep
) -> AuditLogList:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.get(
    "/audit-logs.csv",
    response_class=StreamingResponse,
    responses={200: _CSV},
    dependencies=[Depends(Godmode)],
)
def export_instance_audit_logs(filters: AuditFiltersDep) -> StreamingResponse:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)
