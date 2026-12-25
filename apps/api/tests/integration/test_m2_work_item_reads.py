"""M2 slice 3 part A: work item reads, filters, pagination and leaks (spec 3.3, K17, K26, K32)."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select

from src.core.time import utcnow
from src.modules.access.models import Role, RoleGrant
from src.modules.identity.models import AppUser
from src.modules.work_items.models import (
    Label,
    State,
    WorkItem,
    WorkItemLabel,
    WorkItemLink,
)
from src.modules.work_items.service import seed_project_states
from src.modules.workspaces.models import Project, Workspace
from tests.integration.test_workspace_project_routes import (
    _add_member,
    _add_project,
    _count_queries,
    _login,
    _seed_workspace,
    _user_session,
)

# Every test user is created by _user_session with this name.
NAME = "Workspace API Tester"
ALL_GROUPS = [
    "content",
    "state",
    "schedule",
    "assignment",
    "classification",
    "structure",
]


def _role(session, workspace, name, grants):
    role = Role(workspace_id=workspace.id, name=name)
    session.add(role)
    session.flush()
    session.add_all(
        [
            RoleGrant(
                role_id=role.id,
                resource=resource,
                action=action,
                scope=scope,
                field_groups=[],
            )
            for resource, action, scope in grants
        ]
    )
    session.commit()
    return role


def _item(
    session,
    project,
    state,
    number,
    *,
    creator,
    title,
    assignee=None,
    parent=None,
    priority="none",
    deleted=False,
):
    item = WorkItem(
        project_id=project.id,
        number=number,
        title=title,
        state_id=state.id,
        created_by_id=creator.id,
        assignee_id=assignee.id if assignee is not None else None,
        parent_id=parent.id if parent is not None else None,
        priority=priority,
        deleted_at=utcnow() if deleted else None,
        deletion_id=uuid4() if deleted else None,
    )
    session.add(item)
    session.flush()
    return item


@pytest.fixture()
def world(db_session):
    """KIN-1 Alpha (own user's, labelled Bug), KIN-2 Beta (owner's, assigned to
    `assigned`), KIN-3 Hidden epic (owner's, no assignee), KIN-4 Child (own
    user's, done, child of KIN-3, links to KIN-1 and KIN-3), KIN-5 deleted."""
    workspace, roles = _seed_workspace(db_session, "acme")
    owner, owner_token = _user_session(db_session)
    _add_member(db_session, owner, workspace, roles["Owner"])
    project = _add_project(db_session, workspace, "KIN")
    seed_project_states(db_session, project)
    db_session.commit()
    tokens, people = {"owner": owner_token}, {"owner": owner}
    project_read = ("project", "read", "all")
    for name, extra in {
        "all": [("work_item", "read", "all")],
        "own": [("work_item", "read", "own")],
        "assigned": [("work_item", "read", "assigned")],
        # Can edit and delete its own items, and comment anywhere it reads.
        "dev": [
            ("work_item", "read", "own"),
            ("work_item", "update", "own"),
            ("work_item", "delete", "own"),
            ("comment", "create", "all"),
        ],
    }.items():
        user, token = _user_session(db_session)
        _add_member(
            db_session,
            user,
            workspace,
            _role(db_session, workspace, name, [project_read, *extra]),
        )
        people[name], tokens[name] = user, token

    states = {
        state.name: state
        for state in db_session.scalars(
            select(State).where(State.project_id == project.id)
        )
    }
    todo, done = states["Todo"], states["Done"]
    alpha = _item(
        db_session,
        project,
        todo,
        1,
        creator=people["own"],
        title="Alpha login",
        priority="high",
    )
    beta = _item(
        db_session,
        project,
        todo,
        2,
        creator=owner,
        title="Beta report",
        assignee=people["assigned"],
    )
    hidden = _item(db_session, project, todo, 3, creator=owner, title="Hidden epic")
    child = _item(
        db_session,
        project,
        done,
        4,
        creator=people["own"],
        title="Child under hidden",
        parent=hidden,
    )
    _item(db_session, project, done, 5, creator=owner, title="Gone", deleted=True)
    label = Label(project_id=project.id, name="Bug", color="red")
    db_session.add(label)
    db_session.flush()
    db_session.add(
        WorkItemLabel(work_item_id=alpha.id, label_id=label.id, project_id=project.id)
    )
    # alpha is created before child, so alpha.id < child.id as `relates` needs.
    db_session.add(
        WorkItemLink(
            project_id=project.id,
            source_id=alpha.id,
            target_id=child.id,
            type="relates",
        )
    )
    db_session.add(
        WorkItemLink(
            project_id=project.id,
            source_id=child.id,
            target_id=hidden.id,
            type="blocks",
        )
    )
    db_session.commit()
    return SimpleNamespace(
        slug=workspace.slug,
        project_id=project.id,
        tokens=tokens,
        people={name: user.id for name, user in people.items()},
        todo_id=todo.id,
        done_id=done.id,
        label_id=label.id,
        beta_id=beta.id,
        hidden_id=hidden.id,
    )


def _base(world) -> str:
    return f"/api/v1/workspaces/{world.slug}/projects/KIN/work-items"


def _keys(response) -> list[str]:
    assert response.status_code == 200, response.text
    return [item["key"] for item in response.json()["items"]]


def _as(client, world, who: str) -> None:
    _login(client, world.tokens[who])


def test_list_is_newest_first_and_hides_what_the_caller_cannot_read(client, world):
    _as(client, world, "owner")
    assert _keys(client.get(_base(world))) == ["KIN-4", "KIN-3", "KIN-2", "KIN-1"]
    _as(client, world, "own")
    response = client.get(_base(world))
    assert _keys(response) == ["KIN-4", "KIN-1"]
    assert "description" not in response.json()["items"][0]
    assert "Hidden epic" not in response.text


def test_scope_all_reads_every_item_and_assigned_reads_only_its_own(client, world):
    _as(client, world, "all")
    assert _keys(client.get(_base(world))) == ["KIN-4", "KIN-3", "KIN-2", "KIN-1"]
    _as(client, world, "assigned")
    assert _keys(client.get(_base(world))) == ["KIN-2"]


def test_hidden_detail_is_the_same_404_as_a_missing_item(client, world):
    _as(client, world, "own")
    responses = [
        client.get(_base(world) + "/KIN-3"),  # hidden
        client.get(_base(world) + "/KIN-99"),  # missing
        client.get(_base(world) + "/KIN-5"),  # deleted
    ]
    for response in responses:
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "NOT_FOUND"
    bodies = {r.text.replace(r.headers["x-request-id"], "") for r in responses}
    assert len(bodies) == 1
    for bad in ("OTH-4", "KIN-1234567890", "kin-4", "KIN-04"):
        assert client.get(_base(world) + f"/{bad}").status_code == 404


def test_detail_hides_a_hidden_parent_and_hidden_link_ends(client, world):
    _as(client, world, "own")
    response = client.get(_base(world) + "/KIN-4")
    assert response.status_code == 200
    body = response.json()
    assert body["parent"] is None
    assert body["children"] == []
    assert [(link["type"], link["item"]["key"]) for link in body["links"]] == [
        ("relates", "KIN-1")
    ]
    assert str(world.hidden_id) not in response.text
    assert "Hidden epic" not in response.text


def test_detail_shows_visible_parent_children_and_link_directions(client, world):
    _as(client, world, "owner")
    parent = client.get(_base(world) + "/KIN-3").json()
    assert [child["key"] for child in parent["children"]] == ["KIN-4"]
    child = client.get(_base(world) + "/KIN-4").json()
    assert child["parent"]["key"] == "KIN-3"
    assert {(link["type"], link["item"]["key"]) for link in child["links"]} == {
        ("relates", "KIN-1"),
        ("blocks", "KIN-3"),
    }
    # The same `blocks` link, read from the hidden side, is `blocked_by`.
    assert {(link["type"], link["item"]["key"]) for link in parent["links"]} == {
        ("blocked_by", "KIN-4"),
    }


def test_detail_shows_assignee_and_creator_names(client, world):
    _as(client, world, "assigned")
    body = client.get(_base(world) + "/KIN-2").json()
    assert body["assignee"] == {
        "id": str(world.people["assigned"]),
        "name": NAME,
        "available": True,
    }
    assert body["created_by"]["name"] == NAME
    assert "email" not in body["created_by"]
    assert "email" not in body["assignee"]


def test_can_reflects_the_caller_relation(client, world):
    _as(client, world, "owner")
    owner_can = client.get(_base(world) + "/KIN-1").json()["can"]
    assert owner_can == {"update": ALL_GROUPS, "delete": True, "comment": True}
    # `own` holds only read here, so nothing is writable.
    _as(client, world, "own")
    assert client.get(_base(world) + "/KIN-1").json()["can"] == {
        "update": [],
        "delete": False,
        "comment": False,
    }


def test_can_delete_is_false_when_a_hidden_child_would_go_too(
    client, world, db_session
):
    project = _project(db_session, world)
    todo = _state(db_session, world, "Todo")
    dev_parent = _item(
        db_session,
        project,
        todo,
        20,
        creator=_user(db_session, world, "dev"),
        title="Dev parent",
    )
    _item(
        db_session,
        project,
        todo,
        21,
        creator=_user(db_session, world, "owner"),
        title="Owner child",
        parent=dev_parent,
    )
    db_session.commit()
    _as(client, world, "dev")
    can = client.get(_base(world) + "/KIN-20").json()["can"]
    assert can["delete"] is False
    assert can["update"] == ALL_GROUPS
    assert can["comment"] is True
    assert "Owner child" not in client.get(_base(world) + "/KIN-20").text


def _project(session, world):
    return session.get(Project, world.project_id)


def _state(session, world, name):
    return session.scalar(
        select(State).where(State.project_id == world.project_id, State.name == name)
    )


def _user(session, world, who):
    return session.get(AppUser, world.people[who])


def test_filters_combine_and_or_inside_one_parameter(client, world):
    _as(client, world, "owner")
    todo, done = str(world.todo_id), str(world.done_id)
    assert _keys(client.get(_base(world), params={"state": [todo]})) == [
        "KIN-3",
        "KIN-2",
        "KIN-1",
    ]
    assert _keys(client.get(_base(world), params={"state": [todo, done]})) == [
        "KIN-4",
        "KIN-3",
        "KIN-2",
        "KIN-1",
    ]
    assert _keys(client.get(_base(world), params={"category": ["completed"]})) == [
        "KIN-4"
    ]
    assert _keys(client.get(_base(world), params={"priority": ["high"]})) == ["KIN-1"]
    assert _keys(client.get(_base(world), params={"label": [str(world.label_id)]})) == [
        "KIN-1"
    ]
    assert _keys(client.get(_base(world), params={"assignee": ["none"]})) == [
        "KIN-4",
        "KIN-3",
        "KIN-1",
    ]
    assert _keys(
        client.get(
            _base(world), params={"assignee": [str(world.people["assigned"]), "none"]}
        )
    ) == ["KIN-4", "KIN-3", "KIN-2", "KIN-1"]
    assert _keys(
        client.get(_base(world), params={"state": [todo], "assignee": ["none"]})
    ) == ["KIN-3", "KIN-1"]
    assert _keys(client.get(_base(world), params={"state": [str(uuid4())]})) == []


def test_unknown_ids_filter_to_nothing(client, world):
    _as(client, world, "owner")
    assert _keys(client.get(_base(world), params={"label": [str(uuid4())]})) == []
    assert _keys(client.get(_base(world), params={"assignee": [str(uuid4())]})) == []


def test_parent_filter_is_empty_when_the_parent_is_hidden(client, world):
    _as(client, world, "own")
    assert _keys(client.get(_base(world), params={"parent": "KIN-3"})) == []
    assert _keys(client.get(_base(world), params={"parent": "bad"})) == []
    _as(client, world, "owner")
    assert _keys(client.get(_base(world), params={"parent": "KIN-3"})) == ["KIN-4"]


def test_search_matches_title_or_exact_key_only(client, world):
    _as(client, world, "own")
    assert _keys(client.get(_base(world), params={"q": "login"})) == ["KIN-1"]
    assert _keys(client.get(_base(world), params={"q": "KIN-1"})) == ["KIN-1"]
    assert _keys(client.get(_base(world), params={"q": "1"})) == ["KIN-1"]
    assert _keys(client.get(_base(world), params={"q": "epic"})) == []
    assert _keys(client.get(_base(world), params={"q": "KIN-3"})) == []
    _as(client, world, "owner")
    assert _keys(client.get(_base(world), params={"q": "epic"})) == ["KIN-3"]
    assert _keys(client.get(_base(world), params={"q": "KIN-3"})) == ["KIN-3"]
    assert _keys(client.get(_base(world), params={"q": "1234567890"})) == []


def test_search_escapes_like_wildcards(client, world):
    _as(client, world, "owner")
    for term in ("%", "_", "\\"):
        assert _keys(client.get(_base(world), params={"q": term})) == []


def test_nul_in_search_or_parent_is_empty(client, world):
    _as(client, world, "owner")
    assert _keys(client.get(_base(world), params={"q": "a\x00"})) == []
    assert _keys(client.get(_base(world), params={"parent": "KIN-3\x00"})) == []


def test_assignee_unavailable_after_disabling(client, world, db_session):
    _as(client, world, "owner")
    assert (
        _keys(client.get(_base(world), params={"assignee_unavailable": "true"})) == []
    )
    _user(db_session, world, "assigned").status = "disabled"
    db_session.commit()
    assert _keys(client.get(_base(world), params={"assignee_unavailable": "true"})) == [
        "KIN-2"
    ]
    beta = client.get(_base(world) + "/KIN-2").json()
    assert beta["assignee"]["available"] is False
    assert beta["assignee"]["name"] == NAME


def test_pagination_has_no_duplicates_or_gaps_under_filters(client, world, db_session):
    project = _project(db_session, world)
    todo = _state(db_session, world, "Todo")
    for number in range(6, 16):
        _item(
            db_session,
            project,
            todo,
            number,
            creator=_user(db_session, world, "owner"),
            title=f"Batch {number}",
        )
    db_session.commit()
    _as(client, world, "owner")
    expected = [f"KIN-{n}" for n in range(15, 0, -1) if n not in (4, 5)]
    seen, cursor = [], None
    while True:
        params = {"limit": 4, "state": [str(world.todo_id)]}
        if cursor:
            params["cursor"] = cursor
        body = client.get(_base(world), params=params).json()
        seen += [item["key"] for item in body["items"]]
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert seen == expected


def test_cursor_to_a_hidden_item_is_bad_request(client, world):
    _as(client, world, "own")
    hidden = client.get(_base(world), params={"cursor": str(world.beta_id)})
    missing = client.get(_base(world), params={"cursor": str(uuid4())})
    assert hidden.status_code == missing.status_code == 400
    assert (
        hidden.json()["error"]["code"]
        == missing.json()["error"]["code"]
        == "BAD_REQUEST"
    )


def _bulk(
    db_session, world, count: int, start: int, *, creator: str, assignee=None
) -> None:
    db_session.add_all(
        [
            WorkItem(
                project_id=world.project_id,
                number=start + index,
                title=f"Bulk {start + index}",
                state_id=world.todo_id,
                created_by_id=world.people[creator],
                assignee_id=world.people[assignee] if assignee else None,
            )
            for index in range(count)
        ]
    )
    db_session.commit()


# Each caller sees 200 items through a different scope (one scope per role pair).
_VISIBLE_TO = {
    "owner": ("owner", None),
    "own": ("own", None),
    "assigned": ("owner", "assigned"),
}


@pytest.mark.parametrize("who", ["owner", "own", "assigned"])
def test_list_query_count_does_not_grow_with_the_page(client, world, db_session, who):
    creator, assignee = _VISIBLE_TO[who]
    _bulk(db_session, world, 10, start=100, creator=creator, assignee=assignee)
    _as(client, world, who)
    small, small_count = _count_queries(
        lambda: client.get(_base(world), params={"limit": 10})
    )
    assert len(small.json()["items"]) == 10
    _bulk(db_session, world, 190, start=200, creator=creator, assignee=assignee)
    large, large_count = _count_queries(
        lambda: client.get(_base(world), params={"limit": 200})
    )
    assert len(large.json()["items"]) == 200
    assert small_count == large_count


def test_bulk_items_stay_hidden_from_own_scope(client, world, db_session):
    _bulk(db_session, world, 10, start=100, creator="owner", assignee="assigned")
    _as(client, world, "own")
    assert _keys(client.get(_base(world), params={"limit": 200})) == ["KIN-4", "KIN-1"]


def test_list_without_work_item_read_is_forbidden(client, world, db_session):
    workspace = db_session.get(Workspace, _project(db_session, world).workspace_id)
    role = _role(db_session, workspace, "no-items", [("project", "read", "all")])
    user, token = _user_session(db_session)
    _add_member(db_session, user, workspace, role)
    _login(client, token)
    response = client.get(_base(world))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_labels_are_listed_on_visible_items_only(client, world):
    _as(client, world, "own")
    body = client.get(_base(world)).json()
    labels = {
        item["key"]: [label["name"] for label in item["labels"]]
        for item in body["items"]
    }
    assert labels == {"KIN-4": [], "KIN-1": ["Bug"]}


@pytest.mark.parametrize("who", ["own", "assigned"])
@pytest.mark.parametrize(
    "name",
    ["label", "state", "category", "priority", "assignee", "assignee_unavailable", "q"],
)
def test_hidden_item_never_matches_a_filter(client, world, db_session, who, name):
    project = _project(db_session, world)
    owner = _user(db_session, world, "owner")
    gone, _ = _user_session(db_session)
    gone.status = "disabled"
    gone_id = gone.id
    db_session.commit()
    hidden = _item(
        db_session,
        project,
        _state(db_session, world, "Todo"),
        30,
        creator=owner,
        title="Leakproof item",
        assignee=gone,
        priority="urgent",
    )
    db_session.add(
        WorkItemLabel(
            work_item_id=hidden.id, label_id=world.label_id, project_id=project.id
        )
    )
    db_session.commit()
    params = {
        "label": {"label": [str(world.label_id)]},
        "state": {"state": [str(world.todo_id)]},
        "category": {"category": ["unstarted"]},
        "priority": {"priority": ["urgent"]},
        "assignee": {"assignee": [str(gone_id)]},
        "assignee_unavailable": {"assignee_unavailable": "true"},
        "q": {"q": "Leakproof"},
    }[name]
    _as(client, world, who)
    response = client.get(_base(world), params=params)
    assert "KIN-30" not in _keys(response)
    assert "Leakproof" not in response.text


def test_search_matches_nfc_titles_typed_in_nfd(client, world, db_session):
    import unicodedata

    project = _project(db_session, world)
    title = "Đăng nhập lỗi"
    _item(
        db_session,
        project,
        _state(db_session, world, "Todo"),
        40,
        creator=_user(db_session, world, "owner"),
        title=title,
    )
    db_session.commit()
    _as(client, world, "owner")
    nfd = unicodedata.normalize("NFD", "  Đăng nhập  ")
    assert _keys(client.get(_base(world), params={"q": nfd})) == ["KIN-40"]
    # A blank search is the same as no search.
    assert len(_keys(client.get(_base(world), params={"q": "   "}))) == 5


def test_labels_sort_by_name_ignoring_case(client, world, db_session):
    project = _project(db_session, world)
    item = _item(
        db_session,
        project,
        _state(db_session, world, "Todo"),
        41,
        creator=_user(db_session, world, "owner"),
        title="Labels",
    )
    for name in ("Beta", "alpha"):
        label = Label(project_id=project.id, name=name, color="blue")
        db_session.add(label)
        db_session.flush()
        db_session.add(
            WorkItemLabel(
                work_item_id=item.id, label_id=label.id, project_id=project.id
            )
        )
    db_session.commit()
    _as(client, world, "owner")
    body = client.get(_base(world) + "/KIN-41").json()
    assert [label["name"] for label in body["labels"]] == ["alpha", "Beta"]
