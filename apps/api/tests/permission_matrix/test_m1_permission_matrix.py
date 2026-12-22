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
)

M2_M3_NO_ENDPOINT_PAIRS = {
    *(("work_item", action) for action in ("read", "create", "update", "delete")),
    *(("comment", action) for action in ("read", "create", "update", "delete")),
    *(("state", action) for action in ("read", "create", "update", "delete")),
    *(("label", action) for action in ("read", "create", "update", "delete")),
    ("timeline", "read"),
    *(("dashboard", action) for action in ("read", "create", "update", "delete")),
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


def _matrix_request(client, case, workspace, project, target, target_role, token, body):
    client.cookies.set("kinet_session", token)
    path = case.path.format(
        workspace_slug=workspace.slug,
        project_key=project.key,
        user_id=target.id,
        role_id=uuid4(),
    )
    if body and body.get("role_id") == "__target_role__":
        body = {"role_id": str(target_role.id)}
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
    assert catalog == matrix_pairs | M2_M3_NO_ENDPOINT_PAIRS

    routes = _api_routes(app.routes)
    future_route_pairs = {
        (rule.resource, rule.action)
        for route in routes
        for rule in _access_rules(route.dependant)
        if rule.kind == "can"
    }
    assert future_route_pairs.isdisjoint(M2_M3_NO_ENDPOINT_PAIRS)

    for resource, action in sorted(catalog - M2_M3_NO_ENDPOINT_PAIRS):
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

            positive = _matrix_request(
                client,
                case,
                workspace,
                project,
                target,
                target_role,
                positive_token,
                case.body,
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
