"""M2 slice 2: state and label routes, project seeding, and K24 query counts."""

import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from src.core.db import SessionLocal
from src.core.time import utcnow
from src.infra.db.seed import seed
from src.main import app
from src.modules.audit.models import AuditLog
from src.modules.work_items.models import Label, State, WorkItem, WorkItemLabel
from src.modules.work_items.service import seed_project_states
from tests.integration.test_workspace_project_routes import (
    _BASE_URL,
    _ORIGIN,
    _add_member,
    _add_project,
    _count_queries,
    _error_without_request_id,
    _login,
    _seed_workspace,
    _user_session,
)

PAST = datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.fixture()
def world(db_session):
    workspace, roles = _seed_workspace(db_session, "acme")
    owner, token = _user_session(db_session)
    _add_member(db_session, owner, workspace, roles["Owner"])
    project = _add_project(db_session, workspace, "KIN")
    seed_project_states(db_session, project)
    db_session.commit()
    return SimpleNamespace(
        workspace=workspace, roles=roles, project=project, owner=owner, token=token
    )


def _base(world, key: str | None = None) -> str:
    project_key = key or world.project.key
    return f"/api/v1/workspaces/{world.workspace.slug}/projects/{project_key}"


def _state_ids(world) -> dict[str, UUID]:
    with SessionLocal() as session:
        return {
            state.name: state.id
            for state in session.scalars(
                select(State).where(State.project_id == world.project.id)
            )
        }


def _label_ids(world) -> dict[str, UUID]:
    with SessionLocal() as session:
        return {
            label.name: label.id
            for label in session.scalars(
                select(Label).where(Label.project_id == world.project.id)
            )
        }


def _audit_rows(response) -> list[AuditLog]:
    with SessionLocal() as session:
        return list(
            session.scalars(
                select(AuditLog).where(
                    AuditLog.request_id == response.headers["x-request-id"]
                )
            )
        )


def _item(world, number: int, state_id: UUID, labels=(), deleted=False) -> UUID:
    with SessionLocal() as session:
        item = WorkItem(
            project_id=world.project.id,
            number=number,
            title=f"Item {number}",
            state_id=state_id,
            created_by_id=world.owner.id,
            deleted_at=utcnow() if deleted else None,
            deletion_id=uuid4() if deleted else None,
        )
        session.add(item)
        session.flush()
        item_id = item.id
        session.add_all(
            [
                WorkItemLabel(
                    work_item_id=item_id, label_id=label_id, project_id=world.project.id
                )
                for label_id in labels
            ]
        )
        session.commit()
    return item_id


def _updated_at(item_ids) -> dict:
    with SessionLocal() as session:
        return {
            item.id: item.updated_at
            for item in session.scalars(
                select(WorkItem).where(WorkItem.id.in_(item_ids))
            )
        }


def _parallel(token: str, requests: list[tuple[str, str, dict | None]]):
    barrier = threading.Barrier(len(requests))

    def run(method, path, body):
        with TestClient(
            app, headers={"Origin": _ORIGIN}, base_url=_BASE_URL
        ) as local_client:
            _login(local_client, token)
            barrier.wait(timeout=10)
            return local_client.request(method, path, json=body)

    with ThreadPoolExecutor(max_workers=len(requests)) as executor:
        futures = [executor.submit(run, *request) for request in requests]
        return [future.result() for future in futures]


# States -----------------------------------------------------------------


def test_state_routes_list_create_rename_and_reorder(client, world):
    _login(client, world.token)
    listed = client.get(_base(world) + "/states")
    assert listed.status_code == 200
    assert [
        (s["name"], s["category"], s["position"]) for s in listed.json()["items"]
    ] == [
        ("Backlog", "backlog", 0),
        ("Todo", "unstarted", 1),
        ("In Progress", "started", 2),
        ("In Review", "started", 3),
        ("Done", "completed", 4),
        ("Canceled", "canceled", 5),
    ]

    created = client.post(
        _base(world) + "/states", json={"name": "QA", "category": "started"}
    )
    assert created.status_code == 201
    assert created.json()["position"] == 6
    rows = _audit_rows(created)
    assert [(r.resource_type, r.action) for r in rows] == [("state", "create")]
    assert rows[0].changes["name"] == {"before": None, "after": "QA"}
    qa_id = created.json()["id"]

    renamed = client.patch(_base(world) + f"/states/{qa_id}", json={"name": "QA 2"})
    assert renamed.status_code == 200
    assert len(_audit_rows(renamed)) == 1
    unchanged = client.patch(_base(world) + f"/states/{qa_id}", json={"name": "QA 2"})
    assert unchanged.status_code == 200
    assert _audit_rows(unchanged) == []

    ids = [s["id"] for s in listed.json()["items"]] + [qa_id]
    swapped = [ids[-1], *ids[1:-1], ids[0]]
    with SessionLocal() as session:
        stamps_before = {
            state.id: state.updated_at
            for state in session.scalars(
                select(State).where(State.project_id == world.project.id)
            )
        }
    reordered = client.put(_base(world) + "/states/order", json={"state_ids": swapped})
    assert reordered.status_code == 200
    assert [s["id"] for s in reordered.json()["items"]] == swapped
    # Only the two states that changed place are audited.
    assert sorted(r.resource_id for r in _audit_rows(reordered)) == sorted(
        [ids[0], ids[-1]]
    )
    with SessionLocal() as session:
        stamps_after = {
            state.id: state.updated_at
            for state in session.scalars(
                select(State).where(State.project_id == world.project.id)
            )
        }
    for state_id, stamp in stamps_before.items():
        assert (stamps_after[state_id] > stamp) == (str(state_id) in (ids[0], ids[-1]))

    missing = client.put(
        _base(world) + "/states/order", json={"state_ids": swapped[1:]}
    )
    assert missing.status_code == 409
    assert missing.json()["error"]["code"] == "CONFLICT"


def test_state_name_rules_are_case_insensitive_and_nfc(client, world):
    _login(client, world.token)
    assert (
        client.post(
            _base(world) + "/states", json={"name": "todo", "category": "started"}
        ).json()["error"]["code"]
        == "STATE_NAME_TAKEN"
    )

    nfd = unicodedata.normalize("NFD", "Đã xong")
    nfc = unicodedata.normalize("NFC", "Đã xong")
    assert nfd != nfc
    assert (
        client.post(
            _base(world) + "/states", json={"name": nfd, "category": "started"}
        ).status_code
        == 201
    )
    response = client.post(
        _base(world) + "/states", json={"name": nfc, "category": "started"}
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "STATE_NAME_TAKEN"

    for bad in ("", "   ", "x" * 51, "bad\x07name"):
        response = client.post(
            _base(world) + "/states", json={"name": bad, "category": "started"}
        )
        assert response.status_code == 422, bad
    bad_category = client.post(
        _base(world) + "/states", json={"name": "Ok", "category": "done"}
    )
    assert bad_category.status_code == 422


def test_state_delete_moves_every_item_and_audits_the_batch(client, world):
    _login(client, world.token)
    ids = _state_ids(world)
    live = [_item(world, 1, ids["In Progress"]), _item(world, 2, ids["In Progress"])]
    hidden = _item(world, 3, ids["In Progress"], deleted=True)
    _item(world, 4, ids["Todo"])

    response = client.delete(
        _base(world) + f"/states/{ids['In Progress']}?move_to={ids['Todo']}"
    )
    assert response.status_code == 204
    assert response.content == b""
    rows = _audit_rows(response)
    assert len(rows) == 4
    state_row = next(r for r in rows if r.resource_type == "state")
    assert state_row.action == "delete"
    assert state_row.changes == {
        "name": {"before": "In Progress", "after": None},
        "category": {"before": "started", "after": None},
        "position": {"before": 2, "after": None},
    }
    assert (state_row.workspace_id, state_row.project_id) == (
        world.workspace.id,
        world.project.id,
    )
    item_rows = {r.resource_id: r for r in rows if r.resource_type == "work_item"}
    for item_id in [*live, hidden]:
        row = item_rows[str(item_id)]
        assert row.action == "update"
        assert row.changes == {
            "state_id": {"before": str(ids["In Progress"]), "after": str(ids["Todo"])}
        }
        assert (row.workspace_id, row.project_id) == (
            world.workspace.id,
            world.project.id,
        )

    with SessionLocal() as session:
        moved = session.scalars(
            select(WorkItem).where(WorkItem.project_id == world.project.id)
        ).all()
        assert {item.state_id for item in moved} == {ids["Todo"]}
        assert any(item.deleted_at is not None for item in moved)
    assert "In Progress" not in _state_ids(world)


def test_state_delete_refuses_bad_targets_and_missing_required_states(
    client, world, db_session
):
    _login(client, world.token)
    ids = _state_ids(world)
    base = _base(world)
    assert (
        client.delete(base + f"/states/{ids['Todo']}?move_to={ids['Todo']}").status_code
        == 404
    )
    assert (
        client.delete(base + f"/states/{ids['Todo']}?move_to={uuid4()}").status_code
        == 404
    )

    other = _add_project(db_session, world.workspace, "OTH")
    seed_project_states(db_session, other)
    db_session.commit()
    other_state = db_session.scalars(
        select(State).where(State.project_id == other.id, State.name == "Todo")
    ).one()
    assert (
        client.delete(
            base + f"/states/{ids['Todo']}?move_to={other_state.id}"
        ).status_code
        == 404
    )

    # Backlog goes first; then Todo is the last open state.
    assert (
        client.delete(
            base + f"/states/{ids['Backlog']}?move_to={ids['Todo']}"
        ).status_code
        == 204
    )
    blocked = client.delete(base + f"/states/{ids['Todo']}?move_to={ids['In Review']}")
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "STATE_REQUIRED"
    # Done is the last completed state.
    blocked = client.delete(base + f"/states/{ids['Done']}?move_to={ids['Canceled']}")
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "STATE_REQUIRED"


def test_completed_at_follows_the_category_in_all_four_directions(client, world):
    _login(client, world.token)
    shipped = client.post(
        _base(world) + "/states", json={"name": "Shipped", "category": "completed"}
    ).json()["id"]
    archive = client.post(
        _base(world) + "/states", json={"name": "Archive", "category": "completed"}
    ).json()["id"]
    ids = _state_ids(world)
    ids.update(Shipped=UUID(shipped), Archive=UUID(archive))
    with SessionLocal() as session:
        done_item = WorkItem(
            project_id=world.project.id,
            number=1,
            title="Done item",
            state_id=ids["Done"],
            created_by_id=world.owner.id,
            completed_at=PAST,
        )
        open_item = WorkItem(
            project_id=world.project.id,
            number=2,
            title="Open item",
            state_id=ids["In Progress"],
            created_by_id=world.owner.id,
        )
        todo_item = WorkItem(
            project_id=world.project.id,
            number=3,
            title="Todo item",
            state_id=ids["Todo"],
            created_by_id=world.owner.id,
        )
        session.add_all([done_item, open_item, todo_item])
        session.commit()
        done_id, open_id, todo_id = done_item.id, open_item.id, todo_item.id

    def stamp(item_id):
        with SessionLocal() as session:
            item = session.get(WorkItem, item_id)
            return item.completed_at, item.updated_at

    # started -> completed: stamped now.
    before = utcnow()
    step = client.delete(
        _base(world) + f"/states/{ids['In Progress']}?move_to={ids['Done']}"
    )
    assert step.status_code == 204
    stamped, updated = stamp(open_id)
    row = next(r for r in _audit_rows(step) if r.resource_id == str(open_id))
    assert set(row.changes) == {"state_id", "completed_at"}
    assert row.changes["completed_at"]["before"] is None
    assert row.changes["completed_at"]["after"] is not None
    assert stamped is not None and stamped >= before
    assert updated >= before
    # unstarted -> started: stays empty.
    assert (
        client.delete(
            _base(world) + f"/states/{ids['Todo']}?move_to={ids['In Review']}"
        ).status_code
        == 204
    )
    assert stamp(todo_id)[0] is None
    # completed -> completed: the original stamp is kept.
    assert (
        client.delete(
            _base(world) + f"/states/{ids['Done']}?move_to={ids['Shipped']}"
        ).status_code
        == 204
    )
    assert stamp(done_id)[0] == PAST
    assert stamp(open_id)[0] == stamped
    # completed -> started: cleared.
    assert (
        client.delete(
            _base(world) + f"/states/{ids['Shipped']}?move_to={ids['In Review']}"
        ).status_code
        == 204
    )
    assert stamp(done_id)[0] is None
    assert stamp(open_id)[0] is None


def test_two_concurrent_deletes_of_the_last_completed_states(client, world):
    _login(client, world.token)
    ids = _state_ids(world)
    base = _base(world)
    shipped = client.post(
        base + "/states", json={"name": "Shipped", "category": "completed"}
    )
    shipped_id = shipped.json()["id"]
    responses = _parallel(
        world.token,
        [
            ("DELETE", base + f"/states/{ids['Done']}?move_to={ids['Todo']}", None),
            ("DELETE", base + f"/states/{shipped_id}?move_to={ids['Todo']}", None),
        ],
    )
    assert sorted(r.status_code for r in responses) == [204, 409]
    failed = next(r for r in responses if r.status_code == 409)
    assert failed.json()["error"]["code"] == "STATE_REQUIRED"


def test_parallel_creates_with_one_name_leave_one_conflict(world):
    base = _base(world)
    states = _parallel(
        world.token,
        [("POST", base + "/states", {"name": "Race", "category": "started"})] * 2,
    )
    assert sorted(r.status_code for r in states) == [201, 409]
    assert next(r for r in states if r.status_code == 409).json()["error"]["code"] == (
        "STATE_NAME_TAKEN"
    )
    labels = _parallel(
        world.token,
        [("POST", base + "/labels", {"name": "Race", "color": "red"})] * 2,
    )
    assert sorted(r.status_code for r in labels) == [201, 409]
    assert next(r for r in labels if r.status_code == 409).json()["error"]["code"] == (
        "LABEL_NAME_TAKEN"
    )


def test_state_pages_cover_every_state_once_in_position_order(client, world):
    _login(client, world.token)
    seen: list[str] = []
    cursor = None
    while True:
        params = {"limit": 4, **({"cursor": cursor} if cursor else {})}
        page = client.get(_base(world) + "/states", params=params).json()
        seen.extend(item["name"] for item in page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert seen == ["Backlog", "Todo", "In Progress", "In Review", "Done", "Canceled"]


# Labels -----------------------------------------------------------------


def test_label_routes_list_create_update_and_audit(client, world):
    _login(client, world.token)
    base = _base(world)
    for name in ("beta", "Alpha", "gamma"):
        assert (
            client.post(
                base + "/labels", json={"name": name, "color": "blue"}
            ).status_code
            == 201
        )
    listed = client.get(base + "/labels").json()["items"]
    assert [label["name"] for label in listed] == ["Alpha", "beta", "gamma"]

    duplicate = client.post(base + "/labels", json={"name": "ALPHA", "color": "red"})
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "LABEL_NAME_TAKEN"
    assert (
        client.post(base + "/labels", json={"name": "Odd", "color": "teal"}).status_code
        == 422
    )

    label_id = listed[0]["id"]
    assert (
        client.patch(base + f"/labels/{label_id}", json={"name": "Alpha"}).status_code
        == 200
    )
    assert (
        _audit_rows(client.patch(base + f"/labels/{label_id}", json={"name": "Alpha"}))
        == []
    )
    changed = client.patch(base + f"/labels/{label_id}", json={"color": "red"})
    rows = _audit_rows(changed)
    assert [(r.resource_type, r.changes) for r in rows] == [
        ("label", {"color": {"before": "blue", "after": "red"}})
    ]


def test_label_delete_strips_hidden_items_and_bumps_updated_at(client, world):
    _login(client, world.token)
    base = _base(world)
    keep = client.post(
        base + "/labels", json={"name": "Keep", "color": "green"}
    ).json()["id"]
    gone = client.post(base + "/labels", json={"name": "Gone", "color": "red"}).json()[
        "id"
    ]
    ids = _state_ids(world)
    both = _item(world, 1, ids["Todo"], labels=[UUID(gone), UUID(keep)])
    hidden = _item(world, 2, ids["Todo"], labels=[UUID(gone)], deleted=True)
    other = _item(world, 3, ids["Todo"], labels=[UUID(keep)])
    stamps_before = _updated_at([both, hidden, other])

    response = client.delete(base + f"/labels/{gone}")
    assert response.status_code == 204
    stamps_after = _updated_at([both, hidden, other])
    assert stamps_after[both] > stamps_before[both]
    assert stamps_after[hidden] > stamps_before[hidden]
    assert stamps_after[other] == stamps_before[other]

    rows = _audit_rows(response)
    assert len(rows) == 3
    label_row = next(r for r in rows if r.resource_type == "label")
    assert label_row.action == "delete"
    assert label_row.changes == {
        "name": {"before": "Gone", "after": None},
        "color": {"before": "red", "after": None},
    }
    assert (label_row.workspace_id, label_row.project_id) == (
        world.workspace.id,
        world.project.id,
    )
    item_rows = {r.resource_id: r for r in rows if r.resource_type == "work_item"}
    assert item_rows[str(both)].changes == {
        "label_ids": {"before": sorted([gone, keep]), "after": [keep]}
    }
    assert item_rows[str(hidden)].changes == {
        "label_ids": {"before": [gone], "after": []}
    }
    for row in item_rows.values():
        assert (row.workspace_id, row.project_id) == (
            world.workspace.id,
            world.project.id,
        )
    with SessionLocal() as session:
        remaining = session.scalars(select(WorkItemLabel.label_id)).all()
    assert set(remaining) == {UUID(keep)}


def test_label_pages_cover_every_label_once(client, world):
    _login(client, world.token)
    base = _base(world)
    for name in ("e", "B", "c", "A", "d"):
        client.post(base + "/labels", json={"name": name, "color": "gray"})
    seen: list[str] = []
    cursor = None
    while True:
        params = {"limit": 2, **({"cursor": cursor} if cursor else {})}
        page = client.get(base + "/labels", params=params).json()
        seen.extend(item["name"] for item in page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert seen == ["A", "B", "c", "d", "e"]


# Access and archive -----------------------------------------------------


def test_viewer_and_member_roles_get_the_right_answers(client, world, db_session):
    viewer, viewer_token = _user_session(db_session)
    _add_member(db_session, viewer, world.workspace, world.roles["Viewer"])
    member, member_token = _user_session(db_session)
    _add_member(db_session, member, world.workspace, world.roles["Member"])
    stranger, stranger_token = _user_session(db_session)

    _login(client, viewer_token)
    assert client.get(_base(world) + "/states").status_code == 200
    assert (
        client.post(
            _base(world) + "/states", json={"name": "X", "category": "started"}
        ).status_code
        == 403
    )
    _login(client, member_token)
    assert (
        client.post(
            _base(world) + "/labels", json={"name": "Mine", "color": "pink"}
        ).status_code
        == 201
    )
    assert (
        client.post(
            _base(world) + "/states", json={"name": "X", "category": "started"}
        ).status_code
        == 403
    )
    _login(client, stranger_token)
    assert client.get(_base(world) + "/states").status_code == 404
    assert client.get(_base(world) + "/labels").status_code == 404


def test_archived_project_or_workspace_answers_409_on_every_write(
    client, world, db_session
):
    _login(client, world.token)
    ids = _state_ids(world)
    label_id = str(uuid4())
    other = _add_project(db_session, world.workspace, "ARC", archived=True)
    seed_project_states(db_session, other)
    db_session.commit()
    writes = [
        ("POST", "/states", {"name": "A", "category": "started"}),
        ("PATCH", f"/states/{ids['Todo']}", {"name": "B"}),
        ("DELETE", f"/states/{ids['Todo']}?move_to={ids['Backlog']}", None),
        (
            "PUT",
            "/states/order",
            {"state_ids": [str(state_id) for state_id in ids.values()]},
        ),
        ("POST", "/labels", {"name": "A", "color": "red"}),
        ("PATCH", f"/labels/{label_id}", {"name": "B"}),
        ("DELETE", f"/labels/{label_id}", None),
    ]
    for method, path, body in writes:
        response = client.request(method, _base(world, "ARC") + path, json=body)
        assert response.status_code == 409, (method, path, response.text)
        assert response.json()["error"]["code"] == "ARCHIVED", (method, path)

    world.workspace.archived_at = utcnow()
    db_session.commit()
    for method, path, body in writes:
        response = client.request(method, _base(world) + path, json=body)
        assert response.status_code == 409, (method, path, response.text)
        assert response.json()["error"]["code"] == "ARCHIVED", (method, path)


def test_ids_of_another_project_are_not_found_on_every_route(client, world, db_session):
    _login(client, world.token)
    other = _add_project(db_session, world.workspace, "OTH")
    seed_project_states(db_session, other)
    db_session.commit()
    with SessionLocal() as session:
        foreign_state = session.scalars(
            select(State).where(State.project_id == other.id, State.name == "Todo")
        ).one()
        foreign_label = Label(project_id=other.id, name="Foreign", color="red")
        session.add(foreign_label)
        session.commit()
        foreign_state_id, foreign_label_id = foreign_state.id, foreign_label.id
    own = _state_ids(world)
    base = _base(world)
    assert (
        client.patch(
            base + f"/states/{foreign_state_id}", json={"name": "X"}
        ).status_code
        == 404
    )
    assert (
        client.delete(
            base + f"/states/{foreign_state_id}?move_to={own['Todo']}"
        ).status_code
        == 404
    )
    assert (
        client.delete(
            base + f"/states/{own['Todo']}?move_to={foreign_state_id}"
        ).status_code
        == 404
    )
    assert (
        client.patch(
            base + f"/labels/{foreign_label_id}", json={"name": "X"}
        ).status_code
        == 404
    )
    assert client.delete(base + f"/labels/{foreign_label_id}").status_code == 404
    # Ids of another project, another workspace and no project at all get one answer.
    beta_workspace, _ = _seed_workspace(db_session, "beta")
    beta = _add_project(db_session, beta_workspace, "BET")
    seed_project_states(db_session, beta)
    db_session.commit()
    with SessionLocal() as session:
        beta_state_id = session.scalar(
            select(State.id).where(State.project_id == beta.id, State.name == "Todo")
        )
    own_ids = [str(i) for i in own.values()]
    answers = [
        _error_without_request_id(
            client.put(
                base + "/states/order",
                json={"state_ids": own_ids[:-1] + [str(replacement)]},
            )
        )
        for replacement in (foreign_state_id, beta_state_id, uuid4())
    ]
    extra = client.put(
        base + "/states/order", json={"state_ids": own_ids + [str(uuid4())]}
    )
    assert answers == [answers[0]] * 3
    assert answers[0][0] == 409
    assert answers[0][1]["error"]["code"] == "CONFLICT"
    assert _error_without_request_id(extra) == answers[0]


# K24 query counts ----------------------------------------------------------


def _project_with_items(world, db_session, key: str, count: int):
    project = _add_project(db_session, world.workspace, key)
    seed_project_states(db_session, project)
    label = Label(project_id=project.id, name=f"L{key}", color="red")
    db_session.add(label)
    db_session.commit()
    with SessionLocal() as session:
        states = {
            s.name: s.id
            for s in session.scalars(
                select(State).where(State.project_id == project.id)
            )
        }
        items = [
            WorkItem(
                project_id=project.id,
                number=n,
                title=f"Item {n}",
                state_id=states["In Progress"],
                created_by_id=world.owner.id,
            )
            for n in range(1, count + 1)
        ]
        session.add_all(items)
        session.flush()
        session.add_all(
            [
                WorkItemLabel(
                    work_item_id=item.id, label_id=label.id, project_id=project.id
                )
                for item in items
            ]
        )
        session.commit()
    return project, states, label


def test_state_and_label_delete_query_count_does_not_grow_with_items(
    client, world, db_session
):
    _login(client, world.token)
    measured = {}
    for count in (10, 500):
        key = f"Q{count}"
        project, states, label = _project_with_items(world, db_session, key, count)
        base = _base(world, key)
        started = time.perf_counter()
        response, statements = _count_queries(
            lambda: client.delete(
                base + f"/states/{states['In Progress']}?move_to={states['Todo']}"
            )
        )
        state_seconds = time.perf_counter() - started
        assert response.status_code == 204
        started = time.perf_counter()
        response, label_statements = _count_queries(
            lambda: client.delete(_base(world, key) + f"/labels/{label.id}")
        )
        label_seconds = time.perf_counter() - started
        assert response.status_code == 204
        measured[count] = (statements, label_statements, state_seconds, label_seconds)
    print(
        "K24 measured (items: state statements, label statements, state s, label s):",
        measured,
    )
    assert measured[10][0] == measured[500][0]
    assert measured[10][1] == measured[500][1]


# K28 -----------------------------------------------------------------------


def test_seed_adds_states_to_old_projects_once(db_session):
    workspace, _ = _seed_workspace(db_session, "legacy")
    old = _add_project(db_session, workspace, "OLD")
    archived = _add_project(db_session, workspace, "ARC", archived=True)
    trimmed = _add_project(db_session, workspace, "TRM")
    seed_project_states(db_session, trimmed)
    backlog = db_session.scalars(
        select(State).where(State.project_id == trimmed.id, State.name == "Backlog")
    ).one()
    db_session.delete(backlog)
    db_session.commit()

    seed()
    seed()

    defaults = ["Backlog", "Todo", "In Progress", "In Review", "Done", "Canceled"]

    def state_names(project):
        return sorted(
            s.name
            for s in db_session.scalars(
                select(State).where(State.project_id == project.id)
            )
        )

    def state_audit(project):
        return db_session.scalars(
            select(AuditLog).where(
                AuditLog.project_id == project.id, AuditLog.resource_type == "state"
            )
        ).all()

    assert state_names(old) == sorted(defaults)
    assert state_names(archived) == sorted(defaults)
    # A project whose user deleted Backlog keeps its states as they are.
    assert state_names(trimmed) == sorted(n for n in defaults if n != "Backlog")
    assert len(state_audit(trimmed)) == 6
    rows = state_audit(old)
    assert len(rows) == 6
    assert {row.actor_type for row in rows} == {"system"}


def test_label_names_are_nfc_and_create_audit_has_name_and_color(client, world):
    _login(client, world.token)
    base = _base(world)
    nfd = unicodedata.normalize("NFD", "Đỏ gắt")
    nfc = unicodedata.normalize("NFC", "Đỏ gắt")
    created = client.post(base + "/labels", json={"name": nfd, "color": "red"})
    assert created.status_code == 201
    assert created.json()["name"] == nfc
    rows = _audit_rows(created)
    assert [(r.resource_type, r.action) for r in rows] == [("label", "create")]
    assert rows[0].changes == {
        "name": {"before": None, "after": nfc},
        "color": {"before": None, "after": "red"},
    }
    duplicate = client.post(base + "/labels", json={"name": nfc, "color": "blue"})
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "LABEL_NAME_TAKEN"
