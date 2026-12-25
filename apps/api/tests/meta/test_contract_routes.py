"""Contract guard: every planned endpoint keeps its method, access rule and status."""

from dataclasses import dataclass

from fastapi.routing import APIRoute

from src.main import app
from src.modules.access.deps import ACCESS_MARKER


@dataclass(frozen=True)
class Expected:
    rule: tuple[str, str | None, str | None]
    status: int


PUBLIC = ("public", None, None)
AUTHENTICATED = ("authenticated", None, None)
WORKSPACE_MEMBER = ("workspace_member", None, None)
GODMODE = ("godmode", None, None)


def can(resource: str, action: str) -> tuple[str, str, str]:
    return ("can", resource, action)


_EXPECTED: dict[tuple[str, str], Expected] = {
    ("GET", "/api/v1/health"): Expected(PUBLIC, 200),
    ("GET", "/api/v1/setup"): Expected(PUBLIC, 200),
    ("POST", "/api/v1/setup"): Expected(PUBLIC, 201),
    ("POST", "/api/v1/auth/login"): Expected(PUBLIC, 200),
    ("POST", "/api/v1/auth/forgot-password"): Expected(PUBLIC, 204),
    ("POST", "/api/v1/auth/reset-password"): Expected(PUBLIC, 204),
    ("POST", "/api/v1/auth/activate"): Expected(PUBLIC, 200),
    ("POST", "/api/v1/auth/logout"): Expected(AUTHENTICATED, 204),
    ("GET", "/api/v1/me"): Expected(AUTHENTICATED, 200),
    ("PATCH", "/api/v1/me"): Expected(AUTHENTICATED, 200),
    ("POST", "/api/v1/me/password"): Expected(AUTHENTICATED, 204),
    ("GET", "/api/v1/users"): Expected(GODMODE, 200),
    ("PATCH", "/api/v1/users/{user_id}"): Expected(GODMODE, 200),
    ("GET", "/api/v1/instance/settings"): Expected(GODMODE, 200),
    ("PATCH", "/api/v1/instance/settings"): Expected(GODMODE, 200),
    ("GET", "/api/v1/instance/smtp"): Expected(GODMODE, 200),
    ("PUT", "/api/v1/instance/smtp"): Expected(GODMODE, 200),
    ("POST", "/api/v1/instance/smtp/test"): Expected(GODMODE, 204),
    ("GET", "/api/v1/instance/failed-emails"): Expected(GODMODE, 200),
    ("POST", "/api/v1/instance/failed-emails/{failed_email_id}/retry"): Expected(
        GODMODE, 202
    ),
    ("GET", "/api/v1/instance/email-templates"): Expected(GODMODE, 200),
    ("PUT", "/api/v1/instance/email-templates/{key}/{locale}"): Expected(GODMODE, 200),
    ("POST", "/api/v1/instance/email-templates/{key}/{locale}/preview"): Expected(
        GODMODE, 200
    ),
    ("GET", "/api/v1/workspaces"): Expected(AUTHENTICATED, 200),
    ("POST", "/api/v1/workspaces"): Expected(GODMODE, 201),
    ("GET", "/api/v1/workspaces/{workspace_slug}"): Expected(
        can("workspace", "read"), 200
    ),
    ("PATCH", "/api/v1/workspaces/{workspace_slug}"): Expected(
        can("workspace", "update"), 200
    ),
    ("POST", "/api/v1/workspaces/{workspace_slug}/archive"): Expected(GODMODE, 200),
    ("POST", "/api/v1/workspaces/{workspace_slug}/unarchive"): Expected(GODMODE, 200),
    ("GET", "/api/v1/workspaces/{workspace_slug}/projects"): Expected(
        WORKSPACE_MEMBER, 200
    ),
    ("POST", "/api/v1/workspaces/{workspace_slug}/projects"): Expected(
        can("project", "create"), 201
    ),
    ("GET", "/api/v1/workspaces/{workspace_slug}/projects/{project_key}"): Expected(
        can("project", "read"), 200
    ),
    ("PATCH", "/api/v1/workspaces/{workspace_slug}/projects/{project_key}"): Expected(
        can("project", "update"), 200
    ),
    (
        "POST",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/archive",
    ): Expected(can("project", "delete"), 200),
    (
        "POST",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/unarchive",
    ): Expected(can("project", "delete"), 200),
    ("GET", "/api/v1/workspaces/{workspace_slug}/members"): Expected(
        can("member", "read"), 200
    ),
    ("POST", "/api/v1/workspaces/{workspace_slug}/members"): Expected(
        can("member", "create"), 201
    ),
    ("PATCH", "/api/v1/workspaces/{workspace_slug}/members/{user_id}"): Expected(
        can("member", "update"), 200
    ),
    ("DELETE", "/api/v1/workspaces/{workspace_slug}/members/{user_id}"): Expected(
        can("member", "delete"), 204
    ),
    (
        "POST",
        "/api/v1/workspaces/{workspace_slug}/members/{user_id}/resend-invite",
    ): Expected(can("member", "create"), 202),
    (
        "GET",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/members",
    ): Expected(can("member", "read"), 200),
    (
        "PUT",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/members/{user_id}",
    ): Expected(can("member", "update"), 200),
    (
        "DELETE",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/members/{user_id}",
    ): Expected(can("member", "delete"), 204),
    ("GET", "/api/v1/workspaces/{workspace_slug}/roles"): Expected(
        can("role", "read"), 200
    ),
    ("POST", "/api/v1/workspaces/{workspace_slug}/roles"): Expected(GODMODE, 201),
    ("PATCH", "/api/v1/workspaces/{workspace_slug}/roles/{role_id}"): Expected(
        GODMODE, 200
    ),
    ("DELETE", "/api/v1/workspaces/{workspace_slug}/roles/{role_id}"): Expected(
        GODMODE, 204
    ),
    ("PUT", "/api/v1/workspaces/{workspace_slug}/roles/{role_id}/grants"): Expected(
        GODMODE, 200
    ),
    ("POST", "/api/v1/workspaces/{workspace_slug}/roles/{role_id}/clone"): Expected(
        GODMODE, 201
    ),
    ("GET", "/api/v1/workspaces/{workspace_slug}/assignable-roles"): Expected(
        WORKSPACE_MEMBER, 200
    ),
    ("GET", "/api/v1/permission-catalog"): Expected(AUTHENTICATED, 200),
    ("GET", "/api/v1/workspaces/{workspace_slug}/audit-logs"): Expected(
        WORKSPACE_MEMBER, 200
    ),
    ("GET", "/api/v1/workspaces/{workspace_slug}/audit-logs.csv"): Expected(
        WORKSPACE_MEMBER, 200
    ),
    ("GET", "/api/v1/audit-logs"): Expected(GODMODE, 200),
    ("GET", "/api/v1/audit-logs.csv"): Expected(GODMODE, 200),
    ("GET", "/api/v1/workspaces/{workspace_slug}/audit-actors"): Expected(
        WORKSPACE_MEMBER, 200
    ),
    ("GET", "/api/v1/audit-actors"): Expected(GODMODE, 200),
    (
        "GET",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/states",
    ): Expected(can("state", "read"), 200),
    (
        "POST",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/states",
    ): Expected(can("state", "create"), 201),
    (
        "PATCH",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/states/{state_id}",
    ): Expected(can("state", "update"), 200),
    (
        "DELETE",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/states/{state_id}",
    ): Expected(can("state", "delete"), 204),
    (
        "PUT",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/states/order",
    ): Expected(can("state", "update"), 200),
    (
        "GET",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/labels",
    ): Expected(can("label", "read"), 200),
    (
        "POST",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/labels",
    ): Expected(can("label", "create"), 201),
    (
        "PATCH",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/labels/{label_id}",
    ): Expected(can("label", "update"), 200),
    (
        "DELETE",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/labels/{label_id}",
    ): Expected(can("label", "delete"), 204),
    (
        "GET",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items",
    ): Expected(can("work_item", "read"), 200),
    (
        "POST",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items",
    ): Expected(can("work_item", "create"), 201),
    (
        "GET",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/deleted",
    ): Expected(can("work_item", "delete"), 200),
    (
        "GET",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}",
    ): Expected(can("work_item", "read"), 200),
    (
        "PATCH",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}",
    ): Expected(can("work_item", "update"), 200),
    (
        "DELETE",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}",
    ): Expected(can("work_item", "delete"), 204),
    (
        "POST",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}/restore",
    ): Expected(can("work_item", "delete"), 200),
    (
        "POST",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}/links",
    ): Expected(can("work_item", "update"), 201),
    (
        "DELETE",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}/links/{link_id}",
    ): Expected(can("work_item", "update"), 204),
    (
        "GET",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}/comments",
    ): Expected(can("comment", "read"), 200),
    (
        "POST",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}/comments",
    ): Expected(can("comment", "create"), 201),
    (
        "PATCH",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}/comments/{comment_id}",
    ): Expected(can("comment", "update"), 200),
    (
        "DELETE",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}/comments/{comment_id}",
    ): Expected(can("comment", "delete"), 204),
    (
        "GET",
        "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/assignees",
    ): Expected(can("project", "read"), 200),
}

_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}

_LIST_PATHS = {
    "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/states",
    "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/labels",
    "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items",
    "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/deleted",
    "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/assignees",
    "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/{item_key}/comments",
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
    "/api/v1/workspaces/{workspace_slug}/audit-actors",
    "/api/v1/audit-actors",
}


def _api_routes(routes) -> list[APIRoute]:
    found: list[APIRoute] = []
    for route in routes:
        if isinstance(route, APIRoute):
            found.append(route)
        elif (original := getattr(route, "original_router", None)) is not None:
            found.extend(_api_routes(original.routes))
    return found


def _collect_rules(dependant) -> list:
    rules = []
    for dependency in dependant.dependencies:
        rule = getattr(dependency.call, ACCESS_MARKER, None)
        if rule is not None:
            rules.append(rule)
        rules.extend(_collect_rules(dependency))
    return rules


def _actual_routes() -> dict[tuple[str, str], APIRoute]:
    return {
        (method, route.path): route
        for route in _api_routes(app.routes)
        for method in (route.methods or set())
        if method in _METHODS
    }


def test_every_planned_endpoint_is_registered():
    actual = _actual_routes()

    assert actual.keys() - _EXPECTED.keys() == set(), (
        f"unplanned endpoints: {actual.keys() - _EXPECTED.keys()}"
    )
    assert _EXPECTED.keys() - actual.keys() == set(), (
        f"missing endpoints: {_EXPECTED.keys() - actual.keys()}"
    )


def test_every_endpoint_keeps_its_access_rule_and_status():
    mismatched = []
    for key, expected in _EXPECTED.items():
        route = _actual_routes()[key]
        rules = _collect_rules(route.dependant)
        actual_rule = (
            (rules[0].kind, rules[0].resource, rules[0].action)
            if len(rules) == 1
            else None
        )
        actual_status = route.status_code or 200
        if actual_rule != expected.rule or actual_status != expected.status:
            mismatched.append(
                f"{key}: expected {expected.rule} {expected.status}, "
                f"got {actual_rule} {actual_status}"
            )

    assert mismatched == [], mismatched


def _query_names(path: str) -> set[str]:
    return {
        parameter["name"]
        for parameter in app.openapi()["paths"][path]["get"].get("parameters", [])
    }


def test_archive_filters_exist_on_workspace_and_project_lists():
    assert "include_archived" in _query_names("/api/v1/workspaces")
    assert "include_archived" in _query_names(
        "/api/v1/workspaces/{workspace_slug}/projects"
    )


def test_audit_filters_are_scoped_to_the_right_route():
    workspace = _query_names("/api/v1/workspaces/{workspace_slug}/audit-logs")
    instance = _query_names("/api/v1/audit-logs")

    assert {
        "actor_id",
        "actor_type",
        "resource_type",
        "project",
        "request_id",
    } <= workspace
    assert "workspace" not in workspace
    assert "instance_only" not in workspace

    assert {"workspace", "instance_only", "actor_type"} <= instance


def test_member_project_list_and_audit_names_are_in_the_contract():
    schemas = app.openapi()["components"]["schemas"]

    assert "projects" in schemas["MemberRead"]["properties"]
    member_project = schemas["MemberProjectRead"]["properties"]
    assert {
        "project_key",
        "project_name",
        "role_id",
        "role_name",
        "is_override",
        "has_access",
        "can",
    } <= set(member_project)
    assert "names" in schemas["AuditLogList"]["properties"]


def test_m2_contract_additions_are_in_the_contract():
    schemas = app.openapi()["components"]["schemas"]

    workspace_can = set(schemas["WorkspaceCan"]["properties"])
    assert {"update_member", "delete_member"} <= workspace_can

    role = schemas["RoleRead"]["properties"]
    assert {"workspace_member_count", "override_count", "is_member_admin"} <= set(role)

    member = schemas["MemberRead"]["properties"]
    assert "invite" in member
    assert "invited_at" not in member

    project_member = schemas["ProjectMemberRead"]["properties"]
    assert {"role_id", "role_name", "is_override", "status", "can"} <= set(
        project_member
    )
    assert "ProjectMemberList" in schemas
    assert "request_count" in schemas["AuditLogRead"]["properties"]

    actor = schemas["AuditActorRead"]["properties"]
    assert {"actor_type", "actor_id", "name"} <= set(actor)
    assert "AuditActorList" in schemas


def test_openapi_documents_the_real_error_shape():
    response = app.openapi()["paths"]["/api/v1/setup"]["post"]["responses"]["422"]

    properties = response["content"]["application/json"]["schema"]["properties"]
    assert "error" in properties


def test_unconfigured_smtp_is_representable():
    response = app.openapi()["paths"]["/api/v1/instance/smtp"]["get"]["responses"][
        "200"
    ]

    schema = response["content"]["application/json"]["schema"]
    assert {"SmtpSettingsRead", "null"} <= {
        branch.get("$ref", "").rsplit("/", 1)[-1] or branch.get("type")
        for branch in schema["anyOf"]
    }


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
