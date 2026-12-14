from uuid import UUID

from fastapi import APIRouter, Depends

from src.core.db import SessionDep
from src.core.pagination import CursorDep
from src.modules.access import service
from src.modules.access.deps import (
    Authenticated,
    Can,
    CurrentUserDep,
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
def list_roles(
    workspace_slug: str,
    pagination: CursorDep,
    actor: CurrentUserDep,
    session: SessionDep,
) -> RoleList:
    return service.list_roles(session, actor, workspace_slug, pagination)


@router.post(
    _ROLES,
    response_model=RoleRead,
    status_code=201,
    dependencies=[Depends(GodmodeRoleAdmin)],
)
def create_role(
    workspace_slug: str,
    payload: RoleCreate,
    actor: CurrentUserDep,
    session: SessionDep,
) -> RoleRead:
    return service.create_role(session, actor, workspace_slug, payload)


@router.patch(
    _ROLES + "/{role_id}",
    response_model=RoleRead,
    dependencies=[Depends(GodmodeRoleAdmin)],
)
def update_role(
    workspace_slug: str,
    role_id: UUID,
    payload: RoleUpdate,
    actor: CurrentUserDep,
    session: SessionDep,
) -> RoleRead:
    return service.update_role(session, actor, workspace_slug, role_id, payload)


@router.delete(
    _ROLES + "/{role_id}", status_code=204, dependencies=[Depends(GodmodeRoleAdmin)]
)
def delete_role(
    workspace_slug: str,
    role_id: UUID,
    actor: CurrentUserDep,
    session: SessionDep,
) -> None:
    service.delete_role(session, actor, workspace_slug, role_id)


@router.put(
    _ROLES + "/{role_id}/grants",
    response_model=RoleRead,
    dependencies=[Depends(GodmodeRoleAdmin)],
)
def replace_role_grants(
    workspace_slug: str,
    role_id: UUID,
    payload: RoleGrantsUpdate,
    actor: CurrentUserDep,
    session: SessionDep,
) -> RoleRead:
    return service.replace_role_grants(session, actor, workspace_slug, role_id, payload)


@router.post(
    _ROLES + "/{role_id}/clone",
    response_model=RoleRead,
    status_code=201,
    dependencies=[Depends(GodmodeRoleAdmin)],
)
def clone_role(
    workspace_slug: str,
    role_id: UUID,
    payload: RoleClone,
    actor: CurrentUserDep,
    session: SessionDep,
) -> RoleRead:
    return service.clone_role(session, actor, workspace_slug, role_id, payload)


@router.get(
    "/workspaces/{workspace_slug}/assignable-roles",
    response_model=AssignableRoleList,
    dependencies=[Depends(WorkspaceMember)],
)
def list_assignable_roles(
    workspace_slug: str,
    pagination: CursorDep,
    actor: CurrentUserDep,
    session: SessionDep,
    project: str | None = None,
) -> AssignableRoleList:
    return service.list_assignable_roles(
        session, actor, workspace_slug, pagination, project_key=project
    )


@router.get(
    "/permission-catalog",
    response_model=PermissionCatalogList,
    dependencies=[Depends(Authenticated)],
)
def get_permission_catalog(
    pagination: CursorDep, session: SessionDep
) -> PermissionCatalogList:
    return service.list_permission_catalog(session, pagination)
