from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID, uuid4

from fastapi.routing import APIRoute
from sqlalchemy import select

from src.core.security import hash_token
from src.core.time import utcnow
from src.main import app
from src.modules.access.deps import ACCESS_MARKER
from src.modules.access.models import PermissionCatalog, Role, RoleGrant
from src.modules.audit.models import AuditLog
from src.modules.identity.models import AppUser, UserSession
from src.modules.work_items.models import Label, State, WorkItem
from src.modules.work_items.service import seed_project_states
from src.modules.workspaces.models import (
    Project,
    ProjectMembership,
    Workspace,
    WorkspaceMembership,
)


@dataclass(frozen=True)
class MatrixCase:
    resource: str
    action: str
    scope: str
    method: str
    path: str
    allowed_status: int
    body: dict | None = None
    helpers: tuple[tuple[str, str], ...] = ()
    denied_helpers: tuple[tuple[str, str], ...] = ()
    query: str = ""


# State and label routes, both role scopes. `__state_order__` is the current order.
_M2_ENTITY_CASES = (
    ("state", "read", "GET", "/states", 200, None, ""),
    (
        "state",
        "create",
        "POST",
        "/states",
        201,
        {"name": "Review", "category": "started"},
        "",
    ),
    ("state", "update", "PATCH", "/states/{state_id}", 200, {"name": "Renamed"}, ""),
    (
        "state",
        "delete",
        "DELETE",
        "/states/{state_id}",
        204,
        None,
        "?move_to={move_to}",
    ),
    (
        "state",
        "update",
        "PUT",
        "/states/order",
        200,
        {"state_ids": "__state_order__"},
        "",
    ),
    ("label", "read", "GET", "/labels", 200, None, ""),
    ("label", "create", "POST", "/labels", 201, {"name": "Bug", "color": "red"}, ""),
    ("label", "update", "PATCH", "/labels/{label_id}", 200, {"name": "Bug 2"}, ""),
    ("label", "delete", "DELETE", "/labels/{label_id}", 204, None, ""),
    ("work_item", "read", "GET", "/work-items", 200, None, ""),
    ("work_item", "create", "POST", "/work-items", 201, {"title": "Matrix item"}, ""),
    (
        "work_item",
        "update",
        "PATCH",
        "/work-items/{item_key}",
        200,
        {"title": "Matrix edit"},
        "",
    ),
)


def _entity_helpers(resource, action):
    # Editing an item first needs to read it.
    if (resource, action) == ("work_item", "update"):
        return (("project", "read"), ("work_item", "read"))
    return (("project", "read"),)


MATRIX_CASES = (
    MatrixCase(
        "workspace",
        "read",
        "workspace",
        "GET",
        "/api/v1/workspaces/{workspace_slug}",
        200,
    ),
    MatrixCase(
        "workspace",
        "update",
        "workspace",
        "PATCH",
        "/api/v1/workspaces/{workspace_slug}",
        200,
        {"name": "Updated workspace"},
        helpers=(("workspace", "read"),),
        denied_helpers=(("workspace", "read"),),
    ),
    MatrixCase(
        "project",
        "create",
        "workspace",
        "POST",
        "/api/v1/workspaces/{workspace_slug}/projects",
        201,
        {"key": "NEW", "name": "New project"},
        denied_helpers=(("workspace", "read"),),
    ),
    MatrixCase(
        "project",
        "read",
        "project",
        "GET",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}",
        200,
    ),
    MatrixCase(
        "project",
        "read",
        "workspace",
        "GET",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}",
        200,
    ),
    MatrixCase(
        "project",
        "update",
        "project",
        "PATCH",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}",
        200,
        {"name": "Updated project"},
        helpers=(("project", "read"),),
        denied_helpers=(("project", "read"),),
    ),
    MatrixCase(
        "project",
        "update",
        "workspace",
        "PATCH",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}",
        200,
        {"name": "Updated project"},
        helpers=(("project", "read"),),
        denied_helpers=(("project", "read"),),
    ),
    MatrixCase(
        "project",
        "delete",
        "project",
        "POST",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/archive",
        200,
        helpers=(("project", "read"),),
        denied_helpers=(("project", "read"),),
    ),
    MatrixCase(
        "project",
        "delete",
        "workspace",
        "POST",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/archive",
        200,
        helpers=(("project", "read"),),
        denied_helpers=(("project", "read"),),
    ),
    MatrixCase(
        "member",
        "read",
        "workspace",
        "GET",
        "/api/v1/workspaces/{workspace_slug}/members",
        200,
    ),
    MatrixCase(
        "member",
        "create",
        "workspace",
        "POST",
        "/api/v1/workspaces/{workspace_slug}/members",
        # No SMTP in this world: SMTP_NOT_CONFIGURED is only reached past every gate.
        409,
        {"email": "new-member@example.com"},
        denied_helpers=(("member", "read"),),
    ),
    MatrixCase(
        "member",
        "update",
        "workspace",
        "PATCH",
        "/api/v1/workspaces/{workspace_slug}/members/{user_id}",
        200,
        {"role_id": None},
        helpers=(("member", "read"),),
        denied_helpers=(("member", "read"),),
    ),
    MatrixCase(
        "member",
        "delete",
        "workspace",
        "DELETE",
        "/api/v1/workspaces/{workspace_slug}/members/{user_id}",
        204,
        helpers=(("member", "read"),),
        denied_helpers=(("member", "read"),),
    ),
    MatrixCase(
        "role",
        "read",
        "workspace",
        "GET",
        "/api/v1/workspaces/{workspace_slug}/roles",
        200,
    ),
    MatrixCase(
        "member",
        "read",
        "project",
        "GET",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/members",
        200,
        helpers=(("project", "read"),),
        denied_helpers=(("project", "read"),),
    ),
    MatrixCase(
        "member",
        "read",
        "workspace",
        "GET",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/members",
        200,
        helpers=(("project", "read"),),
        denied_helpers=(("project", "read"),),
    ),
    MatrixCase(
        "member",
        "update",
        "project",
        "PUT",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/members/{user_id}",
        200,
        {"role_id": "__target_role__"},
        helpers=(("member", "read"), ("project", "read")),
        denied_helpers=(("member", "read"), ("project", "read")),
    ),
    MatrixCase(
        "member",
        "update",
        "workspace",
        "PUT",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/members/{user_id}",
        200,
        {"role_id": "__target_role__"},
        helpers=(("member", "read"), ("project", "read")),
        denied_helpers=(("member", "read"), ("project", "read")),
    ),
    MatrixCase(
        "member",
        "delete",
        "project",
        "DELETE",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/members/{user_id}",
        204,
        helpers=(("member", "read"), ("project", "read")),
        denied_helpers=(("member", "read"), ("project", "read")),
    ),
    MatrixCase(
        "member",
        "delete",
        "workspace",
        "DELETE",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/members/{user_id}",
        204,
        helpers=(("member", "read"), ("project", "read")),
        denied_helpers=(("member", "read"), ("project", "read")),
    ),
    MatrixCase(
        "audit_log",
        "read",
        "workspace",
        "GET",
        "/api/v1/workspaces/{workspace_slug}/audit-logs",
        200,
    ),
    MatrixCase(
        "audit_log",
        "read",
        "project",
        "GET",
        "/api/v1/workspaces/{workspace_slug}/audit-logs",
        200,
        helpers=(("project", "read"),),
        denied_helpers=(("project", "read"),),
    ),
) + tuple(
    MatrixCase(
        resource,
        action,
        scope,
        method,
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}" + path,
        allowed,
        body,
        helpers=_entity_helpers(resource, action),
        denied_helpers=() if action == "read" else (("project", "read"),),
        query=query,
    )
    for resource, action, method, path, allowed, body, query in _M2_ENTITY_CASES
    for scope in ("project", "workspace")
)

M2_M3_NO_ENDPOINT_PAIRS = {
    ("timeline", "read"),
    *(("dashboard", action) for action in ("read", "create", "update", "delete")),
}

# Pairs whose routes exist but still answer 501. Once a slice implements a route,
# move its pair out of this set: the test below then fails until it does.
M2_STUB_PAIRS = {
    ("work_item", "delete"),
    *(("comment", action) for action in ("read", "create", "update", "delete")),
}

_PROJECT_PATH = "/api/v1/workspaces/{workspace_slug}/projects/{project_key}"
_ITEM_PATH = _PROJECT_PATH + "/work-items/{item_key}"
_SOME_UUID = "0196f0a4-0000-7000-8000-000000000001"
# (method, path, pair, json body, query string) for every M2 stub route.
M2_STUB_ROUTES = (
    ("GET", _PROJECT_PATH + "/work-items/deleted", ("work_item", "delete"), None, ""),
    ("DELETE", _ITEM_PATH, ("work_item", "delete"), None, ""),
    ("POST", _ITEM_PATH + "/restore", ("work_item", "delete"), None, ""),
    (
        "POST",
        _ITEM_PATH + "/links",
        ("work_item", "update"),
        {"type": "blocks", "target_key": "KIN-2"},
        "",
    ),
    ("DELETE", _ITEM_PATH + "/links/{link_id}", ("work_item", "update"), None, ""),
    ("GET", _ITEM_PATH + "/comments", ("comment", "read"), None, ""),
    ("POST", _ITEM_PATH + "/comments", ("comment", "create"), {"body": "Stub"}, ""),
    (
        "PATCH",
        _ITEM_PATH + "/comments/{comment_id}",
        ("comment", "update"),
        {"body": "Stub 2"},
        "",
    ),
    ("DELETE", _ITEM_PATH + "/comments/{comment_id}", ("comment", "delete"), None, ""),
)


def _api_routes(routes) -> list[APIRoute]:
    found = []
    for route in routes:
        if isinstance(route, APIRoute):
            found.append(route)
        else:
            original = getattr(route, "original_router", None)
            if original is not None:
                found.extend(_api_routes(original.routes))
    return found


def _access_rules(dependant) -> list:
    rules = []
    for dependency in dependant.dependencies:
        rule = getattr(dependency.call, ACCESS_MARKER, None)
        if rule is not None:
            rules.append(rule)
        rules.extend(_access_rules(dependency))
    return rules


def _role(session, workspace_id: UUID, name: str, grants) -> Role:
    role = Role(workspace_id=workspace_id, name=name)
    session.add(role)
    session.flush()
    session.add_all(
        [
            RoleGrant(
                role_id=role.id,
                resource=resource,
                action=action,
                scope="all",
                field_groups=[],
            )
            for resource, action in grants
        ]
    )
    session.flush()
    return role


def _add_principal(session, workspace, project, name, grants, scope):
    role = _role(session, workspace.id, name, grants)
    token = uuid4().hex
    now = utcnow()
    user = AppUser(
        email=f"{uuid4().hex}@example.com",
        name=name,
        status="active",
    )
    session.add(user)
    session.flush()
    session.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(token),
            created_at=now,
            last_used_at=now,
            expires_at=now + timedelta(days=1),
            ip="127.0.0.1",
        )
    )
    session.add(
        WorkspaceMembership(
            user_id=user.id,
            workspace_id=workspace.id,
            role_id=role.id if scope == "workspace" else None,
        )
    )
    session.flush()
    if scope == "project":
        session.add(
            ProjectMembership(
                user_id=user.id,
                project_id=project.id,
                workspace_id=workspace.id,
                role_id=role.id,
            )
        )
    session.flush()
    return token


def _world(session, case, positive_grants, denied_grants):
    suffix = uuid4().hex[:12]
    workspace = Workspace(name="Matrix", slug=f"matrix-{suffix}")
    session.add(workspace)
    session.flush()
    project = Project(workspace_id=workspace.id, key="KIN", name="Kinet")
    session.add(project)
    session.flush()
    if case.resource in ("state", "label", "work_item"):
        seed_project_states(session, project)
        if case.resource == "label":
            session.add(Label(project_id=project.id, name="Seeded", color="gray"))
        session.flush()

    positive_token = _add_principal(
        session, workspace, project, "Positive", positive_grants, case.scope
    )
    denied_token = _add_principal(
        session, workspace, project, "Denied", denied_grants, case.scope
    )

    target_role = _role(session, workspace.id, "Target", {("project", "read")})
    target = AppUser(
        email=f"{uuid4().hex}@example.com",
        name="Target",
        status="active",
    )
    session.add(target)
    session.flush()
    session.add(WorkspaceMembership(user_id=target.id, workspace_id=workspace.id))
    session.flush()
    if "projects/{project_key}/members" in case.path:
        session.add(
            ProjectMembership(
                user_id=target.id,
                project_id=project.id,
                workspace_id=workspace.id,
                role_id=target_role.id,
            )
        )

    if (case.resource, case.action) == ("work_item", "update"):
        state = session.scalar(
            select(State).where(State.project_id == project.id, State.name == "Todo")
        )
        session.add(
            WorkItem(
                project_id=project.id,
                number=1,
                title="Matrix",
                state_id=state.id,
                created_by_id=target.id,
            )
        )
        session.flush()

    audit_request_id = f"matrix-{suffix}"
    if (case.resource, case.action) == ("audit_log", "read"):
        session.add(
            AuditLog(
                actor_type="system",
                workspace_id=workspace.id,
                project_id=project.id if case.scope == "project" else None,
                resource_type="workspace",
                action="update",
                changes={},
                request_id=audit_request_id,
            )
        )

    session.commit()
    return (
        workspace,
        project,
        target,
        target_role,
        positive_token,
        denied_token,
        audit_request_id,
    )


def _entity_ids(session, project) -> dict:
    states = session.scalars(
        select(State).where(State.project_id == project.id).order_by(State.position)
    ).all()
    by_name = {state.name: state.id for state in states}
    label = session.scalars(select(Label).where(Label.project_id == project.id)).first()
    return {
        "state_id": by_name.get("In Progress", uuid4()),
        "move_to": by_name.get("Todo", uuid4()),
        "label_id": label.id if label else uuid4(),
        "state_order": [state.id for state in states],
    }


def _matrix_request(
    client, case, workspace, project, target, target_role, token, body, ids
):
    client.cookies.set("kinet_session", token)
    fields = dict(
        ids,
        workspace_slug=workspace.slug,
        project_key=project.key,
        user_id=target.id,
        role_id=uuid4(),
        item_key="KIN-1",
    )
    path = case.path.format(**fields) + case.query.format(**fields)
    if body and body.get("role_id") == "__target_role__":
        body = {"role_id": str(target_role.id)}
    if body and body.get("state_ids") == "__state_order__":
        body = {"state_ids": [str(state_id) for state_id in ids["state_order"]]}
    kwargs = {"json": body} if body is not None else {}
    return client.request(case.method, path, **kwargs)


def test_seeded_catalog_permission_matrix(client, db_session):
    catalog = {
        (entry.resource, entry.action)
        for entry in db_session.scalars(select(PermissionCatalog))
    }
    cases_by_pair = {}
    for case in MATRIX_CASES:
        cases_by_pair.setdefault((case.resource, case.action), []).append(case)
    matrix_pairs = set(cases_by_pair)
    assert catalog == matrix_pairs | M2_M3_NO_ENDPOINT_PAIRS | M2_STUB_PAIRS

    routes = _api_routes(app.routes)
    future_route_pairs = {
        (rule.resource, rule.action)
        for route in routes
        for rule in _access_rules(route.dependant)
        if rule.kind == "can"
    }
    assert future_route_pairs.isdisjoint(M2_M3_NO_ENDPOINT_PAIRS)

    for resource, action in sorted(catalog - M2_M3_NO_ENDPOINT_PAIRS - M2_STUB_PAIRS):
        cases = cases_by_pair.get((resource, action), [])
        assert cases, f"catalog pair has no M1 endpoint case: {(resource, action)}"
        for case in cases:
            matches = [
                route
                for route in routes
                if route.path == case.path and case.method in (route.methods or set())
            ]
            assert len(matches) == 1, (
                resource,
                action,
                case.scope,
                case.method,
                case.path,
            )
            if resource == "audit_log":
                assert any(
                    rule.kind == "workspace_member"
                    for rule in _access_rules(matches[0].dependant)
                )
            else:
                assert any(
                    rule.kind == "can"
                    and (rule.resource, rule.action) == (resource, action)
                    for rule in _access_rules(matches[0].dependant)
                )

            grant = (resource, action)
            positive_grants = {grant, *case.helpers}
            denied_grants = set(case.denied_helpers)
            assert grant in positive_grants
            assert grant not in denied_grants
            world = _world(db_session, case, positive_grants, denied_grants)
            (
                workspace,
                project,
                target,
                target_role,
                positive_token,
                denied_token,
                audit_request_id,
            ) = world
            ids = _entity_ids(db_session, project)

            positive = _matrix_request(
                client,
                case,
                workspace,
                project,
                target,
                target_role,
                positive_token,
                case.body,
                ids,
            )
            assert positive.status_code == case.allowed_status, (
                resource,
                action,
                case.scope,
                case.method,
                case.path,
                positive.text,
            )
            if (resource, action) == ("audit_log", "read"):
                assert [item["request_id"] for item in positive.json()["items"]] == [
                    audit_request_id
                ], (case.method, case.path, positive.text)

            denied = _matrix_request(
                client,
                case,
                workspace,
                project,
                target,
                target_role,
                denied_token,
                case.body,
                ids,
            )
            expected_denial = 404
            if case.action != "read" and case.denied_helpers:
                expected_denial = 403
            assert denied.status_code == expected_denial, (
                resource,
                action,
                case.scope,
                case.method,
                case.path,
                denied.text,
            )


def test_m2_stub_route_list_matches_the_app_routes():
    # Every M2 route under the project must be listed above, so a new route
    # cannot skip the 501 check.
    prefixes = ("/work-items", "/assignees")
    app_routes = {
        (method, route.path)
        for route in _api_routes(app.routes)
        if route.path.startswith(tuple(_PROJECT_PATH + p for p in prefixes))
        for method in route.methods
    }
    listed = {(method, path) for method, path, _, _, _ in M2_STUB_ROUTES}
    # Implemented routes are covered by the matrix and the integration tests.
    implemented = {
        ("GET", _PROJECT_PATH + "/work-items"),
        ("POST", _PROJECT_PATH + "/work-items"),
        ("GET", _ITEM_PATH),
        ("PATCH", _ITEM_PATH),
        ("GET", _PROJECT_PATH + "/assignees"),
    }
    assert app_routes == listed | implemented


def test_m2_stub_routes_answer_501_for_a_full_grant(client, db_session):
    routes = _api_routes(app.routes)
    # The link routes stay 501 under the update pair; PATCH itself is implemented.
    assert {pair for _, _, pair, _, _ in M2_STUB_ROUTES} == M2_STUB_PAIRS | {
        ("work_item", "update")
    }

    for resource, action in sorted(M2_STUB_PAIRS):
        assert any(
            (rule.resource, rule.action) == (resource, action)
            for route in routes
            for rule in _access_rules(route.dependant)
            if rule.kind == "can"
        ), (resource, action)

    for method, path, pair, body, query in M2_STUB_ROUTES:
        case = MatrixCase(
            pair[0],
            pair[1],
            "project",
            method,
            path,
            501,
            body,
            helpers=(("project", "read"),),
        )
        workspace, project, _target, _target_role, token, _denied, _rid = _world(
            db_session, case, {pair, ("project", "read")}, set()
        )
        client.cookies.set("kinet_session", token)
        url = path.format(
            workspace_slug=workspace.slug,
            project_key=project.key,
            state_id=uuid4(),
            label_id=uuid4(),
            link_id=uuid4(),
            comment_id=uuid4(),
            item_key="KIN-1",
        )
        response = client.request(method, url + query, json=body)

        assert response.status_code == 501, (method, path, response.text)
        assert response.json()["error"]["code"] == "NOT_IMPLEMENTED", (method, path)
