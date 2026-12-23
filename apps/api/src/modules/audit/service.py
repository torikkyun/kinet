import base64
import binascii
import codecs
import contextlib
import csv
import functools
import io
import json
import logging
import re
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any, Mapping, Protocol
from uuid import UUID

import anyio
from sqlalchemy import and_, case, cast, false, func, or_, select, tuple_
from sqlalchemy.orm import Session
from sqlalchemy.types import String

from src.core.context import get_request_context
from src.core.db import SessionLocal, limit_connections
from src.core.errors import AppError, ErrorCode
from src.core.pagination import CursorParams
from src.core.security import is_sensitive_field, strip_sensitive
from src.modules.access.filters import (
    has_visible_audit_access,
    visible_audit,
    visible_projects,
)
from src.modules.access.models import Role
from src.modules.audit.models import AuditLog
from src.modules.audit.schemas import (
    AuditActorList,
    AuditActorRead,
    AuditFilters,
    AuditLogList,
    AuditLogRead,
)
from src.modules.identity.models import AppUser
from src.modules.workspaces.models import Project, Workspace

logger = logging.getLogger(__name__)


class Actor(Protocol):
    id: UUID
    is_godmode: bool


def diff_changes(
    before: Mapping[str, Any] | None, after: Mapping[str, Any] | None
) -> dict[str, dict[str, Any]]:
    """Field-level before/after diff, with sensitive fields dropped entirely."""
    before = before or {}
    after = after or {}
    changes: dict[str, dict[str, Any]] = {}
    for field in sorted(set(before) | set(after)):
        if is_sensitive_field(str(field)):
            continue
        old = before.get(field)
        new = after.get(field)
        if old == new:
            continue
        clean_old = strip_sensitive(old)
        clean_new = strip_sensitive(new)
        if clean_old == clean_new:
            # The only change was inside a redacted field.
            continue
        changes[str(field)] = {"before": clean_old, "after": clean_new}
    return changes


def _as_uuid(value: UUID | str | None) -> UUID | None:
    if value is None or isinstance(value, UUID):
        return value
    return UUID(str(value))


def record(
    session: Session,
    resource_type: str,
    resource_id: UUID | str | None,
    action: str,
    before: Mapping[str, Any] | None,
    after: Mapping[str, Any] | None,
    workspace_id: UUID | str | None = None,
    project_id: UUID | str | None = None,
) -> None:
    """Add one audit row for one changed entity. Never commits.

    The caller's transaction owns the row, so a failed request leaves no audit
    traces (spec 5.3).
    """
    context = get_request_context()
    actor = context.actor if context is not None else None
    session.add(
        AuditLog(
            actor_type=actor.actor_type if actor is not None else "system",
            actor_id=actor.actor_id if actor is not None else None,
            workspace_id=_as_uuid(workspace_id),
            project_id=_as_uuid(project_id),
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id is not None else None,
            action=action,
            changes=diff_changes(before, after),
            request_id=context.request_id if context is not None else None,
            ip=context.ip if context is not None else None,
            user_agent=context.user_agent if context is not None else None,
        )
    )


def _workspace_by_slug(session: Session, slug: str) -> Workspace:
    workspace = session.scalars(
        select(Workspace).where(Workspace.slug == slug)
    ).one_or_none()
    if workspace is None:
        raise AppError(ErrorCode.NOT_FOUND)
    return workspace


def _visible_workspace(session: Session, actor: Actor, slug: str) -> Workspace:
    workspace = _workspace_by_slug(session, slug)
    if not session.scalar(select(has_visible_audit_access(actor, workspace.id))):
        raise AppError(ErrorCode.NOT_FOUND)
    return workspace


def _workspace_ids(slug: str):
    return select(Workspace.id).where(
        Workspace.slug == slug if "\x00" not in slug else false()
    )


def _filtered_logs(actor: Actor, filters: AuditFilters, workspace_id: UUID | None):
    conditions = [visible_audit(actor, workspace_id)]
    if filters.actor_id is not None:
        conditions.append(AuditLog.actor_id == filters.actor_id)
    if filters.actor_type is not None:
        conditions.append(AuditLog.actor_type == filters.actor_type)
    if filters.resource_type is not None:
        conditions.append(AuditLog.resource_type == filters.resource_type)
    if filters.occurred_from is not None:
        conditions.append(AuditLog.occurred_at >= filters.occurred_from)
    if filters.occurred_to is not None:
        conditions.append(AuditLog.occurred_at <= filters.occurred_to)
    if filters.request_id is not None:
        conditions.append(
            AuditLog.request_id == filters.request_id
            if "\x00" not in filters.request_id
            else false()
        )
    if filters.instance_only:
        conditions.extend(
            (AuditLog.workspace_id.is_(None), AuditLog.project_id.is_(None))
        )
    if filters.workspace is not None:
        conditions.append(AuditLog.workspace_id.in_(_workspace_ids(filters.workspace)))
    if filters.project is not None:
        project_conditions = [
            Project.key == filters.project if "\x00" not in filters.project else false()
        ]
        if workspace_id is not None:
            project_conditions.append(Project.workspace_id == workspace_id)
            project_conditions.append(visible_projects(actor, workspace_id))
        elif filters.workspace is not None:
            project_conditions.append(
                Project.workspace_id.in_(_workspace_ids(filters.workspace))
            )
        conditions.append(
            AuditLog.project_id.in_(select(Project.id).where(*project_conditions))
        )
    return conditions


def _encode_cursor(value: str) -> str:
    return base64.urlsafe_b64encode(value.encode()).decode().rstrip("=")


def _decode_cursor(cursor: str, kind: str) -> list[str]:
    try:
        if not cursor or len(cursor) > 512:
            raise ValueError
        encoded = cursor + "=" * (-len(cursor) % 4)
        value = base64.b64decode(encoded, altchars=b"-_", validate=True).decode()
        parts = value.split("|")
        if parts[0] != kind:
            raise ValueError
        return parts
    except (ValueError, UnicodeError, binascii.Error) as exc:
        raise AppError(ErrorCode.BAD_REQUEST) from exc


def _log_cursor(cursor: str) -> tuple[datetime, UUID]:
    parts = _decode_cursor(cursor, "log")
    try:
        if len(parts) != 3:
            raise ValueError
        occurred_at = datetime.fromisoformat(parts[1])
        audit_id = UUID(parts[2])
        if occurred_at.utcoffset() is None:
            raise ValueError
        return occurred_at, audit_id
    except ValueError as exc:
        raise AppError(ErrorCode.BAD_REQUEST) from exc


def _role_ids_in_changes(changes: Any) -> set[UUID]:
    found: set[UUID] = set()
    if isinstance(changes, dict):
        for key, value in changes.items():
            if key == "role_id":
                values = value.values() if isinstance(value, dict) else (value,)
                for candidate in values:
                    if candidate is not None:
                        try:
                            found.add(UUID(str(candidate)))
                        except ValueError:
                            pass
            else:
                found.update(_role_ids_in_changes(value))
    elif isinstance(changes, list):
        for value in changes:
            found.update(_role_ids_in_changes(value))
    return found


def _names(session: Session, rows: list[AuditLog]) -> dict[str, str]:
    user_ids = {row.actor_id for row in rows if row.actor_id is not None}
    workspace_ids = {row.workspace_id for row in rows if row.workspace_id is not None}
    project_ids = {row.project_id for row in rows if row.project_id is not None}
    role_ids: set[UUID] = set()

    for row in rows:
        role_ids.update(_role_ids_in_changes(row.changes))
        if row.resource_id is None:
            continue
        try:
            resource_id = UUID(row.resource_id)
        except ValueError:
            if row.resource_type == "role_grant":
                try:
                    role_ids.add(UUID(row.resource_id.split(":", 1)[0]))
                except ValueError:
                    pass
            continue
        if row.resource_type in ("user", "workspace_membership", "project_membership"):
            user_ids.add(resource_id)
        elif row.resource_type == "workspace":
            workspace_ids.add(resource_id)
        elif row.resource_type == "project":
            project_ids.add(resource_id)
        elif row.resource_type == "role":
            role_ids.add(resource_id)

    user_names = dict(
        session.execute(
            select(AppUser.id, AppUser.name).where(AppUser.id.in_(user_ids))
        ).all()
    )
    workspace_names = dict(
        session.execute(
            select(Workspace.id, Workspace.name).where(Workspace.id.in_(workspace_ids))
        ).all()
    )
    project_names = dict(
        session.execute(
            select(Project.id, Project.name).where(Project.id.in_(project_ids))
        ).all()
    )

    role_names = {
        str(identifier): name
        for identifier, name in session.execute(
            select(Role.id, Role.name).where(Role.id.in_(role_ids))
        )
    }
    # Role references outlive their rows; recover names only for IDs in this page.
    history = session.execute(
        select(AuditLog.resource_id, AuditLog.changes)
        .where(
            AuditLog.resource_type == "role",
            AuditLog.resource_id.in_([str(role_id) for role_id in role_ids]),
            AuditLog.workspace_id.in_(workspace_ids),
        )
        .order_by(AuditLog.occurred_at.desc(), AuditLog.id.desc())
    )
    for resource_id, changes in history:
        name_change = changes.get("name")
        if isinstance(name_change, dict):
            name = name_change.get("after") or name_change.get("before")
            if name is not None:
                role_names.setdefault(resource_id, name)
    # An id without a name (a row removed outside the API) must not fail the page;
    # the FE and the CSV fall back to the id itself.
    missing = {
        "user": len(user_ids.difference(user_names)),
        "workspace": len(workspace_ids.difference(workspace_names)),
        "project": len(project_ids.difference(project_names)),
        "role": len({str(role_id) for role_id in role_ids}.difference(role_names)),
    }
    missing = {kind: count for kind, count in missing.items() if count}
    if missing:
        logger.warning(
            "audit page has ids without names",
            extra={"context": {"missing": missing}},
        )

    names = {
        str(identifier): name
        for group in (user_names, workspace_names, project_names)
        for identifier, name in group.items()
    }
    names.update(role_names)
    return names


def _log_read(row: AuditLog, request_count: int) -> AuditLogRead:
    return AuditLogRead(
        id=row.id,
        occurred_at=row.occurred_at,
        actor_type=row.actor_type,
        actor_id=row.actor_id,
        workspace_id=row.workspace_id,
        project_id=row.project_id,
        resource_type=row.resource_type,
        resource_id=row.resource_id,
        action=row.action,
        changes=row.changes,
        request_id=row.request_id,
        request_count=request_count,
        ip=row.ip,
        user_agent=row.user_agent,
    )


def _list_logs(
    session: Session,
    actor: Actor,
    pagination: CursorParams,
    filters: AuditFilters,
    workspace_id: UUID | None,
) -> AuditLogList:
    conditions = _filtered_logs(actor, filters, workspace_id)
    request_group = (
        AuditLog.request_id,
        case((AuditLog.request_id.is_(None), AuditLog.id), else_=None),
    )
    grouped = (
        select(
            AuditLog.id.label("audit_id"),
            func.count(AuditLog.id)
            .over(partition_by=request_group)
            .label("request_count"),
            func.row_number()
            .over(
                partition_by=request_group,
                order_by=(AuditLog.occurred_at.desc(), AuditLog.id.desc()),
            )
            .label("group_order"),
        )
        .where(*conditions)
        .subquery()
    )
    statement = (
        select(AuditLog, grouped.c.request_count)
        .join(grouped, grouped.c.audit_id == AuditLog.id)
        .where(grouped.c.group_order == 1)
    )
    if pagination.cursor is not None:
        occurred_at, audit_id = _log_cursor(pagination.cursor)
        statement = statement.where(
            tuple_(AuditLog.occurred_at, AuditLog.id) < tuple_(occurred_at, audit_id)
        )
    rows = session.execute(
        statement.order_by(AuditLog.occurred_at.desc(), AuditLog.id.desc()).limit(
            pagination.limit + 1
        )
    ).all()
    has_more = len(rows) > pagination.limit
    page = rows[: pagination.limit]
    next_cursor = None
    if has_more and page:
        last = page[-1][0]
        next_cursor = _encode_cursor(f"log|{last.occurred_at.isoformat()}|{last.id}")

    page_groups = [
        row.request_id if row.request_id is not None else row.id for row, _ in page
    ]
    request_ids = {row.request_id for row, _ in page if row.request_id is not None}
    individual_ids = {row.id for row, _ in page if row.request_id is None}
    group_counts = {
        row.request_id if row.request_id is not None else row.id: count
        for row, count in page
    }
    all_page_rows = session.scalars(
        select(AuditLog)
        .where(
            *conditions,
            or_(
                AuditLog.request_id.in_(request_ids),
                and_(
                    AuditLog.request_id.is_(None),
                    AuditLog.id.in_(individual_ids),
                ),
            ),
        )
        .order_by(AuditLog.occurred_at.desc(), AuditLog.id.desc())
    ).all()
    rows_by_group = {}
    for row in all_page_rows:
        group = row.request_id if row.request_id is not None else row.id
        rows_by_group.setdefault(group, []).append(row)
    audit_rows = [row for group in page_groups for row in rows_by_group[group]]
    return AuditLogList(
        items=[
            _log_read(
                row,
                group_counts[row.request_id if row.request_id is not None else row.id],
            )
            for row in audit_rows
        ],
        names=_names(session, audit_rows),
        next_cursor=next_cursor,
    )


def list_workspace_audit_logs(
    session: Session,
    actor: Actor,
    workspace_slug: str,
    pagination: CursorParams,
    filters: AuditFilters,
) -> AuditLogList:
    workspace = _visible_workspace(session, actor, workspace_slug)
    return _list_logs(session, actor, pagination, filters, workspace.id)


def list_instance_audit_logs(
    session: Session,
    actor: Actor,
    pagination: CursorParams,
    filters: AuditFilters,
) -> AuditLogList:
    return _list_logs(session, actor, pagination, filters, None)


def _uuid_or_none(value: str) -> UUID | None:
    try:
        return UUID(value)
    except ValueError:
        return None


def _actor_cursor(cursor: str) -> tuple[str, str]:
    parts = _decode_cursor(cursor, "actor")
    if (
        len(parts) != 3
        or parts[1] not in ("agent", "system", "user")
        or (parts[2] != "-" and _uuid_or_none(parts[2]) is None)
    ):
        raise AppError(ErrorCode.BAD_REQUEST)
    return parts[1], "" if parts[2] == "-" else parts[2]


def _list_actors(
    session: Session,
    actor: Actor,
    pagination: CursorParams,
    workspace_id: UUID | None,
    workspace_slug: str | None,
) -> AuditActorList:
    conditions = [visible_audit(actor, workspace_id)]
    if workspace_slug is not None:
        conditions.append(AuditLog.workspace_id.in_(_workspace_ids(workspace_slug)))
    actors = (
        select(AuditLog.actor_type, AuditLog.actor_id)
        .where(*conditions)
        .group_by(AuditLog.actor_type, AuditLog.actor_id)
        .subquery()
    )
    actor_id_text = func.coalesce(cast(actors.c.actor_id, String), "")
    statement = select(actors.c.actor_type, actors.c.actor_id, AppUser.name).outerjoin(
        AppUser, AppUser.id == actors.c.actor_id
    )
    if pagination.cursor is not None:
        actor_type, actor_id = _actor_cursor(pagination.cursor)
        statement = statement.where(
            or_(
                actors.c.actor_type > actor_type,
                and_(
                    actors.c.actor_type == actor_type,
                    actor_id_text > actor_id,
                ),
            )
        )
    rows = session.execute(
        statement.order_by(actors.c.actor_type, actor_id_text).limit(
            pagination.limit + 1
        )
    ).all()
    has_more = len(rows) > pagination.limit
    page = rows[: pagination.limit]
    items = []
    for actor_type, actor_id, name in page:
        if actor_type == "system":
            name = "System"
        elif name is None:
            name = str(actor_id)
        items.append(
            AuditActorRead(actor_type=actor_type, actor_id=actor_id, name=name)
        )
    next_cursor = None
    if has_more and page:
        last = items[-1]
        actor_id = str(last.actor_id) if last.actor_id is not None else "-"
        next_cursor = _encode_cursor(f"actor|{last.actor_type}|{actor_id}")
    return AuditActorList(items=items, next_cursor=next_cursor)


def list_workspace_audit_actors(
    session: Session,
    actor: Actor,
    workspace_slug: str,
    pagination: CursorParams,
) -> AuditActorList:
    workspace = _visible_workspace(session, actor, workspace_slug)
    return _list_actors(session, actor, pagination, workspace.id, None)


def list_instance_audit_actors(
    session: Session,
    actor: Actor,
    pagination: CursorParams,
    workspace_slug: str | None,
) -> AuditActorList:
    return _list_actors(session, actor, pagination, None, workspace_slug)


# Rows per query while streaming an export. Tests lower it to exercise the
# multi-batch path, so it stays a module constant rather than a literal.
CSV_BATCH_SIZE = 500

CSV_COLUMNS = (
    "id",
    "occurred_at",
    "actor_type",
    "actor_id",
    "actor_name",
    "workspace_id",
    "workspace_name",
    "project_id",
    "project_name",
    "action",
    "resource_type",
    "resource_id",
    "resource_name",
    "changes",
    "request_id",
    "ip",
    "user_agent",
)

# A cell starting with one of these would run as a formula in Excel/LibreOffice.
_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r", "\n")
# Excel with a `;` list separator starts a new cell here, so the guard must too.
_FORMULA_AFTER_SEPARATOR = re.compile(r'([;\t\r\n][ "]*)([=+\-@])')

_connection_slot = contextlib.asynccontextmanager(limit_connections)


def _csv_cell(value: Any) -> str:
    """One cell: blank for null, and `'` before anything Excel would execute.

    Names, user agents and request ids come from callers, so the guard lives
    here and applies to every column.
    """
    if value is None:
        text = ""
    elif isinstance(value, str):
        text = value
    elif isinstance(value, datetime):
        text = value.isoformat()
    elif isinstance(value, dict | list):
        text = json.dumps(value, ensure_ascii=False)
    else:
        text = str(value)
    text = _FORMULA_AFTER_SEPARATOR.sub(r"\1'\2", text)
    if text.startswith(_FORMULA_STARTS):
        return "'" + text
    return text


def _name_of(names: dict[str, str], identifier: Any) -> str | None:
    if identifier is None:
        return None
    return names.get(str(identifier), str(identifier))


def _resource_name(row: AuditLog, names: dict[str, str]) -> str | None:
    if row.resource_id is None:
        return None
    if row.resource_type == "role_grant":
        return _name_of(names, row.resource_id.split(":", 1)[0])
    if row.resource_type in (
        "user",
        "workspace_membership",
        "project_membership",
        "workspace",
        "project",
        "role",
    ):
        return _name_of(names, row.resource_id)
    return None


def _csv_row(row: AuditLog, names: dict[str, str]) -> list[str]:
    actor_name = (
        "System" if row.actor_type == "system" else _name_of(names, row.actor_id)
    )
    return [
        _csv_cell(row.id),
        _csv_cell(row.occurred_at),
        _csv_cell(row.actor_type),
        _csv_cell(row.actor_id),
        _csv_cell(actor_name),
        _csv_cell(row.workspace_id),
        _csv_cell(_name_of(names, row.workspace_id)),
        _csv_cell(row.project_id),
        _csv_cell(_name_of(names, row.project_id)),
        _csv_cell(row.action),
        _csv_cell(row.resource_type),
        _csv_cell(row.resource_id),
        _csv_cell(_resource_name(row, names)),
        _csv_cell(row.changes),
        _csv_cell(row.request_id),
        _csv_cell(row.ip),
        _csv_cell(row.user_agent),
    ]


def _csv_document(header: bool, rows: list[list[str]]) -> bytes:
    # Excel needs the BOM to read UTF-8; only the first chunk carries it.
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    if header:
        writer.writerow(CSV_COLUMNS)
    writer.writerows(rows)
    text = buffer.getvalue()
    return codecs.BOM_UTF8 + text.encode() if header else text.encode()


def _csv_rows(
    session: Session,
    actor: Actor,
    filters: AuditFilters,
    workspace_id: UUID | None,
    after: tuple[datetime, UUID] | None,
) -> tuple[list[AuditLog], dict[str, str], bool]:
    """One keyset page; `_filtered_logs` runs again so a revoked grant drops out."""
    statement = select(AuditLog).where(*_filtered_logs(actor, filters, workspace_id))
    if after is not None:
        statement = statement.where(
            tuple_(AuditLog.occurred_at, AuditLog.id) < tuple_(*after)
        )
    fetched = list(
        session.scalars(
            statement.order_by(AuditLog.occurred_at.desc(), AuditLog.id.desc()).limit(
                CSV_BATCH_SIZE + 1
            )
        )
    )
    page = fetched[:CSV_BATCH_SIZE]
    return page, _names(session, page) if page else {}, len(fetched) > CSV_BATCH_SIZE


def _csv_page(
    session: Session,
    actor: Actor,
    filters: AuditFilters,
    workspace_id: UUID | None,
    after: tuple[datetime, UUID] | None,
    *,
    header: bool,
) -> tuple[bytes, tuple[datetime, UUID] | None]:
    page, names, has_more = _csv_rows(session, actor, filters, workspace_id, after)
    body = _csv_document(header, [_csv_row(row, names) for row in page])
    cursor = (page[-1].occurred_at, page[-1].id) if has_more else None
    return body, cursor


def _csv_page_in_new_session(
    actor: Actor,
    filters: AuditFilters,
    workspace_id: UUID | None,
    after: tuple[datetime, UUID],
) -> tuple[bytes, tuple[datetime, UUID] | None]:
    """Read one later CSV page after rechecking the caller in a fresh session.

    A missing or non-active user, or a godmode change since the request began,
    raises so a 200 stream is cut off rather than looking complete. The session
    token is intentionally not rechecked: logout does not stop a running export.
    """
    with SessionLocal() as session:
        user = session.get(AppUser, actor.id)
        if (
            user is None
            or user.status != "active"
            or user.is_godmode != actor.is_godmode
        ):
            raise RuntimeError("CSV caller access changed during the export")
        return _csv_page(session, actor, filters, workspace_id, after, header=False)


async def _csv_later_pages(
    actor: Actor,
    filters: AuditFilters,
    workspace_id: UUID | None,
    after: tuple[datetime, UUID] | None,
) -> AsyncIterator[bytes]:
    while after is not None:
        # A slot is held for the read only: a slow client between batches keeps
        # neither a connection nor a pool slot (the pool has 15).
        async with _connection_slot():
            body, after = await anyio.to_thread.run_sync(
                functools.partial(
                    _csv_page_in_new_session, actor, filters, workspace_id, after
                )
            )
        if body:
            yield body


def _csv_stream(
    first: bytes,
    actor: Actor,
    filters: AuditFilters,
    workspace_id: UUID | None,
    after: tuple[datetime, UUID] | None,
) -> AsyncIterator[bytes]:
    async def body() -> AsyncIterator[bytes]:
        yield first
        async for chunk in _csv_later_pages(actor, filters, workspace_id, after):
            yield chunk

    return body()


def _start_csv(
    session: Session,
    actor: Actor,
    filters: AuditFilters,
    workspace_id: UUID | None,
) -> AsyncIterator[bytes]:
    # The first page uses the request session so a 404 or a database error is
    # still a JSON response with the right status.
    first, after = _csv_page(session, actor, filters, workspace_id, None, header=True)
    return _csv_stream(first, actor, filters, workspace_id, after)


def workspace_audit_csv(
    session: Session,
    actor: Actor,
    workspace_slug: str,
    filters: AuditFilters,
) -> AsyncIterator[bytes]:
    workspace = _visible_workspace(session, actor, workspace_slug)
    return _start_csv(session, actor, filters, workspace.id)


def instance_audit_csv(
    session: Session, actor: Actor, filters: AuditFilters
) -> AsyncIterator[bytes]:
    return _start_csv(session, actor, filters, None)
