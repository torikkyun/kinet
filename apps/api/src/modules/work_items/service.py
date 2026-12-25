"""States, labels and work items: reads and writes. Deletes, restores, links and comments come later."""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, delete, false, func, or_, select, true, tuple_, update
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
    AssigneeList,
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
    WorkItemCan,
    WorkItemCreate,
    WorkItemLinkRead,
    WorkItemList,
    WorkItemRead,
    WorkItemRef,
    WorkItemSummary,
    WorkItemUpdate,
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
    combine with OR. `assignee` and `assignee_unavailable` both name the
    assignee, so they combine with OR between them. Each filter runs in the
    database."""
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
    # Both filters name the assignee, so one OR covers them (spec 3.3).
    who: list[ColumnElement[bool]] = []
    if assignee:
        holds = []
        ids = [value for value in assignee if value != "none"]
        if ids:
            holds.append(WorkItem.assignee_id.in_(ids))
        if "none" in assignee:
            holds.append(WorkItem.assignee_id.is_(None))
        who.append(or_(*holds))
    if assignee_unavailable:
        # Assigned, but no longer able to take work (spec 3.5).
        who.append(
            and_(
                WorkItem.assignee_id.is_not(None),
                ~WorkItem.assignee_id.in_(list(available)),
            )
        )
    if who:
        conditions.append(or_(*who))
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
    """One item the caller reads. Anything hidden is a 404, like a missing item."""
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
    return _detail(
        session,
        actor,
        project,
        grants,
        archived=_archived(workspace, project),
        item=row[0],
        state=row[1],
    )


def _detail(
    session: Session,
    actor: CurrentUser,
    project: Project,
    grants: tuple[policy.GrantLike, ...],
    *,
    archived: bool,
    item: WorkItem,
    state: State,
) -> WorkItemRead:
    """The full item, with parent, children and links the caller reads.

    Used for reads and for the answer to a write. An item the caller can no
    longer read still comes back once, with `can` empty (spec 3.4).
    """
    [summary] = _summaries(
        session,
        actor,
        project,
        archived=archived,
        grants=grants,
        rows=[(item, state)],
        available=access.assignable_user_ids(session, project),
    )
    if not rules.can_read(
        grants,
        actor.id,
        (item.created_by_id, item.assignee_id),
        godmode=actor.is_godmode,
    ):
        summary = summary.model_copy(update={"can": WorkItemCan()})
    readable = readable_items(actor, grants)
    children = [
        _ref(project, child, child_state)
        for child, child_state in _ref_rows(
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
        other.id: _ref(project, other, other_state)
        for other, other_state in _ref_rows(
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


# --- Work item writes (spec 3.4, 3.5, 3.10; K19, K20) ------------------------

# Fields in the audit snapshot. Labels are added as `label_ids`.
_TRACKED = (
    "title",
    "description",
    "state_id",
    "priority",
    "assignee_id",
    "start_date",
    "due_date",
    "estimate",
    "completed_at",
)


def _plain(value):
    """Audit form of one value: the same shape for the same kind in every write."""
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return f"{value:.2f}"
    return value


def _snapshot(item: WorkItem, label_ids: Iterable[UUID]) -> dict:
    values = {name: _plain(getattr(item, name)) for name in _TRACKED}
    values["label_ids"] = sorted(str(label_id) for label_id in label_ids)
    return values


def _label_ids(session: Session, item: WorkItem) -> list[UUID]:
    return list(
        session.scalars(
            select(WorkItemLabel.label_id).where(WorkItemLabel.work_item_id == item.id)
        )
    )


def _labels_of_project(
    session: Session, project: Project, label_ids: list[UUID]
) -> None:
    """Every id must be a label of this project, or the reference is 404."""
    found = session.scalars(
        select(Label.id).where(Label.id.in_(label_ids), Label.project_id == project.id)
    ).all()
    if len(found) != len(set(label_ids)):
        raise AppError(ErrorCode.NOT_FOUND)


def _default_state(session: Session, project: Project) -> State:
    """The first backlog state by position, else the first unstarted one (spec 3.4)."""
    for category in ("backlog", "unstarted"):
        state = session.scalars(
            select(State)
            .where(State.project_id == project.id, State.category == category)
            .order_by(State.position, State.id)
            .limit(1)
        ).one_or_none()
        if state is not None:
            return state
    raise AppError(ErrorCode.STATE_REQUIRED)


def create_work_item(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
    payload: WorkItemCreate,
) -> WorkItemRead:
    workspace, project = _authorize_project(
        session,
        actor,
        workspace_slug,
        project_key,
        resource="work_item",
        action="create",
        write=True,
    )
    grants = access.caller_project_grants(session, actor, project)
    if payload.parent_key is not None:
        # Structure changes come in slice 4.
        raise AppError(ErrorCode.NOT_IMPLEMENTED)
    if payload.state_id is None:
        state = _default_state(session, project)
    else:
        state = _state_of_project(session, project, payload.state_id)
    if payload.label_ids:
        _labels_of_project(session, project, payload.label_ids)
    if payload.assignee_id is not None:
        if payload.assignee_id not in access.assignable_user_ids(session, project):
            raise AppError(ErrorCode.ASSIGNEE_INVALID)

    # The workspace lock serialises writes, so max + 1 cannot race (K20).
    last = session.scalar(
        select(func.max(WorkItem.number)).where(WorkItem.project_id == project.id)
    )
    now = utcnow()
    item = WorkItem(
        project_id=project.id,
        number=1 if last is None else last + 1,
        title=payload.title,
        description=payload.description,
        state_id=state.id,
        priority=payload.priority,
        assignee_id=payload.assignee_id,
        start_date=payload.start_date,
        due_date=payload.due_date,
        estimate=payload.estimate,
        created_by_id=actor.id,
        completed_at=now if state.category == "completed" else None,
    )
    session.add(item)
    session.flush()
    session.add_all(
        [
            WorkItemLabel(
                work_item_id=item.id, label_id=label_id, project_id=project.id
            )
            for label_id in payload.label_ids
        ]
    )
    session.flush()
    audit.record(
        session,
        "work_item",
        item.id,
        "create",
        None,
        {"number": item.number, **_snapshot(item, payload.label_ids)},
        workspace_id=project.workspace_id,
        project_id=project.id,
    )
    return _detail(
        session,
        actor,
        project,
        grants,
        archived=_archived(workspace, project),
        item=item,
        state=state,
    )


def update_work_item(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
    item_key: str,
    payload: WorkItemUpdate,
) -> WorkItemRead:
    """Checks run in this order: readable (404), update grant (403), sent fields
    in the allowed groups (403), archive after the lock (409), references (404),
    assignee (409), then the write. Nothing is saved unless every check passes."""
    candidate = access.workspace_by_slug(session, workspace_slug)
    workspace, _ = access.lock_workspace_access(session, candidate.id, actor)
    project = access.visible_project(session, actor, workspace, project_key)
    grants = access.caller_project_grants(session, actor, project)
    number = rules.item_number(item_key, project.key)
    item = None
    if number is not None:
        item = session.scalars(
            select(WorkItem).where(
                WorkItem.project_id == project.id,
                WorkItem.number == number,
                readable_items(actor, grants),
            )
        ).one_or_none()
    if item is None:
        raise AppError(ErrorCode.NOT_FOUND)

    holders = (item.created_by_id, item.assignee_id)
    allowed = rules.update_groups(grants, actor.id, holders, godmode=actor.is_godmode)
    if not allowed:
        raise AppError(ErrorCode.FORBIDDEN)
    sent = payload.model_fields_set
    blocked = rules.forbidden_fields(allowed, sent)
    if blocked:
        raise AppError(ErrorCode.WORK_ITEM_FIELD_FORBIDDEN, params={"fields": blocked})
    if "parent_key" in sent:
        # Structure changes come in slice 4; the field is never saved here.
        raise AppError(ErrorCode.NOT_IMPLEMENTED)
    if _archived(workspace, project):
        raise AppError(ErrorCode.ARCHIVED)

    now = utcnow()
    old_state = session.get(State, item.state_id)
    before = _snapshot(item, _label_ids(session, item))
    if "state_id" in sent and payload.state_id != item.state_id:
        new_state = _state_of_project(session, project, payload.state_id)
    else:
        new_state = None
    if "label_ids" in sent:
        _labels_of_project(session, project, payload.label_ids)
    # Dates are checked on the stored values merged with the request (spec 2).
    start = payload.start_date if "start_date" in sent else item.start_date
    due = payload.due_date if "due_date" in sent else item.due_date
    if start is not None and due is not None and due < start:
        raise AppError(
            ErrorCode.VALIDATION_FAILED,
            params={"errors": [{"loc": ["body", "due_date"], "type": "value_error"}]},
        )
    if (
        "assignee_id" in sent
        and payload.assignee_id is not None
        and payload.assignee_id != item.assignee_id
        and payload.assignee_id not in access.assignable_user_ids(session, project)
    ):
        raise AppError(ErrorCode.ASSIGNEE_INVALID)

    for field in sent - {"label_ids"}:
        setattr(item, field, getattr(payload, field))
    if new_state is not None:
        item.state_id = new_state.id
        item.completed_at = rules.completed_at_after_move(
            old_state.category, new_state.category, item.completed_at, now
        )
    if "label_ids" in sent:
        session.execute(
            delete(WorkItemLabel).where(WorkItemLabel.work_item_id == item.id)
        )
        session.add_all(
            [
                WorkItemLabel(
                    work_item_id=item.id, label_id=label_id, project_id=project.id
                )
                for label_id in payload.label_ids
            ]
        )
    session.flush()
    after = _snapshot(item, _label_ids(session, item))
    changed = [name for name in after if before[name] != after[name]]
    if changed:
        item.updated_at = now
        audit.record(
            session,
            "work_item",
            item.id,
            "update",
            {name: before[name] for name in changed},
            {name: after[name] for name in changed},
            workspace_id=project.workspace_id,
            project_id=project.id,
        )
    return _detail(
        session,
        actor,
        project,
        grants,
        archived=False,
        item=item,
        state=session.get(State, item.state_id),
    )


def list_assignees(
    session: Session,
    actor: CurrentUser,
    workspace_slug: str,
    project_key: str,
    pagination: CursorParams,
) -> AssigneeList:
    _, project, grants = _readable_project(session, actor, workspace_slug, project_key)
    if not (actor.is_godmode or rules.can_assign(grants)):
        raise AppError(ErrorCode.FORBIDDEN)
    user_ids = list(access.assignable_user_ids(session, project))
    name_key = func.lower(AppUser.name)
    statement = select(AppUser.id, AppUser.name).where(AppUser.id.in_(user_ids))
    if pagination.cursor:
        anchor_id = parse_cursor_id(pagination.cursor)
        anchor_key = session.scalar(
            select(name_key).where(AppUser.id == anchor_id, AppUser.id.in_(user_ids))
        )
        if anchor_key is None:
            raise AppError(ErrorCode.BAD_REQUEST)
        statement = statement.where(
            tuple_(name_key, AppUser.id) > (anchor_key, anchor_id)
        )
    rows = session.execute(
        statement.order_by(name_key, AppUser.id).limit(pagination.limit + 1)
    ).all()
    has_more = len(rows) > pagination.limit
    rows = rows[: pagination.limit]
    return AssigneeList(
        items=[WorkItemUser(id=row.id, name=row.name) for row in rows],
        next_cursor=str(rows[-1].id) if has_more else None,
    )
