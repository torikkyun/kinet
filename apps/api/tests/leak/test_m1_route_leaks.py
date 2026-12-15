from copy import deepcopy
from datetime import timedelta
from uuid import uuid4

from fastapi.routing import APIRoute

from src.core.security import hash_token
from src.core.time import utcnow
from src.main import app
from src.modules.access.deps import ACCESS_MARKER
from src.modules.access.models import Role, RoleGrant
from src.modules.identity.models import AppUser, UserSession
from src.modules.workspaces.models import (
    Project,
    ProjectMembership,
    Workspace,
    WorkspaceMembership,
)

_LEAK_PARAMETERS = {"workspace_slug", "project_key", "user_id", "role_id"}
_EXCLUDED_ROUTES = {
    (
        "GET",
        "/api/v1/workspaces/{workspace_slug}/projects",
    ): "K5 deliberately permits members to list only readable projects, including an empty list for an empty role.",
    (
        "GET",
        "/api/v1/workspaces/{workspace_slug}/assignable-roles",
    ): "WorkspaceMember is the route contract; callers without member grants receive an empty assignable-role list.",
    (
        "GET",
        "/api/v1/workspaces/{workspace_slug}/audit-logs.csv",
    ): "CSV is explicitly deferred and remains a membership-gated 501 stub in slice 6.",
}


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


def _role(session, workspace_id, name, grants):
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


def _principal(session, workspace, name, role_id=None):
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
    if workspace is not None:
        session.add(
            WorkspaceMembership(
                user_id=user.id,
                workspace_id=workspace.id,
                role_id=role_id,
            )
        )
    session.flush()
    return user, token


def _world(session):
    workspace = Workspace(name="Leak test", slug="leak-test")
    session.add(workspace)
    session.flush()
    project = Project(workspace_id=workspace.id, key="KIN", name="Kinet")
    other_project = Project(workspace_id=workspace.id, key="OTH", name="Other")
    session.add_all([project, other_project])
    session.flush()

    empty_role = _role(session, workspace.id, "Empty", set())
    other_project_reader = _role(
        session, workspace.id, "Other project reader", {("project", "read")}
    )
    outsider, outsider_token = _principal(session, None, "Outsider")
    empty_member, empty_token = _principal(
        session, workspace, "Empty member", empty_role.id
    )
    other_member, other_token = _principal(
        session, workspace, "Other-project member", empty_role.id
    )
    target, _target_token = _principal(session, workspace, "Target", empty_role.id)
    session.add(
        ProjectMembership(
            user_id=other_member.id,
            project_id=other_project.id,
            workspace_id=workspace.id,
            role_id=other_project_reader.id,
        )
    )
    session.commit()
    return {
        "workspace": workspace,
        "project": project,
        "other_project": other_project,
        "role": empty_role,
        "user": target,
        "outsider": outsider_token,
        "empty": empty_token,
        "other": other_token,
    }


def _request_body(method, path, role_id):
    if method not in {"PATCH", "POST", "PUT"}:
        return None
    if path == "/api/v1/workspaces/{workspace_slug}":
        return {"name": "Changed"}
    if path.endswith("/projects") and method == "POST":
        return {"key": "NEW", "name": "New project"}
    if "/projects/{project_key}" in path and method == "PATCH":
        return {"name": "Changed"}
    if path == "/api/v1/workspaces/{workspace_slug}/members":
        return {"email": "new-member@example.com"}
    if path.endswith("/members/{user_id}") and method == "PATCH":
        return {"role_id": None}
    if path.endswith("/members/{user_id}") and method == "PUT":
        return {"role_id": str(role_id)}
    if path == "/api/v1/users/{user_id}":
        return {"disabled": True}
    if path.endswith("/roles"):
        return {"name": "New role"}
    if path.endswith("/roles/{role_id}"):
        return {"name": "Changed role"}
    if path.endswith("/roles/{role_id}/grants"):
        return {"grants": []}
    if path.endswith("/roles/{role_id}/clone"):
        return {"name": "Role copy"}
    return {}


def _error_signature(response):
    try:
        body = response.json()
    except ValueError:
        return response.status_code, response.text
    body = deepcopy(body)
    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        body["error"].pop("request_id", None)
    return response.status_code, body


def _path(route, values):
    return route.path_format.format(**values)


def _call(client, route, method, values, role_id):
    body = _request_body(method, route.path, role_id)
    kwargs = {"json": body} if body is not None else {}
    return client.request(method, _path(route, values), **kwargs)


def test_all_workspace_project_user_and_role_routes_hide_unreadable_resources(
    client, db_session
):
    world = _world(db_session)
    routes = [
        (route, method)
        for route in _api_routes(app.routes)
        for method in route.methods or ()
        if set(route.param_convertors) & _LEAK_PARAMETERS
    ]
    assert routes

    excluded = {
        (method, route.path)
        for route, method in routes
        if (method, route.path) in _EXCLUDED_ROUTES
    }
    assert excluded == set(_EXCLUDED_ROUTES)

    all_principals = (
        ("outsider", world["outsider"]),
        ("empty role", world["empty"]),
        ("override in another project", world["other"]),
    )
    for route, method in routes:
        path_parameters = set(route.param_convertors) & _LEAK_PARAMETERS
        real_values = {
            "workspace_slug": world["workspace"].slug,
            "project_key": world["project"].key,
            "user_id": str(world["user"].id),
            "role_id": str(world["role"].id),
        }
        for name in route.param_convertors:
            if name not in real_values:
                real_values[name] = str(uuid4())

        excluded_route = (method, route.path) in _EXCLUDED_ROUTES
        for principal_name, token in all_principals:
            client.cookies.set("kinet_session", token)
            actual = _call(client, route, method, real_values, world["role"].id)
            if excluded_route and principal_name != "outsider":
                if route.path.endswith("/audit-logs.csv"):
                    assert actual.status_code == 501
                    assert actual.json()["error"]["code"] == "NOT_IMPLEMENTED"
                elif route.path.endswith("/projects"):
                    item_keys = {item["key"] for item in actual.json()["items"]}
                    expected_keys = (
                        set()
                        if principal_name == "empty role"
                        else {world["other_project"].key}
                    )
                    assert actual.status_code == 200
                    assert item_keys == expected_keys
                else:
                    assert actual.status_code == 200
                    assert actual.json()["items"] == []
                continue

            for name in path_parameters:
                missing_values = dict(real_values)
                if name == "workspace_slug":
                    missing_values[name] = "missing-space"
                elif name == "project_key":
                    missing_values[name] = "MISS"
                else:
                    missing_values[name] = str(uuid4())
                missing = _call(client, route, method, missing_values, world["role"].id)
                assert _error_signature(actual) == _error_signature(missing), (
                    principal_name,
                    method,
                    route.path,
                    name,
                    actual.text,
                    missing.text,
                )
                assert actual.status_code == 404, (
                    principal_name,
                    method,
                    route.path,
                    actual.text,
                )
