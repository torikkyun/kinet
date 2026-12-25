"""Pure work item rules: no session, no clock. Service code passes the values in."""

import re
import unicodedata
from collections.abc import Iterable
from datetime import datetime
from typing import Any
from uuid import UUID

from src.modules.access import policy
from src.modules.work_items.schemas import WorkItemCan

# Spec 3.1: the six states every project starts with, in this order.
DEFAULT_STATES = (
    ("Backlog", "backlog"),
    ("Todo", "unstarted"),
    ("In Progress", "started"),
    ("In Review", "started"),
    ("Done", "completed"),
    ("Canceled", "canceled"),
)

# Contract (docs/api-contract.md, "Work item"): the field groups of a work item
# update. Every field of WorkItemUpdate must appear here (unit test).
FIELD_GROUP_OF = {
    "title": "content",
    "description": "content",
    "state_id": "state",
    "priority": "schedule",
    "start_date": "schedule",
    "due_date": "schedule",
    "estimate": "schedule",
    "assignee_id": "assignment",
    "label_ids": "classification",
    "parent_key": "structure",
}
FIELD_GROUPS = (
    "content",
    "state",
    "schedule",
    "assignment",
    "classification",
    "structure",
)

_ITEM_KEY = re.compile(r"([A-Z][A-Z0-9]{1,9})-([1-9][0-9]{0,8})")
_NUMBER = re.compile(r"[1-9][0-9]{0,8}")

# (created_by_id, assignee_id) of one item: the two people a scope can name.
Holders = tuple[UUID, UUID | None]


def has_required_states(categories: Iterable[str]) -> bool:
    """A project needs a backlog or unstarted state and a completed state."""
    found = set(categories)
    return bool(found & {"backlog", "unstarted"}) and "completed" in found


def completed_at_after_move(
    from_category: str, to_category: str, current: Any, now: datetime
) -> Any:
    """`completed_at` of an item that moves between states.

    Entering `completed` stamps now, leaving it clears, and moving between two
    `completed` states keeps the stamp. `current` may be a SQL column expression.
    """
    if to_category != "completed":
        return None
    if from_category == "completed":
        return current
    return now


def item_number(item_key: str, project_key: str) -> int | None:
    """The number of `KIN-12` when the prefix is this project's key, else None."""
    match = _ITEM_KEY.fullmatch(item_key)
    if match is None or match.group(1) != project_key:
        return None
    return int(match.group(2))


def search_number(term: str, project_key: str) -> int | None:
    """The number a search term names: `12` or `KIN-12`. Anything else names none."""
    if _NUMBER.fullmatch(term):
        return int(term)
    return item_number(term, project_key)


def search_text(term: str) -> str:
    """NFC and trimmed, as titles are stored. Empty means no title search."""
    return unicodedata.normalize("NFC", term).strip()


def escape_like(text: str) -> str:
    """Escape LIKE wildcards; the caller uses backslash as the escape character."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def link_type_seen_from(stored: str, is_source: bool) -> str:
    """`blocks` is stored once: the item at the source blocks the target."""
    if stored == "relates":
        return "relates"
    return "blocks" if is_source else "blocked_by"


def item_relations(actor_id: UUID, created_by_id: UUID, assignee_id: UUID | None):
    """The scopes that apply to this caller and item. `all` always applies, and
    `own` and `assigned` each apply only when they hold. An item that is both is
    checked once per relation (spec 3.3)."""
    relations = ["all"]
    if created_by_id == actor_id:
        relations.append("own")
    if assignee_id is not None and assignee_id == actor_id:
        relations.append("assigned")
    return tuple(relations)


def _allowed(
    grants: Iterable[policy.GrantLike],
    action: str,
    relations: tuple[str, ...],
    field_groups: tuple[str, ...] = (),
    resource: str = "work_item",
) -> bool:
    # Only callers that already proved the item readable reach here. The
    # parent and the far end of a structure change are checked by their own
    # routes, so both flags are set here and `structure` stays decided by grant.
    grants = tuple(grants)
    return any(
        policy.is_allowed(
            grants,
            resource,
            action,
            scope=scope,
            field_groups=field_groups,
            parent_work_item_readable=True,
            linked_work_items_readable=True,
        )
        for scope in relations
    )


def delete_skips_children(
    grants: Iterable[policy.GrantLike], godmode: bool = False
) -> bool:
    """With read and delete both at scope `all` every child is readable and
    deletable too, so the child query is not needed (K26)."""
    grants = tuple(grants)
    return godmode or (
        policy.is_allowed(grants, "work_item", "read", scope="all")
        and policy.is_allowed(grants, "work_item", "delete", scope="all")
    )


def _deletable(
    grants: tuple[policy.GrantLike, ...],
    actor_id: UUID,
    holders: Holders,
    children: Iterable[Holders],
) -> bool:
    relations = item_relations(actor_id, *holders)
    if not (
        _allowed(grants, "read", relations) and _allowed(grants, "delete", relations)
    ):
        return False
    if delete_skips_children(grants):
        return True
    # Spec 3.8: every child not yet deleted must be readable and deletable too.
    return all(
        _allowed(grants, "read", child_relations)
        and _allowed(grants, "delete", child_relations)
        for child_relations in (item_relations(actor_id, *child) for child in children)
    )


def update_groups(
    grants: Iterable[policy.GrantLike],
    actor_id: UUID,
    holders: Holders,
    *,
    godmode: bool = False,
) -> list[str]:
    """Field groups the caller may change on this item, in contract order.
    Judged on the stored holders, before the request's new values (K19)."""
    if godmode:
        return list(FIELD_GROUPS)
    grants = tuple(grants)
    relations = item_relations(actor_id, *holders)
    return [
        group
        for group in FIELD_GROUPS
        if _allowed(grants, "update", relations, (group,))
    ]


def forbidden_fields(
    allowed_groups: Iterable[str], sent_fields: Iterable[str]
) -> list[str]:
    """Sent fields whose group is not allowed, sorted for the error params."""
    allowed = frozenset(allowed_groups)
    return sorted(
        field for field in sent_fields if FIELD_GROUP_OF[field] not in allowed
    )


def can_read(
    grants: Iterable[policy.GrantLike],
    actor_id: UUID,
    holders: Holders,
    *,
    godmode: bool = False,
) -> bool:
    """The caller still reads this item (checked again after a write)."""
    return godmode or _allowed(
        tuple(grants), "read", item_relations(actor_id, *holders)
    )


def can_assign(grants: Iterable[policy.GrantLike]) -> bool:
    """Spec 3.5: create, or update with the assignment group, at any scope."""
    return any(
        grant.resource == "work_item"
        and (
            grant.action == "create"
            or (
                grant.action == "update"
                and (not grant.field_groups or "assignment" in grant.field_groups)
            )
        )
        for grant in grants
    )


def item_can(
    grants: Iterable[policy.GrantLike],
    actor_id: UUID,
    holders: Holders,
    children: Iterable[Holders],
    *,
    godmode: bool = False,
    archived: bool = False,
) -> WorkItemCan:
    """The `can` block of one item the caller reads (K26).

    `children` is the holders of each child not deleted; it is only read when
    `delete_skips_children` is false, so the caller may pass an empty list
    otherwise. An archived workspace or project allows nothing (spec 3.9).
    """
    if archived:
        return WorkItemCan()
    update = update_groups(grants, actor_id, holders, godmode=godmode)
    if godmode:
        return WorkItemCan(update=update, delete=True, comment=True)
    grants = tuple(grants)
    return WorkItemCan(
        update=update,
        delete=_deletable(grants, actor_id, holders, children),
        # Comments sit on any item the caller reads; `create` has scope all only.
        comment=_allowed(grants, "create", ("all",), resource="comment"),
    )
