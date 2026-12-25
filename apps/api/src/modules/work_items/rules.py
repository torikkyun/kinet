"""Pure work item rules: no session, no clock. Service code passes the values in."""

from collections.abc import Iterable
from datetime import datetime
from typing import Any

# Spec 3.1: the six states every project starts with, in this order.
DEFAULT_STATES = (
    ("Backlog", "backlog"),
    ("Todo", "unstarted"),
    ("In Progress", "started"),
    ("In Review", "started"),
    ("Done", "completed"),
    ("Canceled", "canceled"),
)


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
