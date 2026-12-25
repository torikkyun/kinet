"""M2 slice 3 part C: the work item permission matrix (spec 3.3, 3.4, 3.8, 3.11).

Every expected outcome below is written from the spec here. None of it calls
`src/modules/work_items/rules.py`, so a wrong rule shows up as a mismatch.

Dimensions: level (workspace role or project override), read scope, update
scope, update field groups, and the caller's relation to the item (created it,
is assigned to it, both, neither).

Route gate (access.deps.Can with any_scope): a caller with no grant of the pair
at any scope gets 403 for every item, hidden or not, before the item is looked
up. Only a grant that exists but does not cover the item gives 404.
"""

from uuid import uuid4

import pytest
from sqlalchemy import select

from src.core.time import utcnow
from src.modules.access.models import Role, RoleGrant
from src.modules.work_items.models import State, WorkItem
from src.modules.work_items.service import seed_project_states
from src.modules.workspaces.models import (
    Project,
    ProjectMembership,
    Workspace,
    WorkspaceMembership,
)
from tests.integration.test_workspace_project_routes import _login, _user_session

GROUPS = ("content", "state", "schedule", "assignment", "classification", "structure")
# Field name sent for each group, and the field the 403 lists.
FIELD_OF = {
    "content": "title",
    "state": "state_id",
    "schedule": "priority",
    "assignment": "assignee_id",
    "classification": "label_ids",
    "structure": "parent_key",
}
# (the caller created the item, the caller is assigned to it)
RELATIONS = {
    "neither": (False, False),
    "created": (True, False),
    "assigned": (False, True),
    "both": (True, True),
}
SCOPES = (None, "all", "own", "assigned")


def _covers(scope, created, assigned) -> bool:
    """Spec 3.3: `all` covers every item; `own` only what the caller created;
    `assigned` only what is assigned to the caller. No grant covers nothing."""
    if scope == "all":
        return True
    if scope == "own":
        return created
    if scope == "assigned":
        return assigned
    return False


def _expected_update(read, update, groups, relation) -> dict:
    """Outcome of a PATCH per group, and the `can.update` list of the item."""
    created, assigned = RELATIONS[relation]
    if update is None:
        # The gate: no update grant at any scope.
        outcome = {g: (403, "FORBIDDEN") for g in GROUPS}
        return {"outcome": outcome, "can_update": set()}
    if not _covers(read, created, assigned):
        return {
            "outcome": {g: (404, "NOT_FOUND") for g in GROUPS},
            "can_update": set(),
        }
    allowed = {
        g
        for g in GROUPS
        if _covers(update, created, assigned) and (not groups or g in groups)
    }
    outcome = {}
    for group in GROUPS:
        if group in allowed:
            outcome[group] = (
                (501, "NOT_IMPLEMENTED") if group == "structure" else (200, None)
            )
        elif allowed:
            outcome[group] = (403, "WORK_ITEM_FIELD_FORBIDDEN")
        else:
            outcome[group] = (403, "FORBIDDEN")
    return {"outcome": outcome, "can_update": allowed}


def _payload(group, done_state_id):
    return {
        "content": {"title": "Matrix changed"},
        "state": {"state_id": str(done_state_id)},
        "schedule": {"priority": "high"},
        "assignment": {"assignee_id": None},
        "classification": {"label_ids": []},
        "structure": {"parent_key": None},
    }[group]


class _World:
    """One workspace and project; two other members who are never the caller."""

    def __init__(self, session):
        self.session = session
        self.slug = f"m2c-{uuid4().hex[:10]}"
        self.workspace = Workspace(name="Matrix", slug=self.slug)
        session.add(self.workspace)
        session.flush()
        self.project = Project(workspace_id=self.workspace.id, key="KIN", name="Kinet")
        session.add(self.project)
        session.flush()
        seed_project_states(session, self.project)
        self.states = {
            state.name: state
            for state in session.scalars(
                select(State).where(State.project_id == self.project.id)
            )
        }
        self.other, _ = _user_session(session)
        self.second, _ = _user_session(session)
        for user in (self.other, self.second):
            session.add(
                WorkspaceMembership(user_id=user.id, workspace_id=self.workspace.id)
            )
        session.commit()
        self.next_number = 1

    def caller(self, level, read, update, groups, delete=None):
        """A new member whose only grants are these; `level` says where they sit."""
        session = self.session
        grants = [("project", "read", "all", ())]
        if read is not None:
            grants.append(("work_item", "read", read, ()))
        if update is not None:
            grants.append(("work_item", "update", update, tuple(groups)))
        if delete is not None:
            grants.append(("work_item", "delete", delete, ()))
        role = Role(workspace_id=self.workspace.id, name=f"role-{uuid4().hex[:8]}")
        session.add(role)
        session.flush()
        session.add_all(
            [
                RoleGrant(
                    role_id=role.id,
                    resource=resource,
                    action=action,
                    scope=scope,
                    field_groups=list(fields),
                )
                for resource, action, scope, fields in grants
            ]
        )
        user, token = _user_session(session)
        session.flush()
        if level == "workspace":
            session.add(
                WorkspaceMembership(
                    user_id=user.id, workspace_id=self.workspace.id, role_id=role.id
                )
            )
        else:
            session.add(
                WorkspaceMembership(
                    user_id=user.id, workspace_id=self.workspace.id, role_id=None
                )
            )
            session.flush()
            session.add(
                ProjectMembership(
                    user_id=user.id,
                    project_id=self.project.id,
                    workspace_id=self.workspace.id,
                    role_id=role.id,
                )
            )
        session.commit()
        return user, token

    def item(self, caller, relation, *, parent=None, deleted=False):
        created_by_caller, assigned_to_caller = RELATIONS[relation]
        creator = caller if created_by_caller else self.other
        assignee = caller if assigned_to_caller else self.second
        number = self.next_number
        self.next_number += 1
        item = WorkItem(
            project_id=self.project.id,
            number=number,
            title=f"Item {number}",
            state_id=self.states["Todo"].id,
            created_by_id=creator.id,
            assignee_id=assignee.id,
            parent_id=parent.id if parent is not None else None,
            deleted_at=utcnow() if deleted else None,
            deletion_id=uuid4() if deleted else None,
        )
        self.session.add(item)
        self.session.commit()
        return item

    def key(self, item) -> str:
        return f"KIN-{item.number}"

    def base(self) -> str:
        return f"/api/v1/workspaces/{self.slug}/projects/KIN/work-items"

    def row(self, item):
        self.session.expire_all()
        row = self.session.get(WorkItem, item.id)
        return (row.title, row.priority, row.assignee_id, row.state_id, row.parent_id)


@pytest.mark.parametrize("level", ["workspace", "project"])
@pytest.mark.parametrize("read", SCOPES)
def test_update_matrix_matches_the_spec(client, db_session, level, read):
    """For every update scope and group set, `can.update` lists the groups the
    spec allows, and a PATCH of each group gets the expected status and code.
    Nothing changes on any refused request."""
    world = _World(db_session)
    done = world.states["Done"].id
    update_cases = [(None, ())] + [
        (scope, groups)
        for scope in ("all", "own", "assigned")
        for groups in [()] + [(group,) for group in GROUPS]
    ]
    for update, groups in update_cases:
        user, token = world.caller(level, read, update, groups)
        _login(client, token)
        statics = {rel: world.item(user, rel) for rel in RELATIONS}

        if read is None:
            assert client.get(world.base()).status_code == 403
        else:
            listed = {item["key"] for item in client.get(world.base()).json()["items"]}
            for relation, item in statics.items():
                readable = _covers(read, *RELATIONS[relation])
                assert (world.key(item) in listed) == readable, (
                    level,
                    read,
                    update,
                    groups,
                    relation,
                )
                response = client.get(f"{world.base()}/{world.key(item)}")
                assert response.status_code == (200 if readable else 404)
                if readable:
                    expected = _expected_update(read, update, groups, relation)
                    assert (
                        set(response.json()["can"]["update"]) == expected["can_update"]
                    ), (level, read, update, groups, relation)

        for relation in RELATIONS:
            expected = _expected_update(read, update, groups, relation)
            for group in GROUPS:
                # A fresh item per request: an assignment change moves the item
                # out of its relation for later checks.
                item = world.item(user, relation)
                before = world.row(item)
                response = client.patch(
                    f"{world.base()}/{world.key(item)}",
                    json=_payload(group, done),
                )
                status, code = expected["outcome"][group]
                context = (level, read, update, groups, relation, group, response.text)
                assert response.status_code == status, context
                if status != 200:
                    body = response.json()["error"]
                    assert body["code"] == code, context
                    if code == "WORK_ITEM_FIELD_FORBIDDEN":
                        assert body["params"] == {"fields": [FIELD_OF[group]]}, context
                    assert world.row(item) == before, context


@pytest.mark.parametrize("level", ["workspace", "project"])
@pytest.mark.parametrize("read", SCOPES)
def test_no_update_grant_answers_the_same_for_hidden_and_missing(
    client, db_session, level, read
):
    """The gate answers 403 before the item lookup, so a hidden item and a
    missing one get the same answer. Nothing about the item leaks."""
    world = _World(db_session)
    user, token = world.caller(level, read, None, ())
    _login(client, token)
    hidden = world.item(user, "neither")
    before = world.row(hidden)
    missing = f"KIN-{world.next_number + 100}"
    hidden_response = client.patch(
        f"{world.base()}/{world.key(hidden)}", json={"title": "Nope"}
    )
    missing_response = client.patch(f"{world.base()}/{missing}", json={"title": "Nope"})
    assert hidden_response.status_code == missing_response.status_code == 403
    assert hidden_response.json()["error"]["code"] == "FORBIDDEN"
    assert missing_response.json()["error"]["code"] == "FORBIDDEN"
    assert world.row(hidden) == before


CHILDREN = ("none", "same", "other", "deleted")


@pytest.mark.parametrize("delete", SCOPES)
@pytest.mark.parametrize("read", SCOPES)
def test_can_delete_follows_spec_3_8(client, db_session, read, delete):
    """`can.delete` is read and delete on the item, and every live child is too.
    A deleted child does not count. The delete route is still 501, so only the
    `can` flag is checked here."""
    world = _World(db_session)
    user, token = world.caller("workspace", read, None, (), delete=delete)
    _login(client, token)
    for relation in RELATIONS:
        for child in CHILDREN:
            parent = world.item(user, relation)
            live = []
            if child != "none":
                child_relation = relation if child == "same" else "neither"
                world.item(
                    user,
                    child_relation,
                    parent=parent,
                    deleted=child == "deleted",
                )
                if child != "deleted":
                    live.append(child_relation)
            response = client.get(f"{world.base()}/{world.key(parent)}")
            if read is None:
                assert response.status_code == 403
                continue
            readable = _covers(read, *RELATIONS[relation])
            assert response.status_code == (200 if readable else 404), (
                read,
                delete,
                relation,
                child,
            )
            if not readable:
                continue
            expected = _covers(delete, *RELATIONS[relation]) and all(
                _covers(read, *RELATIONS[rel]) and _covers(delete, *RELATIONS[rel])
                for rel in live
            )
            assert response.json()["can"]["delete"] is expected, (
                read,
                delete,
                relation,
                child,
            )
