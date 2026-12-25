"""States and labels: reads and mutations. Work items come in a later slice."""

from collections import defaultdict
from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import and_, false, func, or_, select, true, tuple_, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from src.core.errors import AppError, ErrorCode
from src.core.pagination import CursorParams, parse_cursor_id
from src.core.time import utcnow
from src.modules.access import policy
from src.modules.access import service as access
from src.modules.access.deps import CurrentUser
from src.modules.access.filters import Actor
from src.modules.audit import service as audit
from src.modules.identity.models import AppUser
from src.modules.work_items import rules
from src.modules.work_items.models import (
    Label,
    State,
    WorkItem,
    WorkItemLabel,
    WorkItemLink,
)
from src.modules.work_items.schemas import (
    AssigneeFilter,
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
    WorkItemAssignee,
    WorkItemLinkRead,
    WorkItemList,
    WorkItemRead,
    WorkItemRef,
    WorkItemSummary,
    WorkItemUser,
)
from src.modules.workspaces.models import Project, Workspace

STATE_NAME_INDEX = "ux_state_project_lower_name"
LABEL_NAME_INDEX = "ux_label_project_lower_name"


def seed_project_states(session: Session, project: Project) -> None:
    """Give a project its six default states (P11), with one audit row each."""
    states = [
        State(project_id=project.id, name=name, category=category, position=position)
        for position, (name, category) in enumerate(rules.DEFAULT_STATES)
    ]
    session.add_all(states)
    session.flush()
    for state in states:
        audit.record(
            session,
            "state",
            state.id,
            "create",
            None,
            {
                "name": state.name,
                "category": state.category,
                "position": state.position,
            },
            workspace_id=project.workspace_id,
            project_id=project.id,
        )


def _authorize_project(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
    *,
    resource: str,
    action: str,
    write: bool,
) -> tuple[Workspace, Project]:
    """Lock the workspace for a write, then decide on the fresh project and grants."""
    if write:
        candidate = access.workspace_by_slug(session, workspace_slug)
        workspace, _ = access.lock_workspace_access(session, candidate.id, actor)
    else:
        workspace = access.workspace_by_slug(session, workspace_slug)
    project = access.visible_project(session, actor, workspace, project_key)
    grants = access.caller_project_grants(session, actor, project)
    access.require_permission(
        grants, actor, resource=resource, action=action, read_resource="project"
    )
    if write and (workspace.archived_at is not None or project.archived_at is not None):
        raise AppError(ErrorCode.ARCHIVED)
    return workspace, project


def _flush_name(session: Session, index: str, code: ErrorCode) -> None:
    try:
        session.flush()
    except IntegrityError as exc:
        if getattr(getattr(exc.orig, "diag", None), "constraint_name", None) == index:
            raise AppError(code) from exc
        raise


def _iso(value):
    return value.isoformat() if value is not None else None


def _state_view(state: State) -> StateRead:
    return StateRead(
        id=state.id, name=state.name, category=state.category, position=state.position
    )


def _label_view(label: Label) -> LabelRead:
    return LabelRead(id=label.id, name=label.name, color=label.color)


def _state_of_project(session: Session, project: Project, state_id: UUID) -> State:
    state = session.scalars(
        select(State).where(State.id == state_id, State.project_id == project.id)
    ).one_or_none()
    if state is None:
        raise AppError(ErrorCode.NOT_FOUND)
    return state


def _label_of_project(session: Session, project: Project, label_id: UUID) -> Label:
    label = session.scalars(
        select(Label).where(Label.id == label_id, Label.project_id == project.id)
    ).one_or_none()
    if label is None:
        raise AppError(ErrorCode.NOT_FOUND)
    return label


def list_states(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
    pagination: CursorParams,
) -> StateList:
    _, project = _authorize_project(
        session,
        actor,
        workspace_slug,
        project_key,
        resource="state",
        action="read",
        write=False,
    )
    statement = select(State).where(State.project_id == project.id)
    if pagination.cursor:
        anchor = session.scalars(
            select(State).where(
                State.id == parse_cursor_id(pagination.cursor),
                State.project_id == project.id,
            )
        ).one_or_none()
        if anchor is None:
            raise AppError(ErrorCode.BAD_REQUEST)
        statement = statement.where(
            tuple_(State.position, State.id) > (anchor.position, anchor.id)
        )
    rows = list(
        session.scalars(
            statement.order_by(State.position, State.id).limit(pagination.limit + 1)
        )
    )
    has_more = len(rows) > pagination.limit
    items = rows[: pagination.limit]
    return StateList(
        items=[_state_view(state) for state in items],
        next_cursor=str(items[-1].id) if has_more else None,
    )


def create_state(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
    payload: StateCreate,
) -> StateRead:
    _, project = _authorize_project(
        session,
        actor,
        workspace_slug,
        project_key,
        resource="state",
        action="create",
        write=True,
    )
    last = session.scalar(
        select(func.max(State.position)).where(State.project_id == project.id)
    )
    state = State(
        project_id=project.id,
        name=payload.name,
        category=payload.category,
        position=0 if last is None else last + 1,
    )
    session.add(state)
    _flush_name(session, STATE_NAME_INDEX, ErrorCode.STATE_NAME_TAKEN)
    audit.record(
        session,
        "state",
        state.id,
        "create",
        None,
        {"name": state.name, "category": state.category, "position": state.position},
        workspace_id=project.workspace_id,
        project_id=project.id,
    )
    return _state_view(state)


def update_state(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
    state_id: UUID,
    payload: StateUpdate,
) -> StateRead:
    _, project = _authorize_project(
        session,
        actor,
        workspace_slug,
        project_key,
        resource="state",
        action="update",
        write=True,
    )
    state = _state_of_project(session, project, state_id)
    if payload.name != state.name:
        before = {"name": state.name}
        state.name = payload.name
        state.updated_at = utcnow()
        _flush_name(session, STATE_NAME_INDEX, ErrorCode.STATE_NAME_TAKEN)
        audit.record(
            session,
            "state",
            state.id,
            "update",
            before,
            {"name": state.name},
            workspace_id=project.workspace_id,
            project_id=project.id,
        )
    return _state_view(state)


def reorder_states(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
    payload: StateOrder,
) -> StateList:
    _, project = _authorize_project(
        session,
        actor,
        workspace_slug,
        project_key,
        resource="state",
        action="update",
        write=True,
    )
    states = {
        state.id: state
        for state in session.scalars(
            select(State).where(State.project_id == project.id)
        )
    }
    # Unique ids in the payload (schema), so equal sets mean the same states.
    if set(payload.state_ids) != set(states):
        raise AppError(ErrorCode.CONFLICT)
    now = utcnow()
    for position, state_id in enumerate(payload.state_ids):
        state = states[state_id]
        if state.position != position:
            before = {"position": state.position}
            state.position = position
            state.updated_at = now
            audit.record(
                session,
                "state",
                state.id,
                "update",
                before,
                {"position": position},
                workspace_id=project.workspace_id,
                project_id=project.id,
            )
    return StateList(items=[_state_view(states[i]) for i in payload.state_ids])


def delete_state(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
    state_id: UUID,
    move_to: UUID,
) -> None:
    _, project = _authorize_project(
        session,
        actor,
        workspace_slug,
        project_key,
        resource="state",
        action="delete",
        write=True,
    )
    state = _state_of_project(session, project, state_id)
    if move_to == state_id:
        raise AppError(ErrorCode.NOT_FOUND)
    target = session.scalars(
        select(State).where(State.id == move_to, State.project_id == project.id)
    ).one_or_none()
    if target is None:
        raise AppError(ErrorCode.NOT_FOUND)
    remaining = session.scalars(
        select(State.category).where(
            State.project_id == project.id, State.id != state.id
        )
    ).all()
    if not rules.has_required_states(remaining):
        raise AppError(ErrorCode.STATE_REQUIRED)

    # Every item, deleted ones included, moves in one UPDATE. The ids and the
    # stamps are read first so the audit rows need no query per item.
    now = utcnow()
    moved = session.execute(
        select(WorkItem.id, WorkItem.completed_at).where(WorkItem.state_id == state.id)
    ).all()
    session.execute(
        update(WorkItem)
        .where(WorkItem.state_id == state.id)
        .values(
            state_id=target.id,
            updated_at=now,
            completed_at=rules.completed_at_after_move(
                state.category, target.category, WorkItem.completed_at, now
            ),
        )
        .execution_options(synchronize_session=False)
    )
    for item_id, old_completed_at in moved:
        new_completed_at = rules.completed_at_after_move(
            state.category, target.category, old_completed_at, now
        )
        before = {"state_id": str(state.id)}
        after = {"state_id": str(target.id)}
        if new_completed_at != old_completed_at:
            before["completed_at"] = _iso(old_completed_at)
            after["completed_at"] = _iso(new_completed_at)
        audit.record(
            session,
            "work_item",
            item_id,
            "update",
            before,
            after,
            workspace_id=project.workspace_id,
            project_id=project.id,
        )
    audit.record(
        session,
        "state",
        state.id,
        "delete",
        {
            "name": state.name,
            "category": state.category,
            "position": state.position,
        },
        None,
        workspace_id=project.workspace_id,
        project_id=project.id,
    )
    session.delete(state)


def list_labels(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
    pagination: CursorParams,
) -> LabelList:
    _, project = _authorize_project(
        session,
        actor,
        workspace_slug,
        project_key,
        resource="label",
        action="read",
        write=False,
    )
    name_key = func.lower(Label.name)
    statement = select(Label).where(Label.project_id == project.id)
    if pagination.cursor:
        anchor_id = parse_cursor_id(pagination.cursor)
        anchor_key = session.scalar(
            select(name_key).where(
                Label.id == anchor_id, Label.project_id == project.id
            )
        )
        if anchor_key is None:
            raise AppError(ErrorCode.BAD_REQUEST)
        statement = statement.where(
            tuple_(name_key, Label.id) > (anchor_key, anchor_id)
        )
    rows = list(
        session.scalars(
            statement.order_by(name_key, Label.id).limit(pagination.limit + 1)
        )
    )
    has_more = len(rows) > pagination.limit
    items = rows[: pagination.limit]
    return LabelList(
        items=[_label_view(label) for label in items],
        next_cursor=str(items[-1].id) if has_more else None,
    )


def create_label(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
    payload: LabelCreate,
) -> LabelRead:
    _, project = _authorize_project(
        session,
        actor,
        workspace_slug,
        project_key,
        resource="label",
        action="create",
        write=True,
    )
    label = Label(project_id=project.id, name=payload.name, color=payload.color)
    session.add(label)
    _flush_name(session, LABEL_NAME_INDEX, ErrorCode.LABEL_NAME_TAKEN)
    audit.record(
        session,
        "label",
        label.id,
        "create",
        None,
        {"name": label.name, "color": label.color},
        workspace_id=project.workspace_id,
        project_id=project.id,
    )
    return _label_view(label)


def update_label(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
    label_id: UUID,
    payload: LabelUpdate,
) -> LabelRead:
    _, project = _authorize_project(
        session,
        actor,
        workspace_slug,
        project_key,
        resource="label",
        action="update",
        write=True,
    )
    label = _label_of_project(session, project, label_id)
    before: dict = {}
    after: dict = {}
    for field in payload.model_fields_set:
        value = getattr(payload, field)
        if value != getattr(label, field):
            before[field] = getattr(label, field)
            after[field] = value
            setattr(label, field, value)
    if after:
        label.updated_at = utcnow()
        _flush_name(session, LABEL_NAME_INDEX, ErrorCode.LABEL_NAME_TAKEN)
        audit.record(
            session,
            "label",
            label.id,
            "update",
            before,
            after,
            workspace_id=project.workspace_id,
            project_id=project.id,
        )
    return _label_view(label)


def delete_label(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
    label_id: UUID,
) -> None:
    _, project = _authorize_project(
        session,
        actor,
        workspace_slug,
        project_key,
        resource="label",
        action="delete",
        write=True,
    )
    label = _label_of_project(session, project, label_id)
    # One read gives every label of every item that carries this one, hidden
    # and deleted items included; the rows are removed by the label's CASCADE.
    carrying = select(WorkItemLabel.work_item_id).where(
        WorkItemLabel.label_id == label.id
    )
    pairs = session.execute(
        select(WorkItemLabel.work_item_id, WorkItemLabel.label_id).where(
            WorkItemLabel.work_item_id.in_(carrying)
        )
    ).all()
    # Every item that carries the label gets a new updated_at, in one UPDATE.
    session.execute(
        update(WorkItem)
        .where(WorkItem.id.in_(carrying))
        .values(updated_at=utcnow())
        .execution_options(synchronize_session=False)
    )
    labels_by_item: dict[UUID, list[str]] = {}
    for item_id, other_label_id in pairs:
        labels_by_item.setdefault(item_id, []).append(str(other_label_id))

    audit.record(
        session,
        "label",
        label.id,
        "delete",
        {"name": label.name, "color": label.color},
        None,
        workspace_id=project.workspace_id,
        project_id=project.id,
    )
    for item_id, label_ids in labels_by_item.items():
        before = sorted(label_ids)
        after = sorted(i for i in label_ids if i != str(label.id))
        audit.record(
            session,
            "work_item",
            item_id,
            "update",
            {"label_ids": before},
            {"label_ids": after},
            workspace_id=project.workspace_id,
            project_id=project.id,
        )
    session.delete(label)


# --- Work item reads (spec 3.3, K17, K26, K32) --------------------------------


def readable_items(
    actor: Actor, grants: Iterable[policy.GrantLike], deleted: bool = False
) -> ColumnElement[bool]:
    """The one filter every work item query uses (K17): the read scopes the
    caller holds, plus `deleted_at`. No read grant means no row."""
    scopes = {
        grant.scope
        for grant in grants
        if grant.resource == "work_item" and grant.action == "read"
    }
    if actor.is_godmode or "all" in scopes:
        visible = true()
    else:
        holds = []
        if "own" in scopes:
            holds.append(WorkItem.created_by_id == actor.id)
        if "assigned" in scopes:
            holds.append(WorkItem.assignee_id == actor.id)
        visible = or_(*holds) if holds else false()
    deleted_filter = (
        WorkItem.deleted_at.is_not(None) if deleted else WorkItem.deleted_at.is_(None)
    )
    return and_(visible, deleted_filter)


def _readable_project(
    session: Session, actor: CurrentUser, workspace_slug: str, project_key: str
) -> tuple[Workspace, Project, tuple[policy.GrantLike, ...]]:
    workspace = access.workspace_by_slug(session, workspace_slug)
    project = access.visible_project(session, actor, workspace, project_key)
    grants = access.caller_project_grants(session, actor, project)
    return workspace, project, grants


def _ref(project: Project, item: WorkItem, state: State) -> WorkItemRef:
    return WorkItemRef(
        id=item.id,
        key=f"{project.key}-{item.number}",
        title=item.title,
        state=_state_view(state),
    )


def _ref_rows(session: Session, project: Project, *conditions) -> list[tuple]:
    return session.execute(
        select(WorkItem, State)
        .join(State, State.id == WorkItem.state_id)
        .where(WorkItem.project_id == project.id, *conditions)
        .order_by(WorkItem.number)
    ).all()


def _summaries(
    session: Session,
    actor: CurrentUser,
    project: Project,
    *,
    archived: bool,
    grants: tuple[policy.GrantLike, ...],
    rows: list[tuple],
    available: set[UUID],
) -> list[WorkItemSummary]:
    """Summaries of rows the caller reads. A fixed number of queries, whatever
    the row count: names, labels, parents, and child holders are loaded in bulk."""
    if not rows:
        return []
    items = [item for item, _ in rows]
    ids = [item.id for item in items]
    people = {item.created_by_id for item in items} | {
        item.assignee_id for item in items if item.assignee_id is not None
    }
    names = dict(
        session.execute(
            select(AppUser.id, AppUser.name).where(AppUser.id.in_(list(people)))
        ).all()
    )
    labels: dict[UUID, list[LabelRead]] = defaultdict(list)
    for item_id, label in session.execute(
        select(WorkItemLabel.work_item_id, Label)
        .join(Label, Label.id == WorkItemLabel.label_id)
        .where(WorkItemLabel.work_item_id.in_(ids))
        .order_by(func.lower(Label.name), Label.id)
    ):
        labels[item_id].append(_label_view(label))
    parents = {
        item.id: _ref(project, item, state)
        for item, state in _ref_rows(
            session,
            project,
            WorkItem.id.in_([i.parent_id for i in items if i.parent_id is not None]),
            readable_items(actor, grants),
        )
    }
    # Child holders feed `can.delete`; read only when the shortcut does not apply.
    child_holders: dict[UUID, list[rules.Holders]] = defaultdict(list)
    if not rules.delete_skips_children(grants, godmode=actor.is_godmode):
        for parent_id, created_by_id, assignee_id in session.execute(
            select(
                WorkItem.parent_id, WorkItem.created_by_id, WorkItem.assignee_id
            ).where(WorkItem.parent_id.in_(ids), WorkItem.deleted_at.is_(None))
        ):
            child_holders[parent_id].append((created_by_id, assignee_id))

    views = []
    for item, state in rows:
        assignee = None
        if item.assignee_id is not None:
            assignee = WorkItemAssignee(
                id=item.assignee_id,
                name=names[item.assignee_id],
                available=item.assignee_id in available,
            )
        views.append(
            WorkItemSummary(
                id=item.id,
                key=f"{project.key}-{item.number}",
                number=item.number,
                title=item.title,
                state=_state_view(state),
                priority=item.priority,
                assignee=assignee,
                labels=labels.get(item.id, []),
                parent=parents.get(item.parent_id),
                start_date=item.start_date,
                due_date=item.due_date,
                estimate=None if item.estimate is None else float(item.estimate),
                created_by=WorkItemUser(
                    id=item.created_by_id, name=names[item.created_by_id]
                ),
                created_at=item.created_at,
                updated_at=item.updated_at,
                completed_at=item.completed_at,
                can=rules.item_can(
                    grants,
                    actor.id,
                    (item.created_by_id, item.assignee_id),
                    child_holders.get(item.id, ()),
                    godmode=actor.is_godmode,
                    archived=archived,
                ),
            )
        )
    return views


def _archived(workspace: Workspace, project: Project) -> bool:
    return workspace.archived_at is not None or project.archived_at is not None


def list_work_items(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
    pagination: CursorParams,
    *,
    state: list[UUID],
    category: list[StateCategory],
    priority: list[Priority],
    assignee: list[AssigneeFilter],
    assignee_unavailable: bool,
    label: list[UUID],
    parent: str | None,
    q: str | None,
) -> WorkItemList:
    """Newest first (by number). Filters combine with AND; values of one filter
    combine with OR. Each filter runs in the database."""
    workspace, project, grants = _readable_project(
        session, actor, workspace_slug, project_key
    )
    readable = readable_items(actor, grants)
    available = access.assignable_user_ids(session, project)
    conditions: list[ColumnElement[bool]] = [
        WorkItem.project_id == project.id,
        readable,
    ]

    if parent is not None:
        number = rules.item_number(parent, project.key)
        parent_id = None
        if number is not None:
            parent_id = session.scalar(
                select(WorkItem.id).where(
                    WorkItem.project_id == project.id,
                    WorkItem.number == number,
                    readable,
                )
            )
        if parent_id is None:
            return WorkItemList()
        conditions.append(WorkItem.parent_id == parent_id)
    if state:
        conditions.append(WorkItem.state_id.in_(state))
    if category:
        conditions.append(
            WorkItem.state_id.in_(
                select(State.id).where(
                    State.project_id == project.id, State.category.in_(category)
                )
            )
        )
    if priority:
        conditions.append(WorkItem.priority.in_(priority))
    if label:
        conditions.append(
            WorkItem.id.in_(
                select(WorkItemLabel.work_item_id).where(
                    WorkItemLabel.label_id.in_(label)
                )
            )
        )
    if assignee:
        holds = []
        ids = [value for value in assignee if value != "none"]
        if ids:
            holds.append(WorkItem.assignee_id.in_(ids))
        if "none" in assignee:
            holds.append(WorkItem.assignee_id.is_(None))
        conditions.append(or_(*holds))
    if assignee_unavailable:
        # Spec 3.3: assigned, but no longer able to take work (3.5).
        conditions.append(WorkItem.assignee_id.is_not(None))
        conditions.append(~WorkItem.assignee_id.in_(list(available)))
    term = rules.search_text(q) if q is not None else ""
    if term:
        if "\x00" in term:
            return WorkItemList()
        holds = [WorkItem.title.ilike(f"%{rules.escape_like(term)}%", escape="\\")]
        number = rules.search_number(term, project.key)
        if number is not None:
            holds.append(WorkItem.number == number)
        conditions.append(or_(*holds))
    if pagination.cursor:
        anchor = session.scalar(
            select(WorkItem.number).where(
                WorkItem.id == parse_cursor_id(pagination.cursor),
                WorkItem.project_id == project.id,
                readable,
            )
        )
        if anchor is None:
            raise AppError(ErrorCode.BAD_REQUEST)
        conditions.append(WorkItem.number < anchor)

    rows = session.execute(
        select(WorkItem, State)
        .join(State, State.id == WorkItem.state_id)
        .where(*conditions)
        .order_by(WorkItem.number.desc())
        .limit(pagination.limit + 1)
    ).all()
    has_more = len(rows) > pagination.limit
    rows = rows[: pagination.limit]
    items = _summaries(
        session,
        actor,
        project,
        archived=_archived(workspace, project),
        grants=grants,
        rows=rows,
        available=available,
    )
    return WorkItemList(
        items=items,
        next_cursor=str(rows[-1][0].id) if has_more else None,
    )


def get_work_item(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
    item_key: str,
) -> WorkItemRead:
    """One item with its parent, children and links. Anything the caller cannot
    read is left out without a trace, and a hidden item answers 404 like a
    missing one."""
    workspace, project, grants = _readable_project(
        session, actor, workspace_slug, project_key
    )
    number = rules.item_number(item_key, project.key)
    row = None
    if number is not None:
        row = session.execute(
            select(WorkItem, State)
            .join(State, State.id == WorkItem.state_id)
            .where(
                WorkItem.project_id == project.id,
                WorkItem.number == number,
                readable_items(actor, grants),
            )
        ).one_or_none()
    if row is None:
        raise AppError(ErrorCode.NOT_FOUND)
    item, _ = row
    [summary] = _summaries(
        session,
        actor,
        project,
        archived=_archived(workspace, project),
        grants=grants,
        rows=[row],
        available=access.assignable_user_ids(session, project),
    )
    readable = readable_items(actor, grants)
    children = [
        _ref(project, child, state)
        for child, state in _ref_rows(
            session, project, WorkItem.parent_id == item.id, readable
        )
    ]
    link_rows = session.scalars(
        select(WorkItemLink)
        .where(
            WorkItemLink.project_id == project.id,
            or_(WorkItemLink.source_id == item.id, WorkItemLink.target_id == item.id),
        )
        .order_by(WorkItemLink.created_at, WorkItemLink.id)
    ).all()
    other_ids = [
        link.target_id if link.source_id == item.id else link.source_id
        for link in link_rows
    ]
    others = {
        other.id: _ref(project, other, state)
        for other, state in _ref_rows(
            session, project, WorkItem.id.in_(other_ids), readable
        )
    }
    links = []
    for link in link_rows:
        is_source = link.source_id == item.id
        other = others.get(link.target_id if is_source else link.source_id)
        if other is not None:
            links.append(
                WorkItemLinkRead(
                    id=link.id,
                    type=rules.link_type_seen_from(link.type, is_source),
                    item=other,
                )
            )
    return WorkItemRead(
        **summary.model_dump(),
        description=item.description,
        children=children,
        links=links,
    )
