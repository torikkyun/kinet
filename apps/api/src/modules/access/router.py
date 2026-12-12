from uuid import UUID

from fastapi import APIRouter, Depends

from src.core.errors import AppError, ErrorCode
from src.core.pagination import CursorDep
from src.modules.access.deps import (
    Authenticated,
    Can,
    GodmodeRoleAdmin,
    WorkspaceMember,
)
from src.modules.access.schemas import (
    AssignableRoleList,
    PermissionCatalogList,
    RoleClone,
    RoleCreate,
    RoleGrantsUpdate,
    RoleList,
    RoleRead,
    RoleUpdate,
)

router = APIRouter(prefix="/api/v1", tags=["access"])

_ROLES = "/workspaces/{workspace_slug}/roles"


@router.get(
    _ROLES,
    response_model=RoleList,
    dependencies=[Depends(Can("role", "read"))],
)
def list_roles(workspace_slug: str, pagination: CursorDep) -> RoleList:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.post(
    _ROLES,
    response_model=RoleRead,
    status_code=201,
    dependencies=[Depends(GodmodeRoleAdmin)],
)
def create_role(workspace_slug: str, payload: RoleCreate) -> RoleRead:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.patch(
    _ROLES + "/{role_id}",
    response_model=RoleRead,
    dependencies=[Depends(GodmodeRoleAdmin)],
)
def update_role(workspace_slug: str, role_id: UUID, payload: RoleUpdate) -> RoleRead:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.delete(
    _ROLES + "/{role_id}", status_code=204, dependencies=[Depends(GodmodeRoleAdmin)]
)
def delete_role(workspace_slug: str, role_id: UUID) -> None:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.put(
    _ROLES + "/{role_id}/grants",
    response_model=RoleRead,
    dependencies=[Depends(GodmodeRoleAdmin)],
)
def replace_role_grants(
    workspace_slug: str, role_id: UUID, payload: RoleGrantsUpdate
) -> RoleRead:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.post(
    _ROLES + "/{role_id}/clone",
    response_model=RoleRead,
    status_code=201,
    dependencies=[Depends(GodmodeRoleAdmin)],
)
def clone_role(workspace_slug: str, role_id: UUID, payload: RoleClone) -> RoleRead:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.get(
    "/workspaces/{workspace_slug}/assignable-roles",
    response_model=AssignableRoleList,
    dependencies=[Depends(WorkspaceMember)],
)
def list_assignable_roles(
    workspace_slug: str, pagination: CursorDep, project: str | None = None
) -> AssignableRoleList:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.get(
    "/permission-catalog",
    response_model=PermissionCatalogList,
    dependencies=[Depends(Authenticated)],
)
def get_permission_catalog(pagination: CursorDep) -> PermissionCatalogList:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)
