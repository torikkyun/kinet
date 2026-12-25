from uuid import UUID

from fastapi import APIRouter, Depends, Query

from src.core.db import SessionDep
from src.core.errors import AppError, ErrorCode
from src.core.pagination import CursorDep
from src.modules.access.deps import Can, CurrentUserDep
from src.modules.work_items import service
from src.modules.work_items.schemas import (
    AssigneeFilter,
    AssigneeList,
    CommentCreate,
    CommentList,
    CommentRead,
    CommentUpdate,
    LabelCreate,
    LabelList,
    LabelRead,
    LabelUpdate,
    Priority,
    StateCategory,
    StateCreate,
    StateList,
    StateOrder,
    StateRead,
    StateUpdate,
    WorkItemCreate,
    WorkItemDeletedList,
    WorkItemLinkCreate,
    WorkItemLinkRead,
    WorkItemList,
    WorkItemRead,
    WorkItemUpdate,
)

router = APIRouter(prefix="/api/v1", tags=["work-items"])

_PROJECT = "/workspaces/{workspace_slug}/projects/{project_key}"
_ITEM = _PROJECT + "/work-items/{item_key}"


# Stub bodies: each slice replaces its own routes with the service call.


@router.get(
    _PROJECT + "/states",
    response_model=StateList,
    dependencies=[Depends(Can("state", "read"))],
)
def list_states(
    workspace_slug: str,
    project_key: str,
    actor: CurrentUserDep,
    session: SessionDep,
    pagination: CursorDep,
) -> StateList:
    return service.list_states(session, actor, workspace_slug, project_key, pagination)


@router.post(
    _PROJECT + "/states",
    response_model=StateRead,
    status_code=201,
    dependencies=[Depends(Can("state", "create"))],
)
def create_state(
    workspace_slug: str,
    project_key: str,
    payload: StateCreate,
    actor: CurrentUserDep,
    session: SessionDep,
) -> StateRead:
    return service.create_state(session, actor, workspace_slug, project_key, payload)


@router.patch(
    _PROJECT + "/states/{state_id}",
    response_model=StateRead,
    dependencies=[Depends(Can("state", "update"))],
)
def update_state(
    workspace_slug: str,
    project_key: str,
    state_id: UUID,
    payload: StateUpdate,
    actor: CurrentUserDep,
    session: SessionDep,
) -> StateRead:
    return service.update_state(
        session, actor, workspace_slug, project_key, state_id, payload
    )


@router.delete(
    _PROJECT + "/states/{state_id}",
    status_code=204,
    dependencies=[Depends(Can("state", "delete"))],
)
def delete_state(
    workspace_slug: str,
    project_key: str,
    state_id: UUID,
    move_to: UUID,
    actor: CurrentUserDep,
    session: SessionDep,
) -> None:
    service.delete_state(session, actor, workspace_slug, project_key, state_id, move_to)


@router.put(
    _PROJECT + "/states/order",
    response_model=StateList,
    dependencies=[Depends(Can("state", "update"))],
)
def reorder_states(
    workspace_slug: str,
    project_key: str,
    payload: StateOrder,
    actor: CurrentUserDep,
    session: SessionDep,
) -> StateList:
    return service.reorder_states(session, actor, workspace_slug, project_key, payload)


@router.get(
    _PROJECT + "/labels",
    response_model=LabelList,
    dependencies=[Depends(Can("label", "read"))],
)
def list_labels(
    workspace_slug: str,
    project_key: str,
    actor: CurrentUserDep,
    session: SessionDep,
    pagination: CursorDep,
) -> LabelList:
    return service.list_labels(session, actor, workspace_slug, project_key, pagination)


@router.post(
    _PROJECT + "/labels",
    response_model=LabelRead,
    status_code=201,
    dependencies=[Depends(Can("label", "create"))],
)
def create_label(
    workspace_slug: str,
    project_key: str,
    payload: LabelCreate,
    actor: CurrentUserDep,
    session: SessionDep,
) -> LabelRead:
    return service.create_label(session, actor, workspace_slug, project_key, payload)


@router.patch(
    _PROJECT + "/labels/{label_id}",
    response_model=LabelRead,
    dependencies=[Depends(Can("label", "update"))],
)
def update_label(
    workspace_slug: str,
    project_key: str,
    label_id: UUID,
    payload: LabelUpdate,
    actor: CurrentUserDep,
    session: SessionDep,
) -> LabelRead:
    return service.update_label(
        session, actor, workspace_slug, project_key, label_id, payload
    )


@router.delete(
    _PROJECT + "/labels/{label_id}",
    status_code=204,
    dependencies=[Depends(Can("label", "delete"))],
)
def delete_label(
    workspace_slug: str,
    project_key: str,
    label_id: UUID,
    actor: CurrentUserDep,
    session: SessionDep,
) -> None:
    service.delete_label(session, actor, workspace_slug, project_key, label_id)


@router.get(
    _PROJECT + "/work-items",
    response_model=WorkItemList,
    dependencies=[Depends(Can("work_item", "read", any_scope=True))],
)
def list_work_items(
    workspace_slug: str,
    project_key: str,
    actor: CurrentUserDep,
    session: SessionDep,
    pagination: CursorDep,
    state: list[UUID] = Query(default=[]),
    category: list[StateCategory] = Query(default=[]),
    priority: list[Priority] = Query(default=[]),
    assignee: list[AssigneeFilter] = Query(default=[]),
    assignee_unavailable: bool = False,
    label: list[UUID] = Query(default=[]),
    parent: str | None = None,
    q: str | None = Query(default=None, max_length=255),
) -> WorkItemList:
    return service.list_work_items(
        session,
        actor,
        workspace_slug,
        project_key,
        pagination,
        state=state,
        category=category,
        priority=priority,
        assignee=assignee,
        assignee_unavailable=assignee_unavailable,
        label=label,
        parent=parent,
        q=q,
    )


@router.post(
    _PROJECT + "/work-items",
    response_model=WorkItemRead,
    status_code=201,
    dependencies=[Depends(Can("work_item", "create", any_scope=True))],
)
def create_work_item(
    workspace_slug: str,
    project_key: str,
    payload: WorkItemCreate,
    actor: CurrentUserDep,
    session: SessionDep,
) -> WorkItemRead:
    return service.create_work_item(
        session, actor, workspace_slug, project_key, payload
    )


@router.get(
    _PROJECT + "/work-items/deleted",
    response_model=WorkItemDeletedList,
    dependencies=[
        Depends(Can("work_item", "delete", any_scope=True, allow_archived=True))
    ],
)
def list_deleted_work_items(
    session: SessionDep, pagination: CursorDep
) -> WorkItemDeletedList:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.get(
    _ITEM,
    response_model=WorkItemRead,
    dependencies=[Depends(Can("work_item", "read", any_scope=True))],
)
def get_work_item(
    workspace_slug: str,
    project_key: str,
    item_key: str,
    actor: CurrentUserDep,
    session: SessionDep,
) -> WorkItemRead:
    return service.get_work_item(session, actor, workspace_slug, project_key, item_key)


@router.patch(
    _ITEM,
    response_model=WorkItemRead,
    dependencies=[Depends(Can("work_item", "update", any_scope=True))],
)
def update_work_item(
    workspace_slug: str,
    project_key: str,
    item_key: str,
    payload: WorkItemUpdate,
    actor: CurrentUserDep,
    session: SessionDep,
) -> WorkItemRead:
    return service.update_work_item(
        session, actor, workspace_slug, project_key, item_key, payload
    )


@router.delete(
    _ITEM,
    status_code=204,
    dependencies=[Depends(Can("work_item", "delete", any_scope=True))],
)
def delete_work_item(item_key: str, session: SessionDep) -> None:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.post(
    _ITEM + "/restore",
    response_model=WorkItemRead,
    dependencies=[Depends(Can("work_item", "delete", any_scope=True))],
)
def restore_work_item(item_key: str, session: SessionDep) -> WorkItemRead:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.post(
    _ITEM + "/links",
    response_model=WorkItemLinkRead,
    status_code=201,
    dependencies=[Depends(Can("work_item", "update", any_scope=True))],
)
def create_work_item_link(
    item_key: str, payload: WorkItemLinkCreate, session: SessionDep
) -> WorkItemLinkRead:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.delete(
    _ITEM + "/links/{link_id}",
    status_code=204,
    dependencies=[Depends(Can("work_item", "update", any_scope=True))],
)
def delete_work_item_link(item_key: str, link_id: UUID, session: SessionDep) -> None:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.get(
    _ITEM + "/comments",
    response_model=CommentList,
    dependencies=[Depends(Can("comment", "read", any_scope=True))],
)
def list_comments(
    item_key: str, session: SessionDep, pagination: CursorDep
) -> CommentList:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.post(
    _ITEM + "/comments",
    response_model=CommentRead,
    status_code=201,
    dependencies=[Depends(Can("comment", "create", any_scope=True))],
)
def create_comment(
    item_key: str, payload: CommentCreate, session: SessionDep
) -> CommentRead:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.patch(
    _ITEM + "/comments/{comment_id}",
    response_model=CommentRead,
    dependencies=[Depends(Can("comment", "update", any_scope=True))],
)
def update_comment(
    item_key: str, comment_id: UUID, payload: CommentUpdate, session: SessionDep
) -> CommentRead:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.delete(
    _ITEM + "/comments/{comment_id}",
    status_code=204,
    dependencies=[Depends(Can("comment", "delete", any_scope=True))],
)
def delete_comment(item_key: str, comment_id: UUID, session: SessionDep) -> None:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.get(
    _PROJECT + "/assignees",
    response_model=AssigneeList,
    dependencies=[Depends(Can("project", "read"))],
)
def list_assignees(
    workspace_slug: str,
    project_key: str,
    actor: CurrentUserDep,
    session: SessionDep,
    pagination: CursorDep,
) -> AssigneeList:
    return service.list_assignees(
        session, actor, workspace_slug, project_key, pagination
    )
