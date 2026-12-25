"""M2 slice 3 part C: a hidden work item leaks nowhere (spec 3.3, K17).

The hidden item has a parent, a child, links, a label and an assignee. Every
implemented M2 work item route is called for each kind of caller, and none of
the hidden item's key, id, title, description, label or assignee shows up. A
hidden key answers exactly like a key that does not exist, except `request_id`.
"""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select

from src.main import app
from src.modules.access.models import Role, RoleGrant
from src.modules.work_items.models import (
    Label,
    State,
    WorkItem,
    WorkItemLabel,
    WorkItemLink,
)
from src.modules.work_items.service import seed_project_states
from src.modules.workspaces.models import (
    Project,
    Workspace,
    WorkspaceMembership,
)
from tests.integration.test_workspace_project_routes import _login, _user_session
from tests.permission_matrix.test_m1_permission_matrix import (
    M2_STUB_ROUTES,
    _api_routes,
)

PROJECT = "/api/v1/workspaces/{workspace_slug}/projects/{project_key}"
# Implemented M2 routes under the project. Each new M2 route must be added here
# or to the stub list, or the coverage test below fails.
SCANNED_ROUTES = {
    ("GET", PROJECT + "/work-items"),
    ("POST", PROJECT + "/work-items"),
    ("GET", PROJECT + "/work-items/{item_key}"),
    ("PATCH", PROJECT + "/work-items/{item_key}"),
    ("GET", PROJECT + "/assignees"),
}

# Caller kind: (read scope, update scope, create granted). Absent means no grant.
CALLERS = {
    "reads_own": ("own", None, False),
    "reads_assigned": ("assigned", None, False),
    # Writes more than it reads: every update is judged by 404 on hidden items.
    "writes_all_reads_own": ("own", "all", True),
    "updates_only": (None, "all", False),
    "project_read_only": (None, None, False),
}
# Numbers of the items each caller can read; everything else is hidden.
VISIBLE = {
    "reads_own": {2, 3},
    "reads_assigned": {4, 5},
    "writes_all_reads_own": {6},
    "updates_only": set(),
    "project_read_only": set(),
}


def _caller(session, workspace, name, read, update, create):
    role = Role(workspace_id=workspace.id, name=f"leak-{name}-{uuid4().hex[:6]}")
    session.add(role)
    session.flush()
    grants = [("project", "read", "all")]
    if read is not None:
        grants.append(("work_item", "read", read))
    if update is not None:
        grants.append(("work_item", "update", update))
    if create:
        grants.append(("work_item", "create", "all"))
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
    user, token = _user_session(session)
    session.add(
        WorkspaceMembership(user_id=user.id, workspace_id=workspace.id, role_id=role.id)
    )
    session.commit()
    return user, token


def _world(session):
    workspace = Workspace(name="Leak", slug=f"leak-{uuid4().hex[:8]}")
    session.add(workspace)
    session.flush()
    project = Project(workspace_id=workspace.id, key="KIN", name="Kinet")
    session.add(project)
    session.flush()
    seed_project_states(session, project)
    states = {
        state.name: state
        for state in session.scalars(
            select(State).where(State.project_id == project.id)
        )
    }
    label = Label(project_id=project.id, name="Secret label", color="gray")
    session.add(label)

    owner, _ = _user_session(session)
    session.add(WorkspaceMembership(user_id=owner.id, workspace_id=workspace.id))
    # Disabled: not assignable, so the name appears nowhere except a hidden item.
    secret, _ = _user_session(session)
    secret.name = "Secret Assignee"
    secret.status = "disabled"
    session.add(WorkspaceMembership(user_id=secret.id, workspace_id=workspace.id))
    people = {}
    tokens = {}
    for name, (read, update, create) in CALLERS.items():
        people[name], tokens[name] = _caller(
            session, workspace, name, read, update, create
        )
    session.commit()

    ann = people["reads_own"]
    bo = people["reads_assigned"]
    cy = people["writes_all_reads_own"]

    def item(number, creator, assignee, title, *, state="Todo", parent=None, **extra):
        row = WorkItem(
            project_id=project.id,
            number=number,
            title=title,
            state_id=states[state].id,
            created_by_id=creator.id,
            assignee_id=assignee.id if assignee is not None else None,
            parent_id=parent.id if parent is not None else None,
            **extra,
        )
        session.add(row)
        session.flush()
        return row

    hidden = item(
        1,
        owner,
        secret,
        "Hidden secret title",
        state="Done",
        description="Hidden secret description",
        priority="high",
    )
    items = {
        1: hidden,
        2: item(2, ann, None, "Visible one"),
        3: item(3, ann, None, "Visible child", parent=hidden),
        4: item(4, owner, bo, "Visible second child", parent=hidden),
        5: item(5, owner, bo, "Visible two"),
        6: item(6, cy, None, "Visible three"),
    }
    # The hidden item blocks two visible items, one seen from each reader.
    for target in (items[2], items[5]):
        session.add(
            WorkItemLink(
                project_id=project.id,
                source_id=hidden.id,
                target_id=target.id,
                type="blocks",
            )
        )
    session.flush()
    session.add(
        WorkItemLabel(work_item_id=hidden.id, label_id=label.id, project_id=project.id)
    )
    session.commit()
    return SimpleNamespace(
        workspace=workspace,
        project=project,
        slug=workspace.slug,
        items=items,
        label=label,
        secret=secret,
        tokens=tokens,
        states=states,
    )


def _base(world) -> str:
    return f"/api/v1/workspaces/{world.slug}/projects/KIN/work-items"


def _signature(response):
    """Status and body, without the request id."""
    body = response.json()
    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        body["error"].pop("request_id", None)
    return response.status_code, body


def _markers(world, hidden):
    """Text that must not appear in any answer to this caller."""
    found = ["Hidden secret", "Secret label", str(world.label.id), "Secret Assignee"]
    found.append(str(world.secret.id))
    for number in hidden:
        row = world.items[number]
        found += [f"KIN-{number}", str(row.id), row.title]
    return found


def _keys(response) -> set[str]:
    assert response.status_code == 200, response.text
    return {item["key"] for item in response.json()["items"]}


@pytest.mark.parametrize("who", list(CALLERS))
def test_a_hidden_item_never_shows_up_for_any_kind_of_caller(client, db_session, who):
    world = _world(db_session)
    hidden = set(world.items) - VISIBLE[who]
    markers = _markers(world, hidden)
    base = _base(world)
    _login(client, world.tokens[who])
    visible_keys = {f"KIN-{number}" for number in VISIBLE[who]}
    done = world.states["Done"].id

    list_filters = [
        {},
        {"state": str(done)},
        {"category": "completed"},
        {"priority": "high"},
        {"assignee": str(world.secret.id)},
        {"assignee": "none"},
        {"assignee_unavailable": "true"},
        {"label": str(world.label.id)},
        {"parent": "KIN-1"},
        {"q": "Hidden"},
        {"q": "secret"},
        {"q": "1"},
        {"q": "KIN-1"},
    ]
    for filters in list_filters:
        response = client.get(base, params=filters)
        if CALLERS[who][0] is None:
            # No read grant at any scope: the gate answers before any item.
            assert response.status_code == 403, (who, filters)
            continue
        assert _keys(response) <= visible_keys, (who, filters)
        for text in markers:
            assert text not in response.text, (who, filters, text)

    # A filter that names the hidden item answers exactly like a missing one.
    for hidden_filter, missing_filter in (
        ({"parent": "KIN-1"}, {"parent": "KIN-99"}),
        ({"q": "KIN-1"}, {"q": "KIN-99"}),
        ({"assignee": str(world.secret.id)}, {"assignee": str(uuid4())}),
    ):
        first = client.get(base, params=hidden_filter)
        second = client.get(base, params=missing_filter)
        assert _signature(first) == _signature(second), (who, hidden_filter)

    for number in range(1, 7):
        key = f"KIN-{number}"
        response = client.get(f"{base}/{key}")
        if number in hidden:
            missing = client.get(f"{base}/KIN-99")
            assert _signature(response) == _signature(missing), (who, key)
        else:
            assert response.status_code == 200, (who, key, response.text)
            for text in _markers(world, hidden):
                assert text not in response.text, (who, key, text)

    for number in sorted(hidden):
        body = {"title": "Leak attempt"}
        response = client.patch(f"{base}/KIN-{number}", json=body)
        missing = client.patch(f"{base}/KIN-99", json=body)
        assert _signature(response) == _signature(missing), (who, number)

    assignees = client.get(base.replace("/work-items", "/assignees"))
    assert assignees.status_code in (200, 403), (who, assignees.text)
    for text in markers:
        assert text not in assignees.text, (who, text)

    created = client.post(base, json={"title": "Leak new"})
    assert created.status_code in (201, 403), (who, created.text)
    for text in markers:
        assert text not in created.text, (who, text)


def test_every_m2_work_item_route_is_scanned_or_stubbed(db_session):
    """A new M2 route under the project must be added to SCANNED_ROUTES, or to
    the stub list where it answers 501 (M1 pattern)."""
    listed = {(method, path) for method, path, *_ in M2_STUB_ROUTES}
    app_routes = {
        (method, route.path)
        for route in _api_routes(app.routes)
        if route.path.startswith((PROJECT + "/work-items", PROJECT + "/assignees"))
        for method in route.methods
    }
    assert app_routes == listed | SCANNED_ROUTES
