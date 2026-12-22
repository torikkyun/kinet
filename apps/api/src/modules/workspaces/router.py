from uuid import UUID

from fastapi import APIRouter, Depends

from src.core.db import SessionDep
from src.core.pagination import CursorDep
from src.modules.access.deps import (
    Authenticated,
    Can,
    CurrentUserDep,
    Godmode,
    WorkspaceMember,
)
from src.modules.workspaces import service
from src.modules.workspaces.schemas import (
    MemberInvite,
    MemberList,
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

router = APIRouter(prefix="/api/v1", tags=["workspaces"])

_WORKSPACE = "/workspaces/{workspace_slug}"
_PROJECT = _WORKSPACE + "/projects/{project_key}"
_MEMBERS = _WORKSPACE + "/members"


@router.get(
    "/workspaces", response_model=WorkspaceList, dependencies=[Depends(Authenticated)]
)
def list_workspaces(
    pagination: CursorDep,
    actor: CurrentUserDep,
    session: SessionDep,
    include_archived: bool = False,
) -> WorkspaceList:
    return service.list_workspaces(
        session, actor, pagination, include_archived=include_archived
    )


@router.post(
    "/workspaces",
    response_model=WorkspaceRead,
    status_code=201,
    dependencies=[Depends(Godmode)],
)
def create_workspace(
    payload: WorkspaceCreate, actor: CurrentUserDep, session: SessionDep
) -> WorkspaceRead:
    return service.create_workspace(session, actor, payload)


@router.get(
    _WORKSPACE,
    response_model=WorkspaceRead,
    dependencies=[Depends(Can("workspace", "read"))],
)
def get_workspace(
    workspace_slug: str, actor: CurrentUserDep, session: SessionDep
) -> WorkspaceRead:
    return service.get_workspace(session, actor, workspace_slug)


@router.patch(
    _WORKSPACE,
    response_model=WorkspaceRead,
    dependencies=[Depends(Can("workspace", "update"))],
)
def update_workspace(
    workspace_slug: str,
    payload: WorkspaceUpdate,
    actor: CurrentUserDep,
    session: SessionDep,
) -> WorkspaceRead:
    return service.update_workspace(session, actor, workspace_slug, payload)


@router.post(
    _WORKSPACE + "/archive",
    response_model=WorkspaceRead,
    dependencies=[Depends(Godmode)],
)
def archive_workspace(
    workspace_slug: str, actor: CurrentUserDep, session: SessionDep
) -> WorkspaceRead:
    return service.archive_workspace(session, actor, workspace_slug)


@router.post(
    _WORKSPACE + "/unarchive",
    response_model=WorkspaceRead,
    dependencies=[Depends(Godmode)],
)
def unarchive_workspace(
    workspace_slug: str, actor: CurrentUserDep, session: SessionDep
) -> WorkspaceRead:
    return service.unarchive_workspace(session, actor, workspace_slug)


@router.get(
    _WORKSPACE + "/projects",
    response_model=ProjectList,
    dependencies=[Depends(WorkspaceMember)],
)
def list_projects(
    workspace_slug: str,
    pagination: CursorDep,
    actor: CurrentUserDep,
    session: SessionDep,
    include_archived: bool = False,
) -> ProjectList:
    return service.list_projects(
        session,
        actor,
        workspace_slug,
        pagination,
        include_archived=include_archived,
    )


@router.post(
    _WORKSPACE + "/projects",
    response_model=ProjectRead,
    status_code=201,
    dependencies=[Depends(Can("project", "create"))],
)
def create_project(
    workspace_slug: str,
    payload: ProjectCreate,
    actor: CurrentUserDep,
    session: SessionDep,
) -> ProjectRead:
    return service.create_project(session, actor, workspace_slug, payload)


@router.get(
    _PROJECT,
    response_model=ProjectRead,
    dependencies=[Depends(Can("project", "read"))],
)
def get_project(
    workspace_slug: str,
    project_key: str,
    actor: CurrentUserDep,
    session: SessionDep,
) -> ProjectRead:
    return service.get_project(session, actor, workspace_slug, project_key)


@router.patch(
    _PROJECT,
    response_model=ProjectRead,
    dependencies=[Depends(Can("project", "update"))],
)
def update_project(
    workspace_slug: str,
    project_key: str,
    payload: ProjectUpdate,
    actor: CurrentUserDep,
    session: SessionDep,
) -> ProjectRead:
    return service.update_project(session, actor, workspace_slug, project_key, payload)


@router.post(
    _PROJECT + "/archive",
    response_model=ProjectRead,
    dependencies=[Depends(Can("project", "delete"))],
)
def archive_project(
    workspace_slug: str,
    project_key: str,
    actor: CurrentUserDep,
    session: SessionDep,
) -> ProjectRead:
    return service.archive_project(session, actor, workspace_slug, project_key)


@router.post(
    _PROJECT + "/unarchive",
    response_model=ProjectRead,
    dependencies=[Depends(Can("project", "delete", allow_archived=True))],
)
def unarchive_project(
    workspace_slug: str,
    project_key: str,
    actor: CurrentUserDep,
    session: SessionDep,
) -> ProjectRead:
    return service.unarchive_project(session, actor, workspace_slug, project_key)


@router.get(
    _MEMBERS,
    response_model=MemberList,
    dependencies=[Depends(Can("member", "read"))],
)
def list_members(
    workspace_slug: str,
    pagination: CursorDep,
    actor: CurrentUserDep,
    session: SessionDep,
) -> MemberList:
    return service.list_members(session, actor, workspace_slug, pagination)


@router.post(
    _MEMBERS,
    response_model=MemberRead,
    status_code=201,
    dependencies=[Depends(Can("member", "create"))],
)
def invite_member(
    workspace_slug: str,
    payload: MemberInvite,
    actor: CurrentUserDep,
    session: SessionDep,
) -> MemberRead:
    return service.invite_member(session, actor, workspace_slug, payload)


@router.patch(
    _MEMBERS + "/{user_id}",
    response_model=MemberRead,
    dependencies=[Depends(Can("member", "update"))],
)
def update_member(
    workspace_slug: str,
    user_id: UUID,
    payload: MemberUpdate,
    actor: CurrentUserDep,
    session: SessionDep,
) -> MemberRead:
    return service.update_member(session, actor, workspace_slug, user_id, payload)


@router.delete(
    _MEMBERS + "/{user_id}",
    status_code=204,
    dependencies=[Depends(Can("member", "delete", allow_archived=True))],
)
def remove_member(
    workspace_slug: str, user_id: UUID, actor: CurrentUserDep, session: SessionDep
) -> None:
    service.remove_member(session, actor, workspace_slug, user_id)


@router.post(
    _MEMBERS + "/{user_id}/resend-invite",
    response_model=MemberRead,
    status_code=202,
    dependencies=[Depends(Can("member", "create"))],
)
def resend_member_invite(
    workspace_slug: str, user_id: UUID, actor: CurrentUserDep, session: SessionDep
) -> MemberRead:
    return service.resend_member_invite(session, actor, workspace_slug, user_id)


@router.get(
    _PROJECT + "/members",
    response_model=ProjectMemberList,
    dependencies=[Depends(Can("member", "read"))],
)
def list_project_members(
    workspace_slug: str,
    project_key: str,
    pagination: CursorDep,
    actor: CurrentUserDep,
    session: SessionDep,
) -> ProjectMemberList:
    return service.list_project_members(
        session, actor, workspace_slug, project_key, pagination
    )


@router.put(
    _PROJECT + "/members/{user_id}",
    response_model=ProjectMemberRead,
    dependencies=[Depends(Can("member", "update"))],
)
def put_project_member(
    workspace_slug: str,
    project_key: str,
    user_id: UUID,
    payload: OverridePut,
    actor: CurrentUserDep,
    session: SessionDep,
) -> ProjectMemberRead:
    return service.put_project_member(
        session, actor, workspace_slug, project_key, user_id, payload
    )


@router.delete(
    _PROJECT + "/members/{user_id}",
    status_code=204,
    dependencies=[Depends(Can("member", "delete"))],
)
def delete_project_member(
    workspace_slug: str,
    project_key: str,
    user_id: UUID,
    actor: CurrentUserDep,
    session: SessionDep,
) -> None:
    service.delete_project_member(session, actor, workspace_slug, project_key, user_id)
