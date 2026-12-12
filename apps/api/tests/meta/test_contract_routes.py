"""Contract guard: every endpoint from the M1 plan exists with the same methods."""

from fastapi.routing import APIRoute

from src.main import app

_EXPECTED = {
    ("GET", "/api/v1/health"),
    ("GET", "/api/v1/setup"),
    ("POST", "/api/v1/setup"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/forgot-password"),
    ("POST", "/api/v1/auth/reset-password"),
    ("POST", "/api/v1/auth/activate"),
    ("POST", "/api/v1/auth/logout"),
    ("GET", "/api/v1/me"),
    ("PATCH", "/api/v1/me"),
    ("POST", "/api/v1/me/password"),
    ("GET", "/api/v1/users"),
    ("PATCH", "/api/v1/users/{user_id}"),
    ("GET", "/api/v1/instance/settings"),
    ("PATCH", "/api/v1/instance/settings"),
    ("GET", "/api/v1/instance/smtp"),
    ("PUT", "/api/v1/instance/smtp"),
    ("POST", "/api/v1/instance/smtp/test"),
    ("GET", "/api/v1/instance/failed-emails"),
    ("POST", "/api/v1/instance/failed-emails/{failed_email_id}/retry"),
    ("GET", "/api/v1/instance/email-templates"),
    ("PUT", "/api/v1/instance/email-templates/{key}/{locale}"),
    ("POST", "/api/v1/instance/email-templates/{key}/{locale}/preview"),
    ("GET", "/api/v1/workspaces"),
    ("POST", "/api/v1/workspaces"),
    ("GET", "/api/v1/workspaces/{workspace_slug}"),
    ("PATCH", "/api/v1/workspaces/{workspace_slug}"),
    ("POST", "/api/v1/workspaces/{workspace_slug}/archive"),
    ("POST", "/api/v1/workspaces/{workspace_slug}/unarchive"),
    ("GET", "/api/v1/workspaces/{workspace_slug}/projects"),
    ("POST", "/api/v1/workspaces/{workspace_slug}/projects"),
    ("GET", "/api/v1/workspaces/{workspace_slug}/projects/{project_key}"),
    ("PATCH", "/api/v1/workspaces/{workspace_slug}/projects/{project_key}"),
    ("POST", "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/archive"),
    ("POST", "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/unarchive"),
    ("GET", "/api/v1/workspaces/{workspace_slug}/members"),
    ("POST", "/api/v1/workspaces/{workspace_slug}/members"),
    ("PATCH", "/api/v1/workspaces/{workspace_slug}/members/{user_id}"),
    ("DELETE", "/api/v1/workspaces/{workspace_slug}/members/{user_id}"),
    ("POST", "/api/v1/workspaces/{workspace_slug}/members/{user_id}/resend-invite"),
    (
        "GET",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/members",
    ),
    (
        "PUT",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/members/{user_id}",
    ),
    (
        "DELETE",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/members/{user_id}",
    ),
    ("GET", "/api/v1/workspaces/{workspace_slug}/roles"),
    ("POST", "/api/v1/workspaces/{workspace_slug}/roles"),
    ("PATCH", "/api/v1/workspaces/{workspace_slug}/roles/{role_id}"),
    ("DELETE", "/api/v1/workspaces/{workspace_slug}/roles/{role_id}"),
    ("PUT", "/api/v1/workspaces/{workspace_slug}/roles/{role_id}/grants"),
    ("POST", "/api/v1/workspaces/{workspace_slug}/roles/{role_id}/clone"),
    ("GET", "/api/v1/workspaces/{workspace_slug}/assignable-roles"),
    ("GET", "/api/v1/permission-catalog"),
    ("GET", "/api/v1/workspaces/{workspace_slug}/audit-logs"),
    ("GET", "/api/v1/workspaces/{workspace_slug}/audit-logs.csv"),
    ("GET", "/api/v1/audit-logs"),
    ("GET", "/api/v1/audit-logs.csv"),
}

_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}

_LIST_PATHS = {
    "/api/v1/users",
    "/api/v1/workspaces",
    "/api/v1/workspaces/{workspace_slug}/projects",
    "/api/v1/workspaces/{workspace_slug}/members",
    "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/members",
    "/api/v1/workspaces/{workspace_slug}/roles",
    "/api/v1/workspaces/{workspace_slug}/assignable-roles",
    "/api/v1/permission-catalog",
    "/api/v1/instance/failed-emails",
    "/api/v1/instance/email-templates",
    "/api/v1/workspaces/{workspace_slug}/audit-logs",
    "/api/v1/audit-logs",
}


def _api_routes(routes) -> list[APIRoute]:
    found: list[APIRoute] = []
    for route in routes:
        if isinstance(route, APIRoute):
            found.append(route)
        elif (original := getattr(route, "original_router", None)) is not None:
            found.extend(_api_routes(original.routes))
    return found


def test_every_planned_endpoint_is_registered():
    actual = {
        (method, route.path)
        for route in _api_routes(app.routes)
        for method in (route.methods or set())
        if method in _METHODS
    }

    assert actual - _EXPECTED == set(), f"unplanned endpoints: {actual - _EXPECTED}"
    assert _EXPECTED - actual == set(), f"missing endpoints: {_EXPECTED - actual}"


def test_list_routes_use_the_cursor_convention():
    schema = app.openapi()

    for path in _LIST_PATHS:
        parameters = {
            parameter["name"]: parameter
            for parameter in schema["paths"][path]["get"].get("parameters", [])
        }
        assert {"cursor", "limit"} <= set(parameters), path
        limit = parameters["limit"]["schema"]
        assert limit["default"] == 50
        assert limit["minimum"] == 1
        assert limit["maximum"] == 200
