"""M2 slice 3 part B: create, update, assignees, audit, races (spec 3.4, 3.5, 3.10)."""

import threading
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from src.core.db import SessionLocal
from src.core.time import utcnow
from src.main import app
from src.modules.access.models import Role, RoleGrant
from src.modules.audit.models import AuditLog
from src.modules.identity.models import AppUser
from src.modules.work_items.models import Label, WorkItem
from src.modules.workspaces.models import Project, Workspace, WorkspaceMembership
from tests.integration import test_m2_work_item_reads as reads
from tests.integration.test_access_gate import _interleave_before_workspace_lock
from tests.integration.test_m2_work_item_reads import _as, _base, _project
from tests.integration.test_workspace_project_routes import (
    _ORIGIN,
    _add_member,
    _login,
    _user_session,
)

ALL_GROUPS = [
    "content",
    "state",
    "schedule",
    "assignment",
    "classification",
    "structure",
]
READ = [("project", "read", "all", []), ("work_item", "read", "all", [])]

world = reads.world  # pytest fixture from the reads module


def _grant_role(session, workspace, grants):
    """grants: (resource, action, scope, field_groups) tuples."""
    role = Role(workspace_id=workspace.id, name=f"role-{uuid4().hex[:8]}")
    session.add(role)
    session.flush()
    session.add_all(
        [
            RoleGrant(
                role_id=role.id, resource=r, action=a, scope=s, field_groups=list(g)
            )
            for r, a, s, g in grants
        ]
    )
    session.commit()
    return role


def _user_with(session, world, grants):
    """A new workspace member with these grants: (user id, session token)."""
    workspace = session.scalar(select(Workspace).where(Workspace.slug == world.slug))
    user, token = _user_session(session)
    user_id = user.id
    _add_member(session, user, workspace, _grant_role(session, workspace, grants))
    return user_id, token


def _audit(response) -> list[AuditLog]:
    with SessionLocal() as session:
        return list(
            session.scalars(
                select(AuditLog).where(
                    AuditLog.request_id == response.headers["x-request-id"]
                )
            )
        )


def _item_json(client, world, key):
    return client.get(_base(world) + f"/{key}").json()


def _item_row(world, number):
    with SessionLocal() as session:
        return session.scalar(
            select(WorkItem).where(
                WorkItem.project_id == world.project_id, WorkItem.number == number
            )
        )


# --- create ------------------------------------------------------------------


def test_create_uses_first_backlog_state_and_numbers_past_deleted_items(client, world):
    _as(client, world, "owner")
    response = client.post(_base(world), json={"title": "New one"})
    assert response.status_code == 201, response.text
    body = response.json()
    # KIN-5 is deleted but still counts (K20).
    assert body["key"] == "KIN-6"
    assert body["state"]["category"] == "backlog"
    assert body["can"]["update"] == ALL_GROUPS
    audit = _audit(response)
    assert len(audit) == 1
    assert (audit[0].resource_type, audit[0].action) == ("work_item", "create")
    assert audit[0].changes["number"]["after"] == 6
    assert audit[0].changes["title"]["after"] == "New one"


def test_create_into_completed_state_stamps_completed_at(client, world):
    _as(client, world, "owner")
    body = client.post(
        _base(world), json={"title": "Finished", "state_id": str(world.done_id)}
    ).json()
    assert body["completed_at"] is not None
    assert body["state"]["category"] == "completed"


def test_create_with_foreign_state_or_label_is_404(client, world):
    _as(client, world, "owner")
    assert (
        client.post(
            _base(world), json={"title": "X", "state_id": str(uuid4())}
        ).status_code
        == 404
    )
    response = client.post(
        _base(world), json={"title": "X", "label_ids": [str(uuid4())]}
    )
    assert response.status_code == 404
    assert _item_row(world, 6) is None


def test_create_needs_the_create_grant(client, world, db_session):
    _, token = _user_with(db_session, world, READ)
    _login(client, token)
    response = client.post(_base(world), json={"title": "Nope"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


@pytest.mark.parametrize("scope", ["project", "workspace"])
def test_create_on_archived_project_or_workspace_is_409(
    client, world, db_session, scope
):
    with SessionLocal() as session:
        if scope == "project":
            session.get(Project, world.project_id).archived_at = utcnow()
        else:
            session.scalar(
                select(Workspace).where(Workspace.slug == world.slug)
            ).archived_at = utcnow()
        session.commit()
    _as(client, world, "owner")
    response = client.post(_base(world), json={"title": "Late"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ARCHIVED"
    assert _audit(response) == []


def test_create_with_a_bad_title_is_422(client, world):
    _as(client, world, "owner")
    response = client.post(_base(world), json={"title": "   "})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"


def test_create_assignee_must_be_able_to_take_work(client, world, db_session):
    outsider, _ = _user_session(db_session)
    db_session.commit()
    _as(client, world, "owner")
    response = client.post(
        _base(world), json={"title": "Bad", "assignee_id": str(outsider.id)}
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ASSIGNEE_INVALID"
    assert _item_row(world, 6) is None


def test_create_with_parent_key_is_501_and_saves_nothing(client, world):
    _as(client, world, "owner")
    response = client.post(_base(world), json={"title": "Child", "parent_key": "KIN-3"})
    assert response.status_code == 501
    assert response.json()["error"]["code"] == "NOT_IMPLEMENTED"
    assert _item_row(world, 6) is None


def test_create_returns_the_item_once_even_when_the_creator_cannot_read_it(
    client, world, db_session
):
    _, token = _user_with(
        db_session, world, [*READ, ("work_item", "create", "all", [])]
    )
    _login(client, token)
    response = client.post(_base(world), json={"title": "Not mine to read"})
    assert response.status_code == 201
    assert response.json()["title"] == "Not mine to read"
    assert response.json()["can"] == {"update": [], "delete": False, "comment": False}


# --- update ------------------------------------------------------------------


def test_update_audits_only_the_changed_field(client, world):
    _as(client, world, "owner")
    response = client.patch(_base(world) + "/KIN-1", json={"title": "Renamed"})
    assert response.status_code == 200, response.text
    audit = _audit(response)
    assert len(audit) == 1
    assert audit[0].changes == {"title": {"before": "Alpha login", "after": "Renamed"}}


def test_update_with_the_same_values_writes_nothing(client, world):
    _as(client, world, "owner")
    before = _item_json(client, world, "KIN-1")
    response = client.patch(
        _base(world) + "/KIN-1", json={"title": before["title"], "priority": "high"}
    )
    assert response.status_code == 200
    assert _audit(response) == []
    assert _item_json(client, world, "KIN-1")["updated_at"] == before["updated_at"]


def test_update_with_a_field_outside_the_groups_saves_nothing(
    client, world, db_session
):
    _, token = _user_with(
        db_session, world, [*READ, ("work_item", "update", "all", ["content"])]
    )
    _login(client, token)
    response = client.patch(
        _base(world) + "/KIN-1", json={"title": "X", "priority": "low"}
    )
    assert response.status_code == 403
    assert response.json()["error"] == {
        "code": "WORK_ITEM_FIELD_FORBIDDEN",
        "params": {"fields": ["priority"]},
        "request_id": response.json()["error"]["request_id"],
    }
    assert _audit(response) == []
    assert _item_row(world, 1).title == "Alpha login"


def test_resending_the_old_value_of_a_forbidden_field_is_still_403(
    client, world, db_session
):
    _, token = _user_with(
        db_session, world, [*READ, ("work_item", "update", "all", ["content"])]
    )
    _login(client, token)
    response = client.patch(_base(world) + "/KIN-1", json={"priority": "high"})
    assert response.status_code == 403
    assert response.json()["error"]["params"] == {"fields": ["priority"]}


def test_update_needs_the_update_grant_at_the_item_relation(client, world, db_session):
    # Reads everything, updates only what it created: KIN-2 is someone else's.
    _, token = _user_with(
        db_session, world, [*READ, ("work_item", "update", "own", [])]
    )
    _login(client, token)
    response = client.patch(_base(world) + "/KIN-2", json={"title": "Mine now"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
    assert _item_row(world, 2).title == "Beta report"


def test_assignee_cannot_assign_to_self_to_gain_rights(client, world, db_session):
    # K19: scope assigned is judged on the stored assignee (none here).
    user_id, token = _user_with(
        db_session, world, [*READ, ("work_item", "update", "assigned", [])]
    )
    _login(client, token)
    response = client.patch(_base(world) + "/KIN-3", json={"assignee_id": str(user_id)})
    assert response.status_code == 403
    assert _item_row(world, 3).assignee_id is None


def test_dates_are_checked_on_the_stored_values_merged_with_the_request(client, world):
    _as(client, world, "owner")
    assert (
        client.patch(
            _base(world) + "/KIN-1", json={"start_date": "2026-01-10"}
        ).status_code
        == 200
    )
    response = client.patch(_base(world) + "/KIN-1", json={"due_date": "2026-01-01"})
    assert response.status_code == 422
    assert response.json()["error"]["params"]["errors"] == [
        {"loc": ["body", "due_date"], "type": "value_error"}
    ]
    assert _item_row(world, 1).due_date is None


def test_moving_states_sets_and_clears_completed_at(client, world):
    _as(client, world, "owner")
    done = client.patch(_base(world) + "/KIN-1", json={"state_id": str(world.done_id)})
    assert done.json()["completed_at"] is not None
    back = client.patch(_base(world) + "/KIN-1", json={"state_id": str(world.todo_id)})
    assert back.json()["completed_at"] is None


def test_label_ids_replace_the_whole_set(client, world):
    _as(client, world, "owner")
    response = client.patch(_base(world) + "/KIN-1", json={"label_ids": []})
    assert response.json()["labels"] == []
    audit = _audit(response)
    assert audit[0].changes["label_ids"] == {
        "before": [str(world.label_id)],
        "after": [],
    }


def test_a_label_of_another_project_is_404(client, world, db_session):
    other = Project(
        workspace_id=_project(db_session, world).workspace_id, key="OTH", name="Other"
    )
    db_session.add(other)
    db_session.flush()
    label = Label(project_id=other.id, name="Foreign", color="red")
    db_session.add(label)
    db_session.commit()
    _as(client, world, "owner")
    response = client.patch(
        _base(world) + "/KIN-1", json={"label_ids": [str(label.id)]}
    )
    assert response.status_code == 404


def test_parent_key_is_501_for_anyone_who_may_update(client, world):
    _as(client, world, "owner")
    for body in ({"parent_key": "KIN-3"}, {"parent_key": None}):
        response = client.patch(_base(world) + "/KIN-1", json=body)
        assert response.status_code == 501
        assert response.json()["error"]["code"] == "NOT_IMPLEMENTED"
    assert _item_row(world, 1).parent_id is None


def test_unavailable_assignee_is_kept_until_reassigned(client, world, db_session):
    gone, _ = _user_session(db_session)
    gone_id = gone.id
    db_session.commit()
    _as(client, world, "owner")
    assert (
        client.patch(
            _base(world) + "/KIN-2", json={"assignee_id": str(gone_id)}
        ).status_code
        == 409
    )
    db_session.scalar(
        select(WorkItem).where(
            WorkItem.project_id == world.project_id, WorkItem.number == 2
        )
    ).assignee_id = gone_id
    db_session.commit()
    response = client.patch(_base(world) + "/KIN-2", json={"priority": "high"})
    assert response.status_code == 200
    assert response.json()["assignee"]["available"] is False
    assert (
        client.patch(
            _base(world) + "/KIN-2", json={"assignee_id": str(gone_id)}
        ).status_code
        == 200
    )


def test_item_unreadable_after_the_write_is_returned_once_with_empty_can(
    client, world, db_session
):
    user_id, token = _user_with(
        db_session,
        world,
        [
            ("project", "read", "all", []),
            ("work_item", "read", "assigned", []),
            ("work_item", "update", "all", []),
        ],
    )
    _as(client, world, "owner")
    assert (
        client.patch(
            _base(world) + "/KIN-2", json={"assignee_id": str(user_id)}
        ).status_code
        == 200
    )
    _login(client, token)
    # Dropping the assignment leaves the caller without a way to read KIN-2.
    response = client.patch(_base(world) + "/KIN-2", json={"assignee_id": None})
    assert response.status_code == 200
    assert response.json()["can"] == {"update": [], "delete": False, "comment": False}


@pytest.mark.parametrize("archived", ["project", "workspace"])
def test_update_on_an_archived_project_or_workspace_is_409_and_saves_nothing(
    client, world, db_session, archived
):
    with SessionLocal() as session:
        if archived == "project":
            session.get(Project, world.project_id).archived_at = utcnow()
        else:
            session.scalar(
                select(Workspace).where(Workspace.slug == world.slug)
            ).archived_at = utcnow()
        session.commit()
    _as(client, world, "owner")
    response = client.patch(_base(world) + "/KIN-1", json={"title": "Late"})
    assert response.status_code == 409
    assert _audit(response) == []
    assert _item_json(client, world, "KIN-1")["title"] != "Late"


def test_disabled_assignee_keeps_other_edits_but_cannot_take_new_work(
    client, world, db_session
):
    """A disabled user is not assignable (spec 3.5). Their current items stay
    editable, and resending their id unchanged is allowed."""
    with SessionLocal() as session:
        assignee_id = session.scalar(
            select(WorkItem.assignee_id).where(
                WorkItem.project_id == world.project_id, WorkItem.number == 2
            )
        )
        session.get(AppUser, assignee_id).status = "disabled"
        session.commit()
    _as(client, world, "owner")
    edited = client.patch(_base(world) + "/KIN-2", json={"priority": "high"})
    assert edited.status_code == 200
    assert edited.json()["assignee"]["available"] is False
    kept = client.patch(_base(world) + "/KIN-2", json={"assignee_id": str(assignee_id)})
    assert kept.status_code == 200
    # KIN-1 has no assignee: giving it to the disabled user is a new assignment.
    refused = client.patch(
        _base(world) + "/KIN-1", json={"assignee_id": str(assignee_id)}
    )
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "ASSIGNEE_INVALID"


def test_writes_to_different_fields_by_two_people_are_both_kept(
    client, world, db_session
):
    _, editor_token = _user_with(
        db_session, world, [*READ, ("work_item", "update", "all", ["schedule"])]
    )
    _as(client, world, "owner")
    assert (
        client.patch(_base(world) + "/KIN-1", json={"title": "By owner"}).status_code
        == 200
    )
    _login(client, editor_token)
    assert (
        client.patch(_base(world) + "/KIN-1", json={"priority": "urgent"}).status_code
        == 200
    )
    body = _item_json(client, world, "KIN-1")
    assert (body["title"], body["priority"]) == ("By owner", "urgent")


# --- assignees ---------------------------------------------------------------


def test_assignees_need_create_or_the_assignment_group(client, world, db_session):
    _, limited = _user_with(
        db_session, world, [*READ, ("work_item", "update", "all", ["content"])]
    )
    _login(client, limited)
    response = client.get(_base(world).rsplit("/work-items", 1)[0] + "/assignees")
    assert response.status_code == 403
    _as(client, world, "owner")
    assert (
        client.get(_base(world).rsplit("/work-items", 1)[0] + "/assignees").status_code
        == 200
    )


def test_assignees_list_names_and_ids_only_sorted_and_paged(client, world, db_session):
    _as(client, world, "owner")
    url = _base(world).rsplit("/work-items", 1)[0] + "/assignees"
    everyone = client.get(url).json()["items"]
    paged, cursor = [], None
    while True:
        page = client.get(
            url, params={"limit": 2, "cursor": cursor} if cursor else {"limit": 2}
        ).json()
        paged += page["items"]
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert paged == everyone
    assert len(everyone) >= 5
    assert all(set(item) == {"id", "name"} for item in everyone)


def test_assignees_still_list_when_the_workspace_is_archived(client, world, db_session):
    with SessionLocal() as session:
        session.scalar(
            select(Workspace).where(Workspace.slug == world.slug)
        ).archived_at = utcnow()
        session.commit()
    _as(client, world, "owner")
    response = client.get(_base(world).rsplit("/work-items", 1)[0] + "/assignees")
    assert response.status_code == 200


# --- concurrency -------------------------------------------------------------


def test_twenty_concurrent_creates_get_distinct_numbers(world):
    barrier = threading.Barrier(20)

    def create(index):
        with TestClient(
            app, headers={"Origin": _ORIGIN}, base_url="https://testserver"
        ) as client:
            _login(client, world.tokens["owner"])
            barrier.wait()
            return client.post(_base(world), json={"title": f"Race {index}"})

    with ThreadPoolExecutor(max_workers=20) as executor:
        responses = list(executor.map(create, range(20)))
    assert [response.status_code for response in responses] == [201] * 20
    numbers = sorted(response.json()["key"] for response in responses)
    assert numbers == sorted(f"KIN-{n}" for n in range(6, 26))


def test_assignee_removed_while_waiting_for_the_lock_is_invalid(
    client, world, db_session
):
    member_id, _ = _user_with(db_session, world, READ)

    def first(local):
        _login(local, world.tokens["owner"])
        return local.patch(
            _base(world) + "/KIN-1", json={"assignee_id": str(member_id)}
        )

    def remove_membership():
        with SessionLocal() as session:
            workspace = session.scalar(
                select(Workspace).where(Workspace.slug == world.slug)
            )
            session.delete(session.get(WorkspaceMembership, (member_id, workspace.id)))
            session.commit()

    pending, _ = _interleave_before_workspace_lock(first, remove_membership)
    assert pending.status_code == 409
    assert pending.json()["error"]["code"] == "ASSIGNEE_INVALID"
    assert _item_row(world, 1).assignee_id is None


def test_patch_of_a_hidden_item_is_the_same_404_as_a_missing_one(
    client, world, db_session
):
    _, token = _user_with(
        db_session,
        world,
        [
            ("project", "read", "all", []),
            ("work_item", "read", "own", []),
            ("work_item", "update", "all", []),
        ],
    )
    _login(client, token)
    hidden = client.patch(_base(world) + "/KIN-3", json={"title": "Peek"})
    missing = client.patch(_base(world) + "/KIN-99", json={"title": "Peek"})
    assert hidden.status_code == missing.status_code == 404
    assert (
        hidden.json()["error"]["code"] == missing.json()["error"]["code"] == "NOT_FOUND"
    )
    assert _item_row(world, 3).title == "Hidden epic"
