"""The real route gates: 401 -> 404 -> 403 -> 409, K5 and leak equality."""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event, select

from src.core.context import RequestContextMiddleware
from src.core.db import SessionLocal, engine
from src.core.errors import register_exception_handlers
from src.core.security import generate_token, hash_token
from src.core.time import utcnow
from src.main import app
from src.modules.access import policy
from src.modules.access.catalog import DEFAULT_ROLE_GRANTS, Grant
from src.modules.access.deps import SESSION_COOKIE, Can
from src.modules.access.models import PermissionCatalog, Role, RoleGrant
from src.modules.access.service import (
    can_for_members,
    can_for_project_members,
    can_for_projects,
    can_for_workspaces,
    project_grants,
    workspace_grants,
)
from src.modules.audit.models import AuditLog
from src.modules.identity.models import AppUser, UserSession
from src.modules.work_items.models import State, WorkItem
from src.modules.work_items.service import seed_project_states
from src.modules.workspaces.models import (
    Invitation,
    Project,
    ProjectMembership,
    Workspace,
    WorkspaceMembership,
)
from src.modules.workspaces.schemas import ProjectUpdate
from src.modules.workspaces.service import update_project

_ORIGIN = "http://localhost:3101"
_BASE_URL = "https://testserver"


def _user(session, *, is_godmode=False) -> AppUser:
    user = AppUser(
        email=f"{uuid4().hex}@example.com",
        name="Person",
        status="active",
        is_godmode=is_godmode,
    )
    session.add(user)
    session.commit()
    return user


def _role(session, workspace: Workspace, name: str, grants) -> Role:
    role = Role(workspace_id=workspace.id, name=name)
    session.add(role)
    session.flush()
    for grant in grants:
        session.add(
            RoleGrant(
                role_id=role.id,
                resource=grant.resource,
                action=grant.action,
                scope=grant.scope,
                field_groups=list(grant.field_groups),
            )
        )
    session.commit()
    return role


def _workspace(session, slug: str = "acme") -> tuple[Workspace, dict[str, Role]]:
    workspace = Workspace(name="ACME", slug=slug)
    session.add(workspace)
    session.flush()
    roles = {
        name: _role(session, workspace, name, grants)
        for name, grants in DEFAULT_ROLE_GRANTS.items()
    }
    return workspace, roles


def _project(session, workspace: Workspace, key: str = "KIN") -> Project:
    project = Project(workspace_id=workspace.id, key=key, name="Kinet")
    session.add(project)
    session.commit()
    return project


def _member(session, user, workspace, role=None) -> None:
    session.add(
        WorkspaceMembership(
            user_id=user.id,
            workspace_id=workspace.id,
            role_id=role.id if role is not None else None,
        )
    )
    session.commit()


def _override(session, user, project, role) -> None:
    session.add(
        ProjectMembership(
            user_id=user.id,
            project_id=project.id,
            workspace_id=project.workspace_id,
            role_id=role.id,
        )
    )
    session.commit()


def _login(client, session, user) -> None:
    token = generate_token()
    session.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(token),
            last_used_at=utcnow(),
            expires_at=utcnow() + timedelta(days=30),
        )
    )
    session.commit()
    client.headers["Cookie"] = f"{SESSION_COOKIE}={token}"


def _world(session) -> SimpleNamespace:
    workspace, roles = _workspace(session)
    project = _project(session, workspace)
    owner = _user(session)
    member = _user(session)
    viewer = _user(session)
    empty = _user(session)
    outsider = _user(session)
    _member(session, owner, workspace, roles["Owner"])
    _member(session, member, workspace, roles["Member"])
    _member(session, viewer, workspace, roles["Viewer"])
    _member(session, empty, workspace, None)
    return SimpleNamespace(
        workspace=workspace,
        roles=roles,
        project=project,
        owner=owner,
        member=member,
        viewer=viewer,
        empty=empty,
        outsider=outsider,
    )


def _signature(response) -> tuple:
    error = response.json()["error"]
    return response.status_code, error["code"], error["params"]


def _body_without_request_id(response) -> dict:
    payload = response.json()
    payload["error"].pop("request_id", None)
    return payload


def _request_audit_rows(request_id: str) -> list[AuditLog]:
    with SessionLocal() as session:
        return session.scalars(
            select(AuditLog).where(AuditLog.request_id == request_id)
        ).all()


def _count_queries(call) -> tuple[object, int]:
    statements: list[str] = []

    def listener(_connection, _cursor, statement, _parameters, _context, _many):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", listener)
    try:
        response = call()
    finally:
        event.remove(engine, "before_cursor_execute", listener)
    return response, len(statements)


def _parallel_role_create(token: str, workspace_slug: str, name: str):
    barrier = threading.Barrier(2)

    def request():
        with TestClient(
            app, headers={"Origin": _ORIGIN}, base_url=_BASE_URL
        ) as local_client:
            local_client.headers["Cookie"] = f"{SESSION_COOKIE}={token}"
            barrier.wait(timeout=10)
            response = local_client.post(
                f"/api/v1/workspaces/{workspace_slug}/roles", json={"name": name}
            )
            return response.status_code, response.json()

    with ThreadPoolExecutor(max_workers=2) as executor:
        return list(executor.map(lambda _: request(), range(2)))


def test_no_session_is_401_even_for_a_missing_workspace(client):
    response = client.get("/api/v1/workspaces/does-not-exist")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_a_member_gets_404_for_a_missing_workspace(client, db_session):
    world = _world(db_session)
    _login(client, db_session, world.viewer)

    response = client.get("/api/v1/workspaces/missing")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_a_non_member_cannot_tell_another_workspace_from_a_missing_one(
    client, db_session
):
    world = _world(db_session)
    _login(client, db_session, world.outsider)

    foreign = client.get("/api/v1/workspaces/acme")
    missing = client.get("/api/v1/workspaces/ghost")

    assert foreign.status_code == missing.status_code == 404
    assert _body_without_request_id(foreign) == _body_without_request_id(missing)


def test_a_member_with_an_empty_role_cannot_read_the_workspace(client, db_session):
    """The workspace is only reachable through GET /workspaces, which lists it."""
    world = _world(db_session)
    _login(client, db_session, world.empty)

    missing = client.get("/api/v1/workspaces/ghost")
    response = client.get("/api/v1/workspaces/acme")

    assert _signature(response) == _signature(missing)


def test_a_reader_without_the_write_grant_gets_403(client, db_session):
    world = _world(db_session)
    _login(client, db_session, world.viewer)

    response = client.patch("/api/v1/workspaces/acme", json={"name": "Renamed"})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_a_project_of_another_workspace_looks_like_a_missing_project(
    client, db_session
):
    world = _world(db_session)
    other, _ = _workspace(db_session, "other")
    _project(db_session, other, "OTH")
    _login(client, db_session, world.viewer)

    foreign = client.get("/api/v1/workspaces/acme/projects/OTH")
    missing = client.get("/api/v1/workspaces/acme/projects/NOPE")

    assert foreign.status_code == missing.status_code == 404
    assert _body_without_request_id(foreign) == _body_without_request_id(missing)


def test_an_archived_workspace_allows_reads_but_not_writes(client, db_session):
    world = _world(db_session)
    world.workspace.archived_at = utcnow()
    db_session.add(world.workspace)
    db_session.commit()
    _login(client, db_session, world.owner)

    workspace = client.get("/api/v1/workspaces/acme")
    assert workspace.status_code == 200
    assert workspace.json()["archived_at"] is not None
    response = client.patch("/api/v1/workspaces/acme", json={"name": "Renamed"})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ARCHIVED"


def test_an_archived_project_blocks_writes_but_not_unarchive(client, db_session):
    world = _world(db_session)
    world.project.archived_at = utcnow()
    db_session.add(world.project)
    db_session.commit()
    _login(client, db_session, world.owner)

    project = client.get("/api/v1/workspaces/acme/projects/KIN")
    assert project.status_code == 200
    assert project.json()["archived_at"] is not None
    blocked = client.patch(
        "/api/v1/workspaces/acme/projects/KIN", json={"name": "Renamed"}
    )
    unarchive = client.post("/api/v1/workspaces/acme/projects/KIN/unarchive")

    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "ARCHIVED"
    assert unarchive.status_code == 200
    assert unarchive.json()["archived_at"] is None
    assert unarchive.json()["can"]["update"] is True


def test_revoking_a_membership_takes_effect_on_the_next_request(client, db_session):
    world = _world(db_session)
    _login(client, db_session, world.viewer)
    projects = client.get("/api/v1/workspaces/acme/projects")
    assert projects.status_code == 200
    assert [item["key"] for item in projects.json()["items"]] == ["KIN"]

    membership = db_session.get(
        WorkspaceMembership, (world.viewer.id, world.workspace.id)
    )
    db_session.delete(membership)
    db_session.commit()

    response = client.get("/api/v1/workspaces/acme/projects")

    assert response.status_code == 404


def test_revoking_a_membership_skips_the_archive_step(client, db_session):
    world = _world(db_session)
    world.workspace.archived_at = utcnow()
    db_session.add(world.workspace)
    db_session.commit()
    _login(client, db_session, world.owner)

    response = client.delete(f"/api/v1/workspaces/acme/members/{world.viewer.id}")

    assert response.status_code == 204


def test_archive_workspace_sets_state_audits_once_and_leaves_projects(
    client, db_session
):
    world = _world(db_session)
    old = utcnow() - timedelta(days=2)
    world.workspace.updated_at = old
    db_session.add(world.workspace)
    db_session.commit()
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)

    response = client.post("/api/v1/workspaces/acme/archive")

    assert response.status_code == 200
    body = response.json()
    assert body["archived_at"] is not None
    assert datetime.fromisoformat(body["updated_at"]) > old
    rows = _request_audit_rows(response.headers["x-request-id"])
    assert len(rows) == 1
    row = rows[0]
    assert row.resource_type == "workspace"
    assert row.resource_id == str(world.workspace.id)
    assert row.workspace_id == world.workspace.id
    assert row.project_id is None
    assert row.action == "archive"
    assert row.actor_id == god.id
    archived_at = row.changes["archived_at"]["after"]
    assert row.changes == {"archived_at": {"before": None, "after": archived_at}}
    assert datetime.fromisoformat(archived_at) == datetime.fromisoformat(
        body["archived_at"]
    )
    with SessionLocal() as session:
        workspace = session.get(Workspace, world.workspace.id)
        project = session.get(Project, world.project.id)
        assert workspace.archived_at == datetime.fromisoformat(archived_at)
        assert workspace.updated_at > old
        assert project.archived_at is None


def test_archive_workspace_twice_is_conflict_and_writes_nothing(client, db_session):
    world = _world(db_session)
    old = utcnow() - timedelta(days=2)
    world.workspace.archived_at = old
    world.workspace.updated_at = old
    db_session.add(world.workspace)
    db_session.commit()
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)

    response = client.post("/api/v1/workspaces/acme/archive")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ARCHIVED"
    assert _request_audit_rows(response.headers["x-request-id"]) == []
    with SessionLocal() as session:
        workspace = session.get(Workspace, world.workspace.id)
        assert workspace.archived_at == old
        assert workspace.updated_at == old


@pytest.mark.parametrize("archived_parent", ["project", "workspace"])
def test_archive_project_in_archived_state_is_conflict_and_writes_nothing(
    client, db_session, archived_parent
):
    world = _world(db_session)
    old = utcnow() - timedelta(days=2)
    project_archived_at = old if archived_parent == "project" else None
    project_updated_at = (
        old if archived_parent == "project" else world.project.updated_at
    )
    if archived_parent == "project":
        world.project.archived_at = old
        world.project.updated_at = old
        db_session.add(world.project)
    else:
        world.workspace.archived_at = old
        db_session.add(world.workspace)
    db_session.commit()
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)

    response = client.post("/api/v1/workspaces/acme/projects/KIN/archive")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ARCHIVED"
    assert _request_audit_rows(response.headers["x-request-id"]) == []
    with SessionLocal() as session:
        project = session.get(Project, world.project.id)
        assert project.archived_at == project_archived_at
        assert project.updated_at == project_updated_at


@pytest.mark.parametrize("resource", ["workspace", "project"])
def test_unarchive_sets_state_and_audits_once(client, db_session, resource):
    world = _world(db_session)
    old = utcnow() - timedelta(days=2)
    if resource == "workspace":
        world.workspace.archived_at = old
        world.workspace.updated_at = old
        db_session.add(world.workspace)
        path = "/api/v1/workspaces/acme"
        resource_id = world.workspace.id
        project_id = None
    else:
        world.project.archived_at = old
        world.project.updated_at = old
        db_session.add(world.project)
        path = "/api/v1/workspaces/acme/projects/KIN"
        resource_id = world.project.id
        project_id = world.project.id
    db_session.commit()
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)

    response = client.post(f"{path}/unarchive")

    assert response.status_code == 200
    body = response.json()
    assert body["archived_at"] is None
    assert datetime.fromisoformat(body["updated_at"]) > old
    rows = _request_audit_rows(response.headers["x-request-id"])
    assert len(rows) == 1
    row = rows[0]
    assert row.resource_type == resource
    assert row.resource_id == str(resource_id)
    assert row.workspace_id == world.workspace.id
    assert row.project_id == project_id
    assert row.action == "unarchive"
    assert row.actor_id == god.id
    assert set(row.changes) == {"archived_at"}
    assert row.changes["archived_at"]["after"] is None
    assert datetime.fromisoformat(row.changes["archived_at"]["before"]) == old
    with SessionLocal() as session:
        model = Workspace if resource == "workspace" else Project
        stored = session.get(model, resource_id)
        assert stored.archived_at is None
        assert stored.updated_at > old


@pytest.mark.parametrize("resource", ["workspace", "project"])
def test_unarchive_of_non_archived_resource_is_noop(client, db_session, resource):
    world = _world(db_session)
    old = utcnow() - timedelta(days=2)
    if resource == "workspace":
        world.workspace.updated_at = old
        db_session.add(world.workspace)
        path = "/api/v1/workspaces/acme"
        model = Workspace
        resource_id = world.workspace.id
    else:
        world.project.updated_at = old
        db_session.add(world.project)
        path = "/api/v1/workspaces/acme/projects/KIN"
        model = Project
        resource_id = world.project.id
    db_session.commit()
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)

    response = client.post(f"{path}/unarchive")

    assert response.status_code == 200
    assert response.json()["archived_at"] is None
    assert datetime.fromisoformat(response.json()["updated_at"]) == old
    assert _request_audit_rows(response.headers["x-request-id"]) == []
    with SessionLocal() as session:
        stored = session.get(model, resource_id)
        assert stored.archived_at is None
        assert stored.updated_at == old


def test_unarchive_project_in_archived_workspace_keeps_project_read_only(
    client, db_session
):
    world = _world(db_session)
    world.workspace.archived_at = utcnow()
    world.project.archived_at = utcnow()
    db_session.add_all([world.workspace, world.project])
    db_session.commit()
    _login(client, db_session, world.owner)

    response = client.post("/api/v1/workspaces/acme/projects/KIN/unarchive")

    assert response.status_code == 200
    body = response.json()
    assert body["archived_at"] is None
    assert body["can"]["update"] is False
    rows = _request_audit_rows(response.headers["x-request-id"])
    assert len(rows) == 1
    assert rows[0].action == "unarchive"
    assert rows[0].workspace_id == world.workspace.id
    assert rows[0].project_id == world.project.id
    with SessionLocal() as session:
        assert session.get(Workspace, world.workspace.id).archived_at is not None
        assert session.get(Project, world.project.id).archived_at is None
    still_blocked = client.patch(
        "/api/v1/workspaces/acme/projects/KIN", json={"name": "Blocked"}
    )
    assert still_blocked.status_code == 409
    assert still_blocked.json()["error"]["code"] == "ARCHIVED"

    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)
    assert client.post("/api/v1/workspaces/acme/unarchive").status_code == 200
    _login(client, db_session, world.owner)
    edited = client.patch(
        "/api/v1/workspaces/acme/projects/KIN", json={"name": "Allowed"}
    )
    assert edited.status_code == 200
    assert edited.json()["can"]["update"] is True


@pytest.mark.parametrize("action", ["archive", "unarchive"])
def test_project_archive_requires_project_delete_and_project_read(
    client, db_session, action
):
    world = _world(db_session)
    if action == "unarchive":
        world.project.archived_at = utcnow()
        db_session.add(world.project)
        db_session.commit()

    _login(client, db_session, world.viewer)
    forbidden = client.post(f"/api/v1/workspaces/acme/projects/KIN/{action}")
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "FORBIDDEN"

    client.headers.pop("Cookie")
    _login(client, db_session, world.outsider)
    hidden = client.post(f"/api/v1/workspaces/acme/projects/KIN/{action}")
    missing = client.post(f"/api/v1/workspaces/acme/projects/NOPE/{action}")
    assert hidden.status_code == 404
    assert _body_without_request_id(hidden) == _body_without_request_id(missing)


@pytest.mark.parametrize("action", ["archive", "unarchive"])
def test_non_godmode_archive_workspace_is_404(client, db_session, action):
    world = _world(db_session)
    if action == "unarchive":
        world.workspace.archived_at = utcnow()
        db_session.add(world.workspace)
        db_session.commit()
    _login(client, db_session, world.owner)

    response = client.post(f"/api/v1/workspaces/acme/{action}")
    missing = client.post(f"/api/v1/workspaces/ghost/{action}")

    assert response.status_code == 404
    assert _body_without_request_id(response) == _body_without_request_id(missing)
    with SessionLocal() as session:
        workspace = session.get(Workspace, world.workspace.id)
        assert (workspace.archived_at is not None) is (action == "unarchive")


def test_archive_hides_workspace_and_project_from_default_lists(client, db_session):
    _world(db_session)
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)

    assert (
        client.post("/api/v1/workspaces/acme/projects/KIN/archive").status_code == 200
    )
    assert client.get("/api/v1/workspaces/acme/projects").json()["items"] == []
    archived_projects = client.get(
        "/api/v1/workspaces/acme/projects", params={"include_archived": True}
    )
    assert [item["key"] for item in archived_projects.json()["items"]] == ["KIN"]
    assert archived_projects.json()["items"][0]["can"]["update"] is False
    assert (
        client.post("/api/v1/workspaces/acme/projects/KIN/unarchive").status_code == 200
    )
    assert [
        item["key"]
        for item in client.get("/api/v1/workspaces/acme/projects").json()["items"]
    ] == ["KIN"]

    assert client.post("/api/v1/workspaces/acme/archive").status_code == 200
    slugs = [item["slug"] for item in client.get("/api/v1/workspaces").json()["items"]]
    assert "acme" not in slugs
    archived_slugs = [
        item["slug"]
        for item in client.get(
            "/api/v1/workspaces", params={"include_archived": True}
        ).json()["items"]
    ]
    assert "acme" in archived_slugs


def test_archived_resources_reject_edits_but_member_revocation_stays(
    client, db_session
):
    world = _world(db_session)
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)

    assert client.post("/api/v1/workspaces/acme/archive").status_code == 200
    workspace_edit = client.patch("/api/v1/workspaces/acme", json={"name": "Renamed"})
    project_edit = client.patch(
        "/api/v1/workspaces/acme/projects/KIN", json={"name": "Renamed"}
    )
    assert workspace_edit.status_code == 409
    assert workspace_edit.json()["error"]["code"] == "ARCHIVED"
    assert project_edit.status_code == 409
    assert project_edit.json()["error"]["code"] == "ARCHIVED"
    revoked = client.delete(f"/api/v1/workspaces/acme/members/{world.viewer.id}")
    assert revoked.status_code == 204
    assert client.post("/api/v1/workspaces/acme/unarchive").status_code == 200
    edited = client.patch("/api/v1/workspaces/acme", json={"name": "Renamed"})
    assert edited.status_code == 200

    assert (
        client.post("/api/v1/workspaces/acme/projects/KIN/archive").status_code == 200
    )
    blocked = client.patch(
        "/api/v1/workspaces/acme/projects/KIN", json={"name": "Renamed"}
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "ARCHIVED"
    revoked_other = client.delete(f"/api/v1/workspaces/acme/members/{world.member.id}")
    assert revoked_other.status_code == 204
    assert (
        client.post("/api/v1/workspaces/acme/projects/KIN/unarchive").status_code == 200
    )
    edited_project = client.patch(
        "/api/v1/workspaces/acme/projects/KIN", json={"name": "Renamed"}
    )
    assert edited_project.status_code == 200


def test_project_create_uses_the_workspace_role_not_a_project_override(
    client, db_session
):
    world = _world(db_session)
    _override(db_session, world.viewer, world.project, world.roles["Owner"])
    _login(client, db_session, world.viewer)

    response = client.post(
        "/api/v1/workspaces/acme/projects", json={"key": "NEW", "name": "New"}
    )

    # The workspace role is Viewer, so project:create is missing even though the
    # project override is Owner (K5: workspace-level resources use that role).
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_workspace_member_routes_use_the_workspace_role(client, db_session):
    world = _world(db_session)
    _override(db_session, world.viewer, world.project, world.roles["Owner"])
    _login(client, db_session, world.viewer)

    response = client.patch(
        f"/api/v1/workspaces/acme/members/{world.member.id}",
        json={"role_id": None},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_workspace_member_gate_lets_an_empty_role_member_through(client, db_session):
    world = _world(db_session)
    _login(client, db_session, world.empty)

    response = client.get("/api/v1/workspaces/acme/projects")
    assert response.status_code == 200
    assert response.json()["items"] == []

    client.headers.pop("Cookie")
    _login(client, db_session, world.outsider)
    assert client.get("/api/v1/workspaces/acme/projects").status_code == 404


def test_godmode_reaches_a_workspace_without_membership(client, db_session):
    _world(db_session)
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)

    response = client.get("/api/v1/workspaces/acme/projects")
    assert response.status_code == 200
    assert [item["key"] for item in response.json()["items"]] == ["KIN"]


def test_godmode_reaches_project_gates_without_membership(client, db_session):
    world = _world(db_session)
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)

    project = client.patch(
        "/api/v1/workspaces/acme/projects/KIN", json={"name": "Renamed"}
    )
    revoke = client.delete(f"/api/v1/workspaces/acme/members/{world.viewer.id}")

    assert project.status_code == 200
    assert project.json()["name"] == "Renamed"
    assert revoke.status_code == 204


def test_godmode_still_gets_archived_on_a_write(client, db_session):
    world = _world(db_session)
    world.workspace.archived_at = utcnow()
    db_session.add(world.workspace)
    db_session.commit()
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)

    response = client.patch(
        "/api/v1/workspaces/acme/projects/KIN", json={"name": "Renamed"}
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ARCHIVED"


def test_role_edits_are_403_with_role_read_and_404_without(client, db_session):
    world = _world(db_session)

    _login(client, db_session, world.member)
    forbidden = client.post("/api/v1/workspaces/acme/roles", json={"name": "New"})

    client.headers.pop("Cookie")
    _login(client, db_session, world.empty)
    hidden = client.post("/api/v1/workspaces/acme/roles", json={"name": "New"})

    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "FORBIDDEN"
    assert hidden.status_code == 404

    client.headers.pop("Cookie")
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)
    created = client.post("/api/v1/workspaces/acme/roles", json={"name": "New"})
    assert created.status_code == 201
    assert created.json()["name"] == "New"


def _role_create(client, slug, role_id):
    return client.post(f"/api/v1/workspaces/{slug}/roles", json={"name": "New"})


def _role_patch(client, slug, role_id):
    return client.patch(
        f"/api/v1/workspaces/{slug}/roles/{role_id}", json={"name": "Renamed"}
    )


def _role_delete(client, slug, role_id):
    return client.delete(f"/api/v1/workspaces/{slug}/roles/{role_id}")


def _role_grants(client, slug, role_id):
    return client.put(
        f"/api/v1/workspaces/{slug}/roles/{role_id}/grants", json={"grants": []}
    )


def _role_clone(client, slug, role_id):
    return client.post(f"/api/v1/workspaces/{slug}/roles/{role_id}/clone", json={})


ROLE_WRITE_REQUESTS = [
    ("create", _role_create),
    ("update", _role_patch),
    ("delete", _role_delete),
    ("grants", _role_grants),
    ("clone", _role_clone),
]


@pytest.mark.parametrize("label, call", ROLE_WRITE_REQUESTS)
def test_role_mutations_return_403_or_404_without_godmode(
    client, db_session, label, call
):
    world = _world(db_session)

    _login(client, db_session, world.member)
    visible = client.get("/api/v1/workspaces/acme/roles")
    response = call(client, "acme", world.roles["Viewer"].id)
    assert visible.status_code == 200
    assert response.status_code == 403, label
    assert response.json()["error"]["code"] == "FORBIDDEN"

    client.headers.pop("Cookie")
    _login(client, db_session, world.empty)
    hidden = client.get("/api/v1/workspaces/acme/roles")
    response = call(client, "acme", world.roles["Viewer"].id)
    assert hidden.status_code == 404
    assert response.status_code == 404, label
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_role_routes_create_update_and_delete_with_audit(client, db_session):
    _world(db_session)
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)

    created = client.post(
        "/api/v1/workspaces/acme/roles",
        json={"name": "Analyst", "description": "First line\n\tSecond line"},
    )
    assert created.status_code == 201
    role = created.json()
    assert role["name"] == "Analyst"
    assert role["description"] == "First line\n\tSecond line"
    assert role["grants"] == []
    assert role["workspace_member_count"] == 0
    assert role["override_count"] == 0
    assert role["can"] == {"update": True, "delete": True, "clone": True}
    create_rows = _request_audit_rows(created.headers["x-request-id"])
    assert len(create_rows) == 1
    assert (create_rows[0].resource_type, create_rows[0].action) == ("role", "create")
    assert create_rows[0].changes["name"]["after"] == "Analyst"

    roles = client.get("/api/v1/workspaces/acme/roles")
    assert roles.status_code == 200
    assert any(item["id"] == role["id"] for item in roles.json()["items"])

    updated = client.patch(
        f"/api/v1/workspaces/acme/roles/{role['id']}",
        json={"name": "Analyst v2", "description": "Updated"},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Analyst v2"
    assert updated.json()["description"] == "Updated"
    update_rows = _request_audit_rows(updated.headers["x-request-id"])
    assert len(update_rows) == 1
    assert update_rows[0].action == "update"
    assert update_rows[0].changes["name"] == {
        "before": "Analyst",
        "after": "Analyst v2",
    }

    unchanged = client.patch(
        f"/api/v1/workspaces/acme/roles/{role['id']}",
        json={"name": "Analyst v2"},
    )
    assert unchanged.status_code == 200
    assert _request_audit_rows(unchanged.headers["x-request-id"]) == []

    replaced = client.put(
        f"/api/v1/workspaces/acme/roles/{role['id']}/grants",
        json={"grants": [{"resource": "project", "action": "read"}]},
    )
    assert replaced.status_code == 200
    assert replaced.json()["grants"] == [
        {
            "resource": "project",
            "action": "read",
            "scope": "all",
            "field_groups": [],
        }
    ]

    deleted = client.delete(f"/api/v1/workspaces/acme/roles/{role['id']}")
    assert deleted.status_code == 204
    delete_rows = _request_audit_rows(deleted.headers["x-request-id"])
    assert len(delete_rows) == 2
    assert {row.resource_type for row in delete_rows} == {"role", "role_grant"}
    deleted_role = next(row for row in delete_rows if row.resource_type == "role")
    assert deleted_role.action == "delete"
    assert deleted_role.changes["name"]["before"] == "Analyst v2"
    assert (
        next(row for row in delete_rows if row.resource_type == "role_grant").action
        == "delete"
    )


def test_role_grants_validate_catalog_pairs_and_audit_each_change(client, db_session):
    _world(db_session)
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)
    role = client.post("/api/v1/workspaces/acme/roles", json={"name": "Grant tester"})
    assert role.status_code == 201
    grants_url = f"/api/v1/workspaces/acme/roles/{role.json()['id']}/grants"

    invalid_grants = (
        [{"resource": "unknown", "action": "read"}],
        [{"resource": "project", "action": "read", "scope": "own"}],
        [
            {
                "resource": "project",
                "action": "read",
                "field_groups": ["content"],
            }
        ],
        [
            {"resource": "project", "action": "read"},
            {"resource": "project", "action": "read"},
        ],
    )
    for grants in invalid_grants:
        response = client.put(grants_url, json={"grants": grants})
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "GRANT_INVALID"
        assert _request_audit_rows(response.headers["x-request-id"]) == []

    first = client.put(
        grants_url,
        json={
            "grants": [
                {"resource": "project", "action": "read"},
                {
                    "resource": "work_item",
                    "action": "update",
                    "field_groups": ["content"],
                },
            ]
        },
    )
    assert first.status_code == 200
    assert len(_request_audit_rows(first.headers["x-request-id"])) == 2

    all_field_groups = [
        "content",
        "state",
        "schedule",
        "assignment",
        "classification",
        "structure",
    ]
    second = client.put(
        grants_url,
        json={
            "grants": [
                {"resource": "project", "action": "read"},
                {
                    "resource": "work_item",
                    "action": "update",
                    "field_groups": all_field_groups,
                },
                {"resource": "project", "action": "update"},
            ]
        },
    )
    assert second.status_code == 200
    second_rows = _request_audit_rows(second.headers["x-request-id"])
    assert len(second_rows) == 2
    assert {row.action for row in second_rows} == {"create", "update"}
    updated_grant = next(
        grant
        for grant in second.json()["grants"]
        if (grant["resource"], grant["action"]) == ("work_item", "update")
    )
    assert updated_grant["field_groups"] == []

    third = client.put(
        grants_url,
        json={
            "grants": [
                {
                    "resource": "work_item",
                    "action": "update",
                    "field_groups": ["content"],
                }
            ]
        },
    )
    assert third.status_code == 200
    third_rows = _request_audit_rows(third.headers["x-request-id"])
    assert len(third_rows) == 3
    assert {row.action for row in third_rows} == {"delete", "update"}
    assert all(row.resource_type == "role_grant" for row in third_rows)


def test_role_clone_copies_grants_and_audits_each_row(client, db_session):
    world = _world(db_session)
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)

    source = next(
        item
        for item in client.get("/api/v1/workspaces/acme/roles").json()["items"]
        if item["id"] == str(world.roles["Viewer"].id)
    )
    cloned = client.post(
        f"/api/v1/workspaces/acme/roles/{world.roles['Viewer'].id}/clone", json={}
    )
    assert cloned.status_code == 201
    assert cloned.json()["name"] == "Viewer (bản sao)"
    assert cloned.json()["grants"] == source["grants"]
    clone_rows = _request_audit_rows(cloned.headers["x-request-id"])
    assert len(clone_rows) == 1 + len(source["grants"])
    role_row = next(row for row in clone_rows if row.resource_type == "role")
    assert role_row.action == "create"
    assert role_row.changes["name"]["after"] == "Viewer (bản sao)"
    assert sum(row.resource_type == "role_grant" for row in clone_rows) == len(
        source["grants"]
    )

    long_name = "x" * 80
    source_long = client.post("/api/v1/workspaces/acme/roles", json={"name": long_name})
    assert source_long.status_code == 201
    short_clone = client.post(
        f"/api/v1/workspaces/acme/roles/{source_long.json()['id']}/clone", json={}
    )
    assert short_clone.status_code == 201
    assert len(short_clone.json()["name"]) == 80
    assert short_clone.json()["name"].endswith(" (bản sao)")
    invalid_name = client.post(
        f"/api/v1/workspaces/acme/roles/{source_long.json()['id']}/clone",
        json={"name": "Bad\nname"},
    )
    assert invalid_name.status_code == 422


def test_role_names_are_nfc_case_insensitive_and_reject_controls(client, db_session):
    _world(db_session)
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)

    created = client.post("/api/v1/workspaces/acme/roles", json={"name": "Analyst"})
    assert created.status_code == 201
    case_duplicate = client.post(
        "/api/v1/workspaces/acme/roles", json={"name": "analyst"}
    )
    assert case_duplicate.status_code == 409
    assert case_duplicate.json()["error"]["code"] == "ROLE_NAME_TAKEN"

    composed = client.post("/api/v1/workspaces/acme/roles", json={"name": "Café"})
    assert composed.status_code == 201
    assert composed.json()["name"] == "Café"
    decomposed_duplicate = client.post(
        "/api/v1/workspaces/acme/roles", json={"name": "Cafe\u0301"}
    )
    assert decomposed_duplicate.status_code == 409
    assert decomposed_duplicate.json()["error"]["code"] == "ROLE_NAME_TAKEN"

    invalid_name = client.post(
        "/api/v1/workspaces/acme/roles", json={"name": "Bad\nname"}
    )
    invalid_description = client.post(
        "/api/v1/workspaces/acme/roles",
        json={"name": "Valid", "description": "Bad\u0000description"},
    )
    valid_description = client.post(
        "/api/v1/workspaces/acme/roles",
        json={"name": "Valid description", "description": "Line one\n\tLine two"},
    )
    assert invalid_name.status_code == invalid_description.status_code == 422
    assert valid_description.status_code == 201
    assert valid_description.json()["description"] == "Line one\n\tLine two"
    invalid_update = client.patch(
        f"/api/v1/workspaces/acme/roles/{valid_description.json()['id']}",
        json={"description": "Bad\u001bdescription"},
    )
    assert invalid_update.status_code == 422


@pytest.mark.parametrize("operation", ["post", "patch", "clone"])
@pytest.mark.parametrize("name", ["  ", "\t", "\u00a0"])
def test_role_mutations_reject_names_that_are_blank_after_trimming(
    client, db_session, operation, name
):
    world = _world(db_session)
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)
    viewer_url = f"/api/v1/workspaces/acme/roles/{world.roles['Viewer'].id}"

    if operation == "post":
        response = client.post("/api/v1/workspaces/acme/roles", json={"name": name})
    elif operation == "patch":
        response = client.patch(viewer_url, json={"name": name})
    else:
        response = client.post(f"{viewer_url}/clone", json={"name": name})

    assert response.status_code == 422


def test_role_name_limit_is_checked_after_trimming(client, db_session):
    _world(db_session)
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)

    response = client.post(
        "/api/v1/workspaces/acme/roles", json={"name": " " + "a" * 80 + " "}
    )

    assert response.status_code == 201
    assert response.json()["name"] == "a" * 80


def test_delete_role_rejects_workspace_and_project_assignments(client, db_session):
    world = _world(db_session)
    membership_role = _role(
        db_session, world.workspace, "Assigned at workspace", [Grant("project", "read")]
    )
    _member(db_session, world.outsider, world.workspace, membership_role)
    override_role = _role(
        db_session, world.workspace, "Assigned as override", [Grant("project", "read")]
    )
    _override(db_session, world.viewer, world.project, override_role)
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)

    for role in (membership_role, override_role):
        response = client.delete(f"/api/v1/workspaces/acme/roles/{role.id}")
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "ROLE_IN_USE"
        assert _request_audit_rows(response.headers["x-request-id"]) == []


def test_assignable_roles_follow_workspace_and_project_rules(client, db_session):
    world = _world(db_session)
    actor = _user(db_session)
    workspace_role = _role(
        db_session,
        world.workspace,
        "Workspace setter",
        [
            Grant("member", "create"),
            Grant("member", "update"),
            Grant("project", "read"),
            Grant("work_item", "read"),
            Grant("comment", "create"),
        ],
    )
    _member(db_session, actor, world.workspace, workspace_role)
    project_role = _role(
        db_session,
        world.workspace,
        "Project setter",
        [
            Grant("member", "update"),
            Grant("project", "read"),
            Grant("work_item", "read", scope="own"),
        ],
    )
    _override(db_session, actor, world.project, project_role)
    workspace_only = _role(
        db_session,
        world.workspace,
        "Workspace-only role",
        [Grant("comment", "create")],
    )
    project_subset = _role(
        db_session,
        world.workspace,
        "Project subset role",
        [Grant("work_item", "read", scope="own")],
    )
    project_too_broad = _role(
        db_session,
        world.workspace,
        "Project too broad role",
        [Grant("work_item", "read")],
    )
    member_admin = _role(
        db_session,
        world.workspace,
        "Member admin role",
        [Grant("member", "update")],
    )
    out_of_scope = _role(
        db_session,
        world.workspace,
        "Out of scope role",
        [Grant("dashboard", "create")],
    )
    _login(client, db_session, actor)

    workspace_roles = client.get("/api/v1/workspaces/acme/assignable-roles")
    assert workspace_roles.status_code == 200
    workspace_names = {item["name"] for item in workspace_roles.json()["items"]}
    assert workspace_names == {
        workspace_only.name,
        project_subset.name,
        project_too_broad.name,
    }

    project_roles = client.get(
        "/api/v1/workspaces/acme/assignable-roles", params={"project": "KIN"}
    )
    assert project_roles.status_code == 200
    project_names = {item["name"] for item in project_roles.json()["items"]}
    assert project_names == {project_subset.name}
    assert member_admin.name not in project_names
    assert out_of_scope.name not in project_names

    client.headers.pop("Cookie")
    _login(client, db_session, world.viewer)
    viewer_roles = client.get("/api/v1/workspaces/acme/assignable-roles")
    assert viewer_roles.status_code == 200
    assert viewer_roles.json()["items"] == []


def test_assignable_project_filter_hides_missing_foreign_unreadable_and_nul_keys(
    client, db_session
):
    world = _world(db_session)
    hidden_project = _project(db_session, world.workspace, "HID")
    hidden_role = _role(
        db_session,
        world.workspace,
        "Hidden project role",
        [Grant("member", "update")],
    )
    _override(db_session, world.owner, hidden_project, hidden_role)
    other, _ = _workspace(db_session, "other")
    _project(db_session, other, "OTH")
    _login(client, db_session, world.owner)

    missing = client.get(
        "/api/v1/workspaces/acme/assignable-roles", params={"project": "NOPE"}
    )
    foreign = client.get(
        "/api/v1/workspaces/acme/assignable-roles", params={"project": "OTH"}
    )
    unreadable = client.get(
        "/api/v1/workspaces/acme/assignable-roles", params={"project": "HID"}
    )
    nul_key = client.get(
        "/api/v1/workspaces/acme/assignable-roles", params={"project": "\x00"}
    )
    for response in (missing, foreign, unreadable, nul_key):
        assert response.status_code == 404
        assert _body_without_request_id(response) == _body_without_request_id(missing)


def test_role_list_counts_are_batched_and_query_count_is_page_bounded(
    client, db_session
):
    world = _world(db_session)
    counted_role = _role(
        db_session,
        world.workspace,
        "Counted role",
        [Grant("project", "read")],
    )
    _member(db_session, world.outsider, world.workspace, counted_role)
    _override(db_session, world.outsider, world.project, counted_role)
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)

    initial, small_query_count = _count_queries(
        lambda: client.get("/api/v1/workspaces/acme/roles")
    )
    assert initial.status_code == 200
    counted = next(
        item for item in initial.json()["items"] if item["id"] == str(counted_role.id)
    )
    assert counted["workspace_member_count"] == 1
    assert counted["override_count"] == 1

    for index in range(8):
        _role(
            db_session,
            world.workspace,
            f"Extra role {index}",
            [Grant("project", "read")],
        )
    expanded, large_query_count = _count_queries(
        lambda: client.get("/api/v1/workspaces/acme/roles")
    )
    assert expanded.status_code == 200
    assert large_query_count == small_query_count


def test_permission_catalog_is_authenticated_and_cursor_paginated(client, db_session):
    user = _user(db_session)
    _login(client, db_session, user)

    first = client.get("/api/v1/permission-catalog", params={"limit": 2})
    assert first.status_code == 200
    assert len(first.json()["items"]) == 2
    assert first.json()["next_cursor"] is not None
    second = client.get(
        "/api/v1/permission-catalog",
        params={"limit": 2, "cursor": first.json()["next_cursor"]},
    )
    assert second.status_code == 200
    assert not {
        (item["resource"], item["action"]) for item in first.json()["items"]
    } & {(item["resource"], item["action"]) for item in second.json()["items"]}

    invalid_cursor = client.get(
        "/api/v1/permission-catalog", params={"cursor": "invalid"}
    )
    assert invalid_cursor.status_code == 400
    assert invalid_cursor.json()["error"]["code"] == "BAD_REQUEST"


def test_concurrent_duplicate_role_names_are_conflicts(db_session):
    world = _world(db_session)
    god = _user(db_session, is_godmode=True)
    token = generate_token()
    now = utcnow()
    db_session.add(
        UserSession(
            user_id=god.id,
            token_hash=hash_token(token),
            last_used_at=now,
            expires_at=now + timedelta(days=30),
        )
    )
    db_session.commit()

    results = _parallel_role_create(token, world.workspace.slug, "Race role")

    assert sorted(status for status, _ in results) == [201, 409]
    conflict = next(body for status, body in results if status == 409)
    assert conflict["error"]["code"] == "ROLE_NAME_TAKEN"


def _parallel_project_archive(token: str, workspace_slug: str, project_key: str):
    barrier = threading.Barrier(2)

    def request():
        with TestClient(
            app, headers={"Origin": _ORIGIN}, base_url=_BASE_URL
        ) as local_client:
            local_client.headers["Cookie"] = f"{SESSION_COOKIE}={token}"
            barrier.wait(timeout=10)
            response = local_client.post(
                f"/api/v1/workspaces/{workspace_slug}/projects/{project_key}/archive"
            )
            return (
                response.status_code,
                response.json(),
                response.headers["x-request-id"],
            )

    with ThreadPoolExecutor(max_workers=2) as executor:
        return list(executor.map(lambda _: request(), range(2)))


def test_concurrent_project_archive_gives_one_winner_and_one_audit(db_session):
    world = _world(db_session)
    god = _user(db_session, is_godmode=True)
    token = _token_for(db_session, god)

    results = _parallel_project_archive(token, world.workspace.slug, world.project.key)

    assert sorted(status for status, _, _ in results) == [200, 409]
    conflict = next(body for status, body, _ in results if status == 409)
    assert conflict["error"]["code"] == "ARCHIVED"
    for status, _, request_id in results:
        rows = _request_audit_rows(request_id)
        if status == 200:
            assert len(rows) == 1
            assert rows[0].action == "archive"
        else:
            assert rows == []
    with SessionLocal() as session:
        assert session.get(Project, world.project.id).archived_at is not None
        archive_rows = session.scalars(
            select(AuditLog).where(
                AuditLog.resource_type == "project",
                AuditLog.resource_id == str(world.project.id),
                AuditLog.action == "archive",
            )
        ).all()
        assert len(archive_rows) == 1


@pytest.mark.parametrize("resource", ["workspace", "project"])
def test_archive_rechecks_archive_state_after_workspace_lock(
    client, db_session, resource
):
    world = _world(db_session)
    god = _user(db_session, is_godmode=True)
    token = _token_for(db_session, god)
    _login(client, db_session, _user(db_session, is_godmode=True))

    def first(local):
        local.headers["Cookie"] = f"{SESSION_COOKIE}={token}"
        if resource == "workspace":
            return local.post("/api/v1/workspaces/acme/archive")
        return local.post("/api/v1/workspaces/acme/projects/KIN/archive")

    def archive():
        with SessionLocal() as session:
            if resource == "workspace":
                target = session.get(Workspace, world.workspace.id)
            else:
                target = session.get(Project, world.project.id)
            target.archived_at = utcnow()
            session.commit()

    pending, _ = _interleave_before_workspace_lock(first, archive)

    assert pending.status_code == 409
    assert pending.json()["error"]["code"] == "ARCHIVED"
    assert _request_audit_rows(pending.headers["x-request-id"]) == []


@pytest.mark.parametrize("label, call", ROLE_WRITE_REQUESTS)
def test_role_gates_block_godmode_in_an_archived_workspace(
    client, db_session, label, call
):
    world = _world(db_session)
    world.workspace.archived_at = utcnow()
    db_session.add(world.workspace)
    db_session.commit()
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)

    response = call(client, "acme", world.roles["Viewer"].id)

    assert response.status_code == 409, label
    assert response.json()["error"]["code"] == "ARCHIVED"


@pytest.mark.parametrize("label, call", ROLE_WRITE_REQUESTS)
def test_role_gates_are_404_for_a_missing_workspace(client, db_session, label, call):
    world = _world(db_session)
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)

    response = call(client, "ghost", world.roles["Viewer"].id)

    assert response.status_code == 404, label
    assert response.json()["error"]["code"] == "NOT_FOUND"


def _gate(response, allowed: bool) -> None:
    if allowed:
        assert response.status_code == 200, response.json()
    else:
        assert response.status_code in (403, 404, 409), response.json()


def _expected_access_status(
    actor,
    grants,
    *,
    resource: str,
    action: str,
    read_resource: str,
    archived: bool,
    success_status: int = 200,
) -> int:
    if actor.is_godmode:
        return 409 if archived else success_status
    can_read = policy.is_allowed(grants, read_resource, "read")
    if resource == "member" and action in ("update", "delete"):
        can_read = can_read and policy.is_allowed(grants, "member", "read")
    can_act = policy.is_allowed(grants, resource, action)
    if resource == "project" and action == "create":
        if not can_act:
            return 403 if can_read else 404
    else:
        if not can_read:
            return 404
        if not can_act:
            return 403
    return 409 if archived else success_status


def _set_archive_state(
    session, workspace, project, *, workspace_archived: bool, project_archived: bool
) -> None:
    session.expire_all()
    workspace.archived_at = utcnow() if workspace_archived else None
    project.archived_at = utcnow() if project_archived else None
    session.add_all([workspace, project])
    session.commit()


def _actor(user):
    return SimpleNamespace(id=user.id, is_godmode=user.is_godmode)


def test_project_date_update_keeps_python_date_and_audits_iso_value(db_session):
    world = _world(db_session)
    target_date = date(2026, 3, 4)

    update_project(
        db_session,
        _actor(world.owner),
        "acme",
        "KIN",
        ProjectUpdate(start_date=target_date),
    )

    assert world.project.start_date == target_date
    assert isinstance(world.project.start_date, date)
    db_session.flush()
    audit = db_session.scalar(
        select(AuditLog).where(
            AuditLog.resource_type == "project",
            AuditLog.resource_id == str(world.project.id),
            AuditLog.action == "update",
        )
    )
    assert audit.changes["start_date"] == {
        "before": None,
        "after": "2026-03-04",
    }


def test_workspace_can_matches_the_workspace_route_gates(client, db_session):
    world = _world(db_session)
    god = _user(db_session, is_godmode=True)
    owner_without_read = _user(db_session)
    _member(
        db_session,
        owner_without_read,
        world.workspace,
        _role(
            db_session,
            world.workspace,
            "Owner without workspace:read",
            [
                grant
                for grant in DEFAULT_ROLE_GRANTS["Owner"]
                if (grant.resource, grant.action) != ("workspace", "read")
            ],
        ),
    )
    project_creator = _user(db_session)
    _member(
        db_session,
        project_creator,
        world.workspace,
        _role(
            db_session,
            world.workspace,
            "Project creator without workspace:read",
            [Grant("project", "create")],
        ),
    )
    users = (
        god,
        world.owner,
        owner_without_read,
        world.member,
        world.viewer,
        project_creator,
        world.empty,
    )
    # A target with no role keeps law 4.5 out of this comparison.
    target = SimpleNamespace(user_id=world.empty.id, status="active")
    project_number = 0

    for workspace_archived in (False, True):
        for project_archived in (False, True):
            _set_archive_state(
                db_session,
                world.workspace,
                world.project,
                workspace_archived=workspace_archived,
                project_archived=project_archived,
            )
            for user in users:
                _login(client, db_session, user)
                actor = _actor(user)
                workspace_access = (
                    ()
                    if actor.is_godmode
                    else workspace_grants(
                        db_session, user.id, [world.workspace.id]
                    ).get(world.workspace.id, ())
                )
                can = can_for_workspaces(db_session, actor, [world.workspace])[
                    world.workspace.id
                ]
                if user == project_creator:
                    assert can.create_project is (not workspace_archived)
                member = can_for_members(db_session, actor, world.workspace, [target])[
                    target.user_id
                ]

                workspace_read = client.get("/api/v1/workspaces/acme")
                assert workspace_read.status_code == (200 if can.read else 404)
                if workspace_read.status_code == 200:
                    assert workspace_read.json()["can"]["read"] is can.read

                workspace_update = client.patch(
                    "/api/v1/workspaces/acme", json={"name": "Renamed"}
                )
                assert workspace_update.status_code == _expected_access_status(
                    actor,
                    workspace_access,
                    resource="workspace",
                    action="update",
                    read_resource="workspace",
                    archived=workspace_archived,
                )
                if workspace_update.status_code == 200:
                    assert workspace_update.json()["can"]["update"] is can.update

                project_number += 1
                project_create = client.post(
                    "/api/v1/workspaces/acme/projects",
                    json={
                        "key": f"N{project_number:02d}",
                        "name": "New",
                    },
                )
                assert project_create.status_code == _expected_access_status(
                    actor,
                    workspace_access,
                    resource="project",
                    action="create",
                    read_resource="workspace",
                    archived=workspace_archived,
                    success_status=201,
                ), f"{user.email=}, {workspace_archived=}, {project_create.json()=}"
                members_response = client.get("/api/v1/workspaces/acme/members")
                assert members_response.status_code == (
                    200 if can.read_members else 404
                )
                invite_response = client.post(
                    "/api/v1/workspaces/acme/members",
                    json={"email": "new@example.com"},
                )
                if can.create_member:
                    assert invite_response.status_code == 409
                    assert (
                        invite_response.json()["error"]["code"] == "SMTP_NOT_CONFIGURED"
                    )
                else:
                    assert invite_response.status_code == _expected_access_status(
                        actor,
                        workspace_access,
                        resource="member",
                        action="create",
                        read_resource="member",
                        archived=workspace_archived,
                        success_status=-1,
                    ), invite_response.json()
                updated_member = client.patch(
                    f"/api/v1/workspaces/acme/members/{target.user_id}",
                    json={"role_id": None},
                )
                assert updated_member.status_code == _expected_access_status(
                    actor,
                    workspace_access,
                    resource="member",
                    action="update",
                    read_resource="member",
                    archived=workspace_archived,
                )
                assert (updated_member.status_code == 200) is member.update
                deleted_member = client.delete(
                    f"/api/v1/workspaces/acme/members/{target.user_id}"
                )
                assert deleted_member.status_code == _expected_access_status(
                    actor,
                    workspace_access,
                    resource="member",
                    action="delete",
                    read_resource="member",
                    archived=False,
                    success_status=204,
                )
                assert (deleted_member.status_code == 204) is member.delete
                if deleted_member.status_code == 204:
                    _member(db_session, world.empty, world.workspace)
                role_list = client.get("/api/v1/workspaces/acme/roles")
                if can.read_roles:
                    assert role_list.status_code == 200
                else:
                    assert role_list.status_code == 404

                role_create = client.post(
                    "/api/v1/workspaces/acme/roles",
                    json={"name": f"New-{project_number}"},
                )
                if actor.is_godmode:
                    assert role_create.status_code == (
                        409 if workspace_archived else 201
                    )
                else:
                    assert role_create.status_code == (403 if can.read_roles else 404)

                client.headers.pop("Cookie")


def test_project_create_only_role_can_create_without_workspace_read(client, db_session):
    world = _world(db_session)
    project_creator = _user(db_session)
    role = _role(
        db_session,
        world.workspace,
        "Project creator without workspace:read",
        [Grant("project", "create")],
    )
    _member(db_session, project_creator, world.workspace, role)
    _login(client, db_session, project_creator)

    workspace_list = client.get("/api/v1/workspaces")
    assert workspace_list.status_code == 200
    listed_workspace = next(
        item
        for item in workspace_list.json()["items"]
        if item["id"] == str(world.workspace.id)
    )
    assert listed_workspace["can"]["create_project"] is True

    created = client.post(
        "/api/v1/workspaces/acme/projects",
        json={"key": "NEW", "name": "New project"},
    )
    assert created.status_code == 201

    world.workspace.archived_at = utcnow()
    db_session.commit()
    archived = client.post(
        "/api/v1/workspaces/acme/projects",
        json={"key": "ARC", "name": "Archived workspace project"},
    )
    assert archived.status_code == 409
    assert archived.json()["error"]["code"] == "ARCHIVED"


def test_created_project_can_is_false_without_project_read(client, db_session):
    world = _world(db_session)
    creator = _user(db_session)
    role = _role(
        db_session,
        world.workspace,
        "Project creator without project:read",
        [
            Grant("project", "create"),
            Grant("project", "update"),
            Grant("project", "delete"),
            Grant("member", "read"),
            Grant("member", "update"),
        ],
    )
    _member(db_session, creator, world.workspace, role)
    _login(client, db_session, creator)

    created = client.post(
        "/api/v1/workspaces/acme/projects", json={"key": "NEW", "name": "New"}
    )
    assert created.status_code == 201
    assert not any(created.json()["can"].values())

    project_url = "/api/v1/workspaces/acme/projects/NEW"
    assert client.patch(project_url, json={"name": "Renamed"}).status_code == 404
    assert client.get(project_url + "/members").status_code == 404


def test_workspace_can_read_audit_through_project_requires_project_read(
    client, db_session
):
    world = _world(db_session)
    auditor = _user(db_session)
    _member(db_session, auditor, world.workspace, world.roles["Viewer"])
    audit_without_project_read = _role(
        db_session,
        world.workspace,
        "Project audit without read",
        [Grant("audit_log", "read"), Grant("project", "update")],
    )
    _override(db_session, auditor, world.project, audit_without_project_read)
    _login(client, db_session, auditor)

    response = client.get("/api/v1/workspaces/acme")
    assert response.status_code == 200
    assert response.json()["can"]["read_audit"] is False

    audit_with_project_read = _role(
        db_session,
        world.workspace,
        "Project audit with read",
        [
            Grant("audit_log", "read"),
            Grant("project", "update"),
            Grant("project", "read"),
        ],
    )
    override = db_session.get(ProjectMembership, (auditor.id, world.project.id))
    override.role_id = audit_with_project_read.id
    db_session.commit()
    response = client.get("/api/v1/workspaces/acme")
    assert response.status_code == 200
    assert response.json()["can"]["read_audit"] is True


def test_project_can_matches_the_project_route_gates(client, db_session):
    world = _world(db_session)
    god = _user(db_session, is_godmode=True)
    with_override = _user(db_session)
    _member(db_session, with_override, world.workspace, world.roles["Viewer"])
    _override(db_session, with_override, world.project, world.roles["Viewer"])
    target = SimpleNamespace(user_id=with_override.id, status="active")
    users = (god, world.owner, world.member, world.viewer, world.empty)

    for workspace_archived in (False, True):
        for project_archived in (False, True):
            _set_archive_state(
                db_session,
                world.workspace,
                world.project,
                workspace_archived=workspace_archived,
                project_archived=project_archived,
            )
            for user in users:
                _login(client, db_session, user)
                actor = _actor(user)
                project_access = (
                    ()
                    if actor.is_godmode
                    else project_grants(db_session, user.id, [world.project.id]).get(
                        world.project.id, ()
                    )
                )
                can = can_for_projects(
                    db_session,
                    actor,
                    [world.project],
                    workspace_archived=workspace_archived,
                )[world.project.id]
                override_can = can_for_project_members(
                    db_session,
                    actor,
                    world.project,
                    [target],
                    workspace_archived=workspace_archived,
                )[with_override.id]

                project_update = client.patch(
                    "/api/v1/workspaces/acme/projects/KIN",
                    json={"name": "Renamed"},
                )
                assert project_update.status_code == _expected_access_status(
                    actor,
                    project_access,
                    resource="project",
                    action="update",
                    read_resource="project",
                    archived=workspace_archived or project_archived,
                )
                if project_update.status_code == 200:
                    assert project_update.json()["can"]["update"] is can.update
                archive_route = "unarchive" if project_archived else "archive"
                _gate(
                    client.post(
                        f"/api/v1/workspaces/acme/projects/KIN/{archive_route}"
                    ),
                    can.archive,
                )
                _set_archive_state(
                    db_session,
                    world.workspace,
                    world.project,
                    workspace_archived=workspace_archived,
                    project_archived=project_archived,
                )
                members_response = client.get(
                    "/api/v1/workspaces/acme/projects/KIN/members"
                )
                assert members_response.status_code == (
                    200 if can.read_members else 404
                )
                updated_override = client.put(
                    f"/api/v1/workspaces/acme/projects/KIN/members/{with_override.id}",
                    json={"role_id": str(world.roles["Viewer"].id)},
                )
                assert updated_override.status_code == _expected_access_status(
                    actor,
                    project_access,
                    resource="member",
                    action="update",
                    read_resource="project",
                    archived=workspace_archived or project_archived,
                )
                assert (updated_override.status_code == 200) is override_can.update
                deleted_override = client.delete(
                    f"/api/v1/workspaces/acme/projects/KIN/members/{with_override.id}"
                )
                assert deleted_override.status_code == _expected_access_status(
                    actor,
                    project_access,
                    resource="member",
                    action="delete",
                    read_resource="project",
                    archived=workspace_archived or project_archived,
                    success_status=204,
                )
                assert (deleted_override.status_code == 204) is override_can.delete
                if deleted_override.status_code == 204:
                    _override(
                        db_session, with_override, world.project, world.roles["Viewer"]
                    )

                client.headers.pop("Cookie")


def test_project_override_replaces_the_workspace_role_at_the_gate(client, db_session):
    world = _world(db_session)
    # The workspace role is Owner, but the override is read-only.
    _override(db_session, world.owner, world.project, world.roles["External-Client"])
    _login(client, db_session, world.owner)

    response = client.patch(
        "/api/v1/workspaces/acme/projects/KIN", json={"name": "Renamed"}
    )

    assert response.status_code == 403


def test_a_role_list_is_scoped_to_the_workspace(client, db_session):
    world = _world(db_session)
    other, _ = _workspace(db_session, "other")
    _login(client, db_session, world.owner)

    response = client.get(
        f"/api/v1/workspaces/{other.slug}/roles",
    )

    assert response.status_code == 404


def test_role_routes_hide_foreign_and_unreadable_resources(client, db_session):
    world = _world(db_session)
    other, other_roles = _workspace(db_session, "other")
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, world.owner)

    foreign_list = client.get(f"/api/v1/workspaces/{other.slug}/roles")
    missing_list = client.get("/api/v1/workspaces/ghost/roles")
    assert _body_without_request_id(foreign_list) == _body_without_request_id(
        missing_list
    )

    client.headers.pop("Cookie")
    _login(client, db_session, god)
    foreign_role_id = other_roles["Viewer"].id
    for label, call in ROLE_WRITE_REQUESTS[1:]:
        foreign = call(client, "acme", foreign_role_id)
        missing = call(client, "acme", uuid4())
        assert _body_without_request_id(foreign) == _body_without_request_id(missing), (
            label
        )

    client.headers.pop("Cookie")
    _login(client, db_session, world.empty)
    for label, call in ROLE_WRITE_REQUESTS:
        hidden = call(client, "acme", world.roles["Viewer"].id)
        missing = call(client, "ghost", world.roles["Viewer"].id)
        assert _body_without_request_id(hidden) == _body_without_request_id(missing), (
            label
        )


def _patch_project(client, key, user_id, role_id):
    return client.patch(
        f"/api/v1/workspaces/acme/projects/{key}", json={"name": "Renamed"}
    )


def _archive_project(client, key, user_id, role_id):
    return client.post(f"/api/v1/workspaces/acme/projects/{key}/archive")


def _unarchive_project(client, key, user_id, role_id):
    return client.post(f"/api/v1/workspaces/acme/projects/{key}/unarchive")


def _get_project_members(client, key, user_id, role_id):
    return client.get(f"/api/v1/workspaces/acme/projects/{key}/members")


def _put_project_member(client, key, user_id, role_id):
    return client.put(
        f"/api/v1/workspaces/acme/projects/{key}/members/{user_id}",
        json={"role_id": role_id},
    )


def _delete_project_member(client, key, user_id, role_id):
    return client.delete(f"/api/v1/workspaces/acme/projects/{key}/members/{user_id}")


HIDDEN_PROJECT_REQUESTS = [
    ("project:update", Grant("project", "update"), _patch_project),
    ("project:delete archive", Grant("project", "delete"), _archive_project),
    ("project:delete unarchive", Grant("project", "delete"), _unarchive_project),
    ("member:read list", Grant("member", "read"), _get_project_members),
    ("member:update put", Grant("member", "update"), _put_project_member),
    ("member:delete", Grant("member", "delete"), _delete_project_member),
    ("member:read put", Grant("member", "read"), _put_project_member),
]


@pytest.mark.parametrize("placement", ["workspace", "override"])
@pytest.mark.parametrize("label, grant, call", HIDDEN_PROJECT_REQUESTS)
def test_a_project_without_project_read_is_404_for_every_action(
    client, db_session, placement, label, grant, call
):
    """F2: a project the caller cannot read must not reveal it through any grant."""
    world = _world(db_session)
    only = _role(db_session, world.workspace, f"Only {label}", [grant])
    user = _user(db_session)
    if placement == "workspace":
        _member(db_session, user, world.workspace, only)
    else:
        _member(db_session, user, world.workspace, None)
        _override(db_session, user, world.project, only)
    _login(client, db_session, user)

    hidden = call(client, "KIN", world.member.id, str(world.roles["Viewer"].id))
    missing = call(client, "NOPE", world.member.id, str(world.roles["Viewer"].id))

    assert hidden.status_code == 404, label
    assert _body_without_request_id(hidden) == _body_without_request_id(missing)


def test_a_workspace_update_without_workspace_read_is_404(client, db_session):
    world = _world(db_session)
    only_update = _role(
        db_session,
        world.workspace,
        "Only workspace update",
        [Grant("workspace", "update")],
    )
    user = _user(db_session)
    _member(db_session, user, world.workspace, only_update)
    _login(client, db_session, user)

    hidden = client.patch("/api/v1/workspaces/acme", json={"name": "Renamed"})
    missing = client.patch("/api/v1/workspaces/ghost", json={"name": "Renamed"})

    assert hidden.status_code == 404
    assert _body_without_request_id(hidden) == _body_without_request_id(missing)


def test_owner_of_both_workspaces_cannot_read_the_other_project(client, db_session):
    world = _world(db_session)
    other, other_roles = _workspace(db_session, "other")
    _project(db_session, other, "OTH")
    user = _user(db_session)
    _member(db_session, user, world.workspace, world.roles["Owner"])
    _member(db_session, user, other, other_roles["Owner"])
    _login(client, db_session, user)

    foreign = client.get("/api/v1/workspaces/acme/projects/OTH")
    missing = client.get("/api/v1/workspaces/acme/projects/NOPE")

    assert foreign.status_code == missing.status_code == 404
    assert _body_without_request_id(foreign) == _body_without_request_id(missing)


def test_the_project_member_route_uses_the_project_override(client, db_session):
    world = _world(db_session)
    user = _user(db_session)
    _member(db_session, user, world.workspace, world.roles["Owner"])
    _override(db_session, user, world.project, world.roles["Viewer"])
    _login(client, db_session, user)

    response = client.put(
        f"/api/v1/workspaces/acme/projects/KIN/members/{world.member.id}",
        json={"role_id": str(world.roles["Viewer"].id)},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_project_create_read_gate_uses_workspace_read(client, db_session):
    world = _world(db_session)
    only_project_read = _role(
        db_session,
        world.workspace,
        "Only project read",
        [Grant("project", "read")],
    )
    user = _user(db_session)
    _member(db_session, user, world.workspace, only_project_read)
    _login(client, db_session, user)

    response = client.post(
        "/api/v1/workspaces/acme/projects", json={"key": "NEW", "name": "New"}
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_a_nul_in_a_path_parameter_is_not_found(client, db_session):
    world = _world(db_session)
    _login(client, db_session, world.owner)

    for path in (
        "/api/v1/workspaces/acme%00",
        "/api/v1/workspaces/acme/projects/KIN%00",
    ):
        response = client.get(path)

        assert response.status_code == 404, path
        assert response.json()["error"]["code"] == "NOT_FOUND"


def test_member_lists_filter_projects_and_project_members(client, db_session):
    world = _world(db_session)
    hidden = _project(db_session, world.workspace, "HID")
    archived = _project(db_session, world.workspace, "ARC")
    archived.archived_at = utcnow()
    hidden_role = _role(db_session, world.workspace, "No project read", [])
    _override(db_session, world.owner, hidden, hidden_role)
    _override(db_session, world.empty, world.project, hidden_role)
    db_session.commit()
    _login(client, db_session, world.owner)

    response = client.get("/api/v1/workspaces/acme/members")
    assert response.status_code == 200
    members = {item["user_id"]: item for item in response.json()["items"]}
    assert set(members) == {
        str(user.id) for user in (world.owner, world.member, world.viewer, world.empty)
    }
    for member in members.values():
        assert [project["project_key"] for project in member["projects"]] == ["KIN"]
        assert member["invite"] is None
    empty = members[str(world.empty.id)]["projects"][0]
    assert empty["is_override"] is True
    assert empty["has_access"] is False
    viewer = members[str(world.viewer.id)]["projects"][0]
    assert viewer["is_override"] is False
    assert viewer["has_access"] is True
    assert viewer["can"]["delete"] is False

    project_members = client.get("/api/v1/workspaces/acme/projects/KIN/members")
    assert project_members.status_code == 200
    assert {item["user_id"] for item in project_members.json()["items"]} == set(members)
    assert next(
        item
        for item in project_members.json()["items"]
        if item["user_id"] == str(world.empty.id)
    )["is_override"]


def test_project_member_list_hides_members_without_project_read(client, db_session):
    world = _world(db_session)
    hidden = _user(db_session)
    hidden_role = _role(db_session, world.workspace, "No project access", [])
    _member(db_session, hidden, world.workspace, hidden_role)
    manager = _user(db_session)
    manager_role = _role(
        db_session,
        world.workspace,
        "Project member manager",
        [
            Grant("project", "read"),
            Grant("member", "read"),
            Grant("member", "update"),
        ],
    )
    workspace_reader = _role(
        db_session, world.workspace, "Workspace reader", [Grant("workspace", "read")]
    )
    _member(db_session, manager, world.workspace, workspace_reader)
    _override(db_session, manager, world.project, manager_role)
    _login(client, db_session, manager)

    listed = client.get("/api/v1/workspaces/acme/projects/KIN/members")
    assert listed.status_code == 200
    assert str(hidden.id) not in {item["user_id"] for item in listed.json()["items"]}

    hidden_response = client.put(
        f"/api/v1/workspaces/acme/projects/KIN/members/{hidden.id}",
        json={"role_id": str(world.roles["Viewer"].id)},
    )
    missing_response = client.put(
        f"/api/v1/workspaces/acme/projects/KIN/members/{uuid4()}",
        json={"role_id": str(world.roles["Viewer"].id)},
    )
    assert hidden_response.status_code == missing_response.status_code == 404
    assert _body_without_request_id(hidden_response) == _body_without_request_id(
        missing_response
    )
    assert _request_audit_rows(hidden_response.headers["x-request-id"]) == []


def test_member_mutations_enforce_k9_and_audit_cascade(client, db_session):
    world = _world(db_session)
    manager = _user(db_session)
    manager_role = _role(
        db_session,
        world.workspace,
        "Manager",
        [
            Grant("project", "read"),
            Grant("member", "read"),
            Grant("member", "update"),
            Grant("member", "delete"),
            Grant("work_item", "read"),
        ],
    )
    low = _role(db_session, world.workspace, "Low", [Grant("project", "read")])
    high = _role(
        db_session,
        world.workspace,
        "High",
        [Grant("project", "read"), Grant("dashboard", "read")],
    )
    _member(db_session, manager, world.workspace, manager_role)
    membership = db_session.get(
        WorkspaceMembership, (world.viewer.id, world.workspace.id)
    )
    membership.role_id = high.id
    db_session.commit()
    _login(client, db_session, manager)
    url = f"/api/v1/workspaces/acme/projects/KIN/members/{world.viewer.id}"
    blocked_first_override = client.put(url, json={"role_id": str(low.id)})
    assert blocked_first_override.status_code == 403
    assert blocked_first_override.json()["error"]["code"] == "ESCALATION_FORBIDDEN"
    _override(db_session, world.viewer, world.project, low)

    listed = client.get("/api/v1/workspaces/acme/members").json()["items"]
    viewer = next(item for item in listed if item["user_id"] == str(world.viewer.id))
    assert viewer["projects"][0]["can"]["delete"] is False
    blocked = client.delete(url)
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "ESCALATION_FORBIDDEN"
    assert _request_audit_rows(blocked.headers["x-request-id"]) == []

    membership.role_id = None
    db_session.commit()
    removable = client.get("/api/v1/workspaces/acme/members").json()["items"]
    viewer = next(item for item in removable if item["user_id"] == str(world.viewer.id))
    assert viewer["projects"][0]["can"]["delete"] is True
    removed = client.delete(url)
    assert removed.status_code == 204
    assert len(_request_audit_rows(removed.headers["x-request-id"])) == 1

    _override(db_session, world.viewer, world.project, world.roles["Owner"])
    listed = client.get("/api/v1/workspaces/acme/members").json()["items"]
    viewer = next(item for item in listed if item["user_id"] == str(world.viewer.id))
    assert viewer["can"]["delete"] is False
    revoke = client.delete(f"/api/v1/workspaces/acme/members/{world.viewer.id}")
    assert revoke.status_code == 403
    assert revoke.json()["error"]["code"] == "ESCALATION_FORBIDDEN"
    assert revoke.json()["error"]["params"] == {}
    assert _request_audit_rows(revoke.headers["x-request-id"]) == []

    client.headers.pop("Cookie")
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)
    second = _project(db_session, world.workspace, "TWO")
    _override(db_session, world.viewer, second, low)
    db_session.add(
        Invitation(
            user_id=world.viewer.id,
            workspace_id=world.workspace.id,
            invited_by_id=god.id,
        )
    )
    world.workspace.archived_at = utcnow()
    db_session.commit()
    revoke = client.delete(f"/api/v1/workspaces/acme/members/{world.viewer.id}")
    assert revoke.status_code == 204
    rows = _request_audit_rows(revoke.headers["x-request-id"])
    assert len(rows) == 3
    assert {row.resource_type for row in rows} == {
        "workspace_membership",
        "project_membership",
    }
    assert {
        row.project_id for row in rows if row.resource_type == "project_membership"
    } == {world.project.id, second.id}
    with SessionLocal() as session:
        assert (
            session.get(WorkspaceMembership, (world.viewer.id, world.workspace.id))
            is None
        )
        assert (
            session.get(ProjectMembership, (world.viewer.id, world.project.id)) is None
        )
        assert session.get(ProjectMembership, (world.viewer.id, second.id)) is None
        assert session.get(Invitation, (world.viewer.id, world.workspace.id)) is None


@pytest.mark.parametrize(
    "case",
    [
        "patch_to_high",
        "patch_from_high",
        "put_high_override",
        "delete_high_workspace_role",
        "revoke_high_override",
        "revoke_low_override",
    ],
)
def test_member_mutations_enforce_each_k9_escalation_rule(client, db_session, case):
    world = _world(db_session)
    manager = _user(db_session)
    manager_grants = [
        Grant("project", "read"),
        Grant("member", "read"),
        Grant("member", "update"),
        Grant("member", "delete"),
    ]
    if case.startswith("revoke_"):
        manager_grants.append(Grant("dashboard", "read"))
    manager_role = _role(db_session, world.workspace, "K9 manager", manager_grants)
    low = _role(db_session, world.workspace, "K9 low", [Grant("project", "read")])
    high = _role(
        db_session,
        world.workspace,
        "K9 high",
        [Grant("project", "read"), Grant("dashboard", "read")],
    )
    _member(db_session, manager, world.workspace, manager_role)
    if case.startswith("revoke_"):
        project_manager_role = _role(
            db_session, world.workspace, "K9 project manager", manager_grants[:-1]
        )
        _override(db_session, manager, world.project, project_manager_role)

    target = (
        world.empty
        if case in ("patch_to_high", "revoke_low_override")
        else world.viewer
    )
    membership = db_session.get(WorkspaceMembership, (target.id, world.workspace.id))
    if case == "patch_from_high" or case == "delete_high_workspace_role":
        membership.role_id = high.id
        db_session.commit()
    elif case in ("put_high_override", "revoke_high_override"):
        if case == "revoke_high_override":
            membership.role_id = low.id
            db_session.commit()
        _override(
            db_session,
            target,
            world.project,
            low if case == "put_high_override" else high,
        )
    elif case == "revoke_low_override":
        membership.role_id = low.id
        db_session.commit()
        _override(db_session, target, world.project, low)

    _login(client, db_session, manager)
    if case == "patch_to_high":
        response = client.patch(
            f"/api/v1/workspaces/acme/members/{target.id}",
            json={"role_id": str(high.id)},
        )
    elif case == "patch_from_high":
        response = client.patch(
            f"/api/v1/workspaces/acme/members/{target.id}",
            json={"role_id": str(low.id)},
        )
    elif case == "put_high_override":
        response = client.put(
            f"/api/v1/workspaces/acme/projects/KIN/members/{target.id}",
            json={"role_id": str(high.id)},
        )
    else:
        response = client.delete(f"/api/v1/workspaces/acme/members/{target.id}")

    if case == "revoke_low_override":
        assert response.status_code == 204
        assert len(_request_audit_rows(response.headers["x-request-id"])) == 2
        with SessionLocal() as session:
            assert (
                session.get(WorkspaceMembership, (target.id, world.workspace.id))
                is None
            )
            assert session.get(ProjectMembership, (target.id, world.project.id)) is None
        return

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ESCALATION_FORBIDDEN"
    assert _request_audit_rows(response.headers["x-request-id"]) == []
    with SessionLocal() as session:
        assert (
            session.get(WorkspaceMembership, (target.id, world.workspace.id))
            is not None
        )
        override = session.get(ProjectMembership, (target.id, world.project.id))
        if case == "put_high_override":
            assert override.role_id == low.id
        elif case == "revoke_high_override":
            assert override.role_id == high.id
        else:
            assert override is None
        if case == "patch_to_high":
            assert (
                session.get(
                    WorkspaceMembership, (target.id, world.workspace.id)
                ).role_id
                is None
            )
        elif case in ("patch_from_high", "delete_high_workspace_role"):
            assert (
                session.get(
                    WorkspaceMembership, (target.id, world.workspace.id)
                ).role_id
                == high.id
            )
        elif case == "revoke_high_override":
            assert (
                session.get(
                    WorkspaceMembership, (target.id, world.workspace.id)
                ).role_id
                == low.id
            )
        elif case == "put_high_override":
            assert (
                session.get(
                    WorkspaceMembership, (target.id, world.workspace.id)
                ).role_id
                == world.roles["Viewer"].id
            )


def test_member_changes_godmode_self_and_assignment_results(client, db_session):
    world = _world(db_session)
    god = _user(db_session, is_godmode=True)
    _member(db_session, god, world.workspace, world.roles["Viewer"])
    _login(client, db_session, god)
    member_url = f"/api/v1/workspaces/acme/members/{god.id}"
    project_url = f"/api/v1/workspaces/acme/projects/KIN/members/{god.id}"
    updated = client.patch(member_url, json={"role_id": str(world.roles["Member"].id)})
    assert updated.status_code == 200
    assert updated.json()["can"]["update"] is True
    put = client.put(project_url, json={"role_id": str(world.roles["Viewer"].id)})
    assert put.status_code == 200
    assert put.json()["can"] == {"update": True, "delete": True}
    repeat = client.put(project_url, json={"role_id": str(world.roles["Viewer"].id)})
    assert repeat.status_code == 200
    assert _request_audit_rows(repeat.headers["x-request-id"]) == []
    assert client.delete(project_url).status_code == 204
    assert client.delete(member_url).status_code == 204

    client.headers.pop("Cookie")
    _login(client, db_session, world.owner)
    self_member = f"/api/v1/workspaces/acme/members/{world.owner.id}"
    self_project = f"/api/v1/workspaces/acme/projects/KIN/members/{world.owner.id}"
    for response in (
        client.patch(self_member, json={"role_id": None}),
        client.delete(self_member),
        client.put(self_project, json={"role_id": str(world.roles["Viewer"].id)}),
    ):
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "SELF_MODIFY_FORBIDDEN"
    _override(db_session, world.owner, world.project, world.roles["Owner"])
    response = client.delete(self_project)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "SELF_MODIFY_FORBIDDEN"


def test_assignable_roles_match_mutations_and_cross_workspace_roles_are_hidden(
    client, db_session
):
    world = _world(db_session)
    other, foreign_roles = _workspace(db_session, "other")
    _login(client, db_session, world.owner)
    member_url = f"/api/v1/workspaces/acme/members/{world.empty.id}"
    project_url = f"/api/v1/workspaces/acme/projects/KIN/members/{world.empty.id}"
    workspace_roles = client.get("/api/v1/workspaces/acme/assignable-roles").json()[
        "items"
    ]
    project_roles = client.get(
        "/api/v1/workspaces/acme/assignable-roles", params={"project": "KIN"}
    ).json()["items"]
    for role in workspace_roles:
        response = client.patch(member_url, json={"role_id": role["id"]})
        assert response.status_code == 200
    assert client.patch(member_url, json={"role_id": None}).status_code == 200
    for role in project_roles:
        response = client.put(project_url, json={"role_id": role["id"]})
        assert response.status_code == 200
    assert client.delete(project_url).status_code == 204
    for url, method in ((member_url, client.patch), (project_url, client.put)):
        foreign = method(url, json={"role_id": str(foreign_roles["Viewer"].id)})
        missing = method(url, json={"role_id": str(uuid4())})
        assert foreign.status_code == missing.status_code == 404
        assert _body_without_request_id(foreign) == _body_without_request_id(missing)
    assert other.id != world.workspace.id


def test_override_put_hides_nonproject_member_without_workspace_member_read(
    client, db_session
):
    world = _world(db_session)
    manager = _user(db_session)
    project_manager = _role(
        db_session,
        world.workspace,
        "Project manager only",
        [
            Grant("project", "read"),
            Grant("member", "read"),
            Grant("member", "update"),
            Grant("member", "delete"),
        ],
    )
    _member(db_session, manager, world.workspace, None)
    _override(db_session, manager, world.project, project_manager)
    _login(client, db_session, manager)
    missing = client.put(
        f"/api/v1/workspaces/acme/projects/KIN/members/{uuid4()}",
        json={"role_id": str(world.roles["Viewer"].id)},
    )
    hidden = client.put(
        f"/api/v1/workspaces/acme/projects/KIN/members/{world.empty.id}",
        json={"role_id": str(world.roles["Viewer"].id)},
    )
    assert hidden.status_code == missing.status_code == 404
    assert _body_without_request_id(hidden) == _body_without_request_id(missing)
    low = _role(
        db_session, world.workspace, "Project reader", [Grant("project", "read")]
    )
    _override(db_session, world.empty, world.project, low)
    url = f"/api/v1/workspaces/acme/projects/KIN/members/{world.empty.id}"
    visible = client.put(url, json={"role_id": str(low.id)})
    assert visible.status_code == 200
    assert visible.json()["can"] == {"update": True, "delete": True}
    assert client.delete(url).status_code == 204


@pytest.mark.parametrize(
    "route, action, scope",
    [
        ("workspace_update", "update", "workspace"),
        ("workspace_delete", "delete", "workspace"),
        ("override_put", "update", "project"),
        ("override_delete", "delete", "project"),
    ],
)
@pytest.mark.parametrize("actor_action", ["update", "delete"])
def test_member_mutations_require_member_read_before_write_checks(
    client, db_session, route, action, scope, actor_action
):
    world = _world(db_session)
    actor = _user(db_session)
    grants = [Grant("member", actor_action)]
    if scope == "project":
        grants.insert(0, Grant("project", "read"))
        _member(
            db_session,
            actor,
            world.workspace,
            _role(db_session, world.workspace, "No member read", []),
        )
    actor_role = _role(
        db_session,
        world.workspace,
        f"No member read {scope} {actor_action}",
        grants,
    )
    if scope == "workspace":
        _member(db_session, actor, world.workspace, actor_role)
    else:
        _override(db_session, actor, world.project, actor_role)
    target_role = _role(db_session, world.workspace, "Empty target", [])
    replacement_role = _role(db_session, world.workspace, "Empty replacement", [])
    if scope == "project":
        _override(db_session, world.empty, world.project, target_role)
    _login(client, db_session, actor)

    archived = actor_action == action and route != "workspace_delete"
    if archived:
        if scope == "workspace":
            world.workspace.archived_at = utcnow()
        else:
            world.project.archived_at = utcnow()
        db_session.commit()

    if route == "workspace_update":
        path = "/api/v1/workspaces/acme/members/{user_id}"
        request = client.patch
        payload = {"json": {"role_id": str(replacement_role.id)}}
    elif route == "workspace_delete":
        path = "/api/v1/workspaces/acme/members/{user_id}"
        request = client.delete
        payload = {}
    elif route == "override_put":
        path = "/api/v1/workspaces/acme/projects/KIN/members/{user_id}"
        request = client.put
        payload = {"json": {"role_id": str(replacement_role.id)}}
    else:
        path = "/api/v1/workspaces/acme/projects/KIN/members/{user_id}"
        request = client.delete
        payload = {}

    hidden = request(path.format(user_id=world.empty.id), **payload)
    missing = request(path.format(user_id=uuid4()), **payload)

    assert hidden.status_code == 404, (route, actor_action, hidden.status_code)
    assert missing.status_code == 404
    assert _body_without_request_id(hidden) == _body_without_request_id(missing)
    assert _request_audit_rows(hidden.headers["x-request-id"]) == []
    with SessionLocal() as session:
        assert (
            session.get(
                WorkspaceMembership, (world.empty.id, world.workspace.id)
            ).role_id
            is None
        )
        override = session.get(ProjectMembership, (world.empty.id, world.project.id))
        if scope == "project":
            assert override.role_id == target_role.id
        else:
            assert override is None


def test_member_read_denial_precedes_escalation_for_member_updates(client, db_session):
    world = _world(db_session)
    actor = _user(db_session)
    role = _role(
        db_session,
        world.workspace,
        "Update without member read",
        [Grant("member", "update")],
    )
    _member(db_session, actor, world.workspace, role)
    _login(client, db_session, actor)

    hidden = client.patch(
        f"/api/v1/workspaces/acme/members/{world.owner.id}",
        json={"role_id": str(world.roles["Viewer"].id)},
    )
    missing = client.patch(
        f"/api/v1/workspaces/acme/members/{uuid4()}",
        json={"role_id": str(world.roles["Viewer"].id)},
    )

    assert hidden.status_code == missing.status_code == 404
    assert _body_without_request_id(hidden) == _body_without_request_id(missing)
    assert _request_audit_rows(hidden.headers["x-request-id"]) == []
    with SessionLocal() as session:
        assert (
            session.get(
                WorkspaceMembership, (world.owner.id, world.workspace.id)
            ).role_id
            == world.roles["Owner"].id
        )


def test_member_write_can_flags_require_member_read(client, db_session):
    world = _world(db_session)
    actor = _user(db_session)
    workspace_role = _role(
        db_session,
        world.workspace,
        "Workspace member writer without read",
        [
            Grant("workspace", "read"),
            Grant("project", "read"),
            Grant("member", "create"),
            Grant("member", "update"),
            Grant("member", "delete"),
        ],
    )
    project_role = _role(
        db_session,
        world.workspace,
        "Project member writer without read",
        [
            Grant("project", "read"),
            Grant("member", "create"),
            Grant("member", "update"),
            Grant("member", "delete"),
        ],
    )
    target_role = _role(db_session, world.workspace, "No member grants", [])
    _member(db_session, actor, world.workspace, workspace_role)
    _override(db_session, actor, world.project, project_role)
    _override(db_session, world.empty, world.project, target_role)
    _login(client, db_session, actor)

    workspace_response = client.get("/api/v1/workspaces/acme")
    project_response = client.get("/api/v1/workspaces/acme/projects/KIN")
    assert workspace_response.status_code == project_response.status_code == 200
    assert workspace_response.json()["can"]["update_member"] is False
    assert workspace_response.json()["can"]["delete_member"] is False
    assert project_response.json()["can"]["update_members"] is False

    member_can = can_for_members(
        db_session,
        _actor(actor),
        world.workspace,
        [SimpleNamespace(user_id=world.empty.id, status="invited")],
    )[world.empty.id]
    assert member_can.update is False
    assert member_can.delete is False
    assert member_can.resend_invite is False

    override_can = can_for_project_members(
        db_session,
        _actor(actor),
        world.project,
        [SimpleNamespace(user_id=world.empty.id, status="active")],
        workspace_archived=False,
    )[world.empty.id]
    assert override_can.update is False
    assert override_can.delete is False


def test_member_lists_have_bounded_queries_and_cursor(client, db_session):
    world = _world(db_session)
    _login(client, db_session, world.owner)
    workspace_url = "/api/v1/workspaces/acme/members"
    project_url = "/api/v1/workspaces/acme/projects/KIN/members"
    initial_workspace, small_workspace = _count_queries(
        lambda: client.get(workspace_url)
    )
    initial_project, small_project = _count_queries(lambda: client.get(project_url))
    assert initial_workspace.status_code == initial_project.status_code == 200
    for _ in range(8):
        user = _user(db_session)
        _member(db_session, user, world.workspace, world.roles["Viewer"])
    expanded_workspace, large_workspace = _count_queries(
        lambda: client.get(workspace_url)
    )
    expanded_project, large_project = _count_queries(lambda: client.get(project_url))
    assert expanded_workspace.status_code == expanded_project.status_code == 200
    assert (small_workspace, small_project) == (large_workspace, large_project)
    for url in (workspace_url, project_url):
        first = client.get(url, params={"limit": 2})
        second = client.get(
            url, params={"limit": 2, "cursor": first.json()["next_cursor"]}
        )
        assert first.status_code == second.status_code == 200
        assert not {item["user_id"] for item in first.json()["items"]} & {
            item["user_id"] for item in second.json()["items"]
        }
        assert (
            client.get(url, params={"cursor": "invalid"}).json()["error"]["code"]
            == "BAD_REQUEST"
        )


def test_member_routes_hide_foreign_workspaces_and_unreadable_projects(
    client, db_session
):
    world = _world(db_session)
    _login(client, db_session, world.outsider)
    target_id = world.viewer.id
    role_id = str(world.roles["Viewer"].id)
    requests = [
        ("GET", "", None),
        ("PATCH", "", {"name": "Hidden"}),
        ("GET", "/projects", None),
        ("POST", "/projects", {"key": "NEW", "name": "Hidden"}),
        ("GET", "/projects/KIN", None),
        ("PATCH", "/projects/KIN", {"name": "Hidden"}),
        ("GET", "/members", None),
        ("PATCH", f"/members/{target_id}", {"role_id": role_id}),
        ("DELETE", f"/members/{target_id}", None),
        ("GET", "/projects/KIN/members", None),
        ("PUT", f"/projects/KIN/members/{target_id}", {"role_id": role_id}),
        ("DELETE", f"/projects/KIN/members/{target_id}", None),
        ("GET", "/roles", None),
        ("POST", "/roles", {"name": "Hidden"}),
        ("PATCH", f"/roles/{role_id}", {"name": "Hidden"}),
        ("DELETE", f"/roles/{role_id}", None),
        ("PUT", f"/roles/{role_id}/grants", {"grants": []}),
        ("POST", f"/roles/{role_id}/clone", {}),
        ("GET", "/assignable-roles", None),
        ("GET", "/assignable-roles?project=KIN", None),
    ]
    for method, suffix, payload in requests:
        foreign = client.request(
            method, f"/api/v1/workspaces/acme{suffix}", json=payload
        )
        missing = client.request(
            method, f"/api/v1/workspaces/ghost{suffix}", json=payload
        )
        assert foreign.status_code == missing.status_code == 404
        assert _body_without_request_id(foreign) == _body_without_request_id(missing)


def _interleave_before_workspace_lock(first_request, second_request):
    attempted = threading.Event()
    resume = threading.Event()
    responses = []

    def pause(_connection, _cursor, statement, _parameters, _context, _many):
        if "FOR NO KEY UPDATE" in statement.upper() and not attempted.is_set():
            attempted.set()
            assert resume.wait(timeout=15)

    def run_first():
        with TestClient(app, headers={"Origin": _ORIGIN}, base_url=_BASE_URL) as client:
            responses.append(first_request(client))

    event.listen(engine, "before_cursor_execute", pause)
    thread = threading.Thread(target=run_first)
    thread.start()
    try:
        assert attempted.wait(timeout=15)
        second = second_request()
    finally:
        resume.set()
        thread.join(timeout=15)
        event.remove(engine, "before_cursor_execute", pause)
    assert not thread.is_alive()
    assert len(responses) == 1
    return responses[0], second


def _token_for(session, user):
    token = generate_token()
    session.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(token),
            last_used_at=utcnow(),
            expires_at=utcnow() + timedelta(days=30),
        )
    )
    session.commit()
    return token


@pytest.mark.parametrize(
    "change, expected_status, expected_code",
    [
        pytest.param({"is_godmode": False}, 404, "NOT_FOUND", id="godmode-revoked"),
        pytest.param({"disabled": True}, 401, "UNAUTHENTICATED", id="disabled"),
    ],
)
def test_godmode_revoked_while_waiting_for_workspace_lock(
    client, db_session, change, expected_status, expected_code
):
    world = _world(db_session)
    former = _user(db_session, is_godmode=True)
    token = _token_for(db_session, former)
    _login(client, db_session, _user(db_session, is_godmode=True))

    def first(local):
        local.headers["Cookie"] = f"{SESSION_COOKIE}={token}"
        return local.patch(
            f"/api/v1/workspaces/acme/members/{world.viewer.id}",
            json={"role_id": str(world.roles["Owner"].id)},
        )

    pending, revoked = _interleave_before_workspace_lock(
        first, lambda: client.patch(f"/api/v1/users/{former.id}", json=change)
    )

    assert revoked.status_code == 200
    assert pending.status_code == expected_status
    assert pending.json()["error"]["code"] == expected_code
    assert _request_audit_rows(pending.headers["x-request-id"]) == []
    with SessionLocal() as session:
        membership = session.get(
            WorkspaceMembership, (world.viewer.id, world.workspace.id)
        )
        assert membership.role_id == world.roles["Viewer"].id


def test_member_update_rechecks_actor_role_after_workspace_lock(client, db_session):
    world = _world(db_session)
    manager = _user(db_session)
    manager_role = _role(
        db_session,
        world.workspace,
        "Race manager",
        [Grant("member", "read"), Grant("member", "update"), Grant("project", "read")],
    )
    low = _role(db_session, world.workspace, "Race low", [Grant("project", "read")])
    _member(db_session, manager, world.workspace, manager_role)
    manager_token = _token_for(db_session, manager)
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)

    def first(local):
        local.headers["Cookie"] = f"{SESSION_COOKIE}={manager_token}"
        return local.patch(
            f"/api/v1/workspaces/acme/members/{world.empty.id}",
            json={"role_id": str(low.id)},
        )

    pending, demotion = _interleave_before_workspace_lock(
        first,
        lambda: client.patch(
            f"/api/v1/workspaces/acme/members/{manager.id}", json={"role_id": None}
        ),
    )
    assert demotion.status_code == 200
    assert pending.status_code == 404
    assert _request_audit_rows(pending.headers["x-request-id"]) == []
    with SessionLocal() as session:
        assert (
            session.get(
                WorkspaceMembership, (world.empty.id, world.workspace.id)
            ).role_id
            is None
        )


def test_revoke_rechecks_new_override_after_workspace_lock(client, db_session):
    world = _world(db_session)
    manager = _user(db_session)
    manager_role = _role(
        db_session,
        world.workspace,
        "Race revoker",
        [Grant("member", "read"), Grant("member", "delete"), Grant("project", "read")],
    )
    _member(db_session, manager, world.workspace, manager_role)
    manager_token = _token_for(db_session, manager)
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)

    def first(local):
        local.headers["Cookie"] = f"{SESSION_COOKIE}={manager_token}"
        return local.delete(f"/api/v1/workspaces/acme/members/{world.empty.id}")

    pending, override = _interleave_before_workspace_lock(
        first,
        lambda: client.put(
            f"/api/v1/workspaces/acme/projects/KIN/members/{world.empty.id}",
            json={"role_id": str(world.roles["Owner"].id)},
        ),
    )
    assert override.status_code == 200
    assert len(_request_audit_rows(override.headers["x-request-id"])) == 1
    assert pending.status_code == 403
    assert pending.json()["error"]["code"] == "ESCALATION_FORBIDDEN"
    assert _request_audit_rows(pending.headers["x-request-id"]) == []
    with SessionLocal() as session:
        assert (
            session.get(WorkspaceMembership, (world.empty.id, world.workspace.id))
            is not None
        )
        assert (
            session.get(ProjectMembership, (world.empty.id, world.project.id))
            is not None
        )


def test_member_update_rechecks_changed_grants_after_workspace_lock(client, db_session):
    world = _world(db_session)
    manager = _user(db_session)
    manager_role = _role(
        db_session,
        world.workspace,
        "Race grants",
        [Grant("member", "read"), Grant("member", "update"), Grant("project", "read")],
    )
    _member(db_session, manager, world.workspace, manager_role)
    manager_token = _token_for(db_session, manager)
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)

    def first(local):
        local.headers["Cookie"] = f"{SESSION_COOKIE}={manager_token}"
        return local.patch(
            f"/api/v1/workspaces/acme/members/{world.empty.id}", json={"role_id": None}
        )

    pending, grants = _interleave_before_workspace_lock(
        first,
        lambda: client.put(
            f"/api/v1/workspaces/acme/roles/{manager_role.id}/grants",
            json={"grants": [{"resource": "member", "action": "read"}]},
        ),
    )
    assert grants.status_code == 200
    assert len(_request_audit_rows(grants.headers["x-request-id"])) == 2
    assert pending.status_code == 403
    assert pending.json()["error"]["code"] == "FORBIDDEN"
    assert _request_audit_rows(pending.headers["x-request-id"]) == []


@pytest.mark.parametrize("operation", ["patch", "put"])
def test_narrowed_scope_is_rechecked_after_workspace_lock(
    client, db_session, operation
):
    world = _world(db_session)
    manager = _user(db_session)
    base = [
        Grant("member", "read"),
        Grant("member", "update"),
        Grant("project", "read"),
    ]
    manager_role = _role(
        db_session,
        world.workspace,
        "Race scope",
        [*base, Grant("work_item", "update")],
    )
    editor = _role(
        db_session,
        world.workspace,
        "Race editor",
        [Grant("project", "read"), Grant("work_item", "update")],
    )
    _member(db_session, manager, world.workspace, manager_role)
    manager_token = _token_for(db_session, manager)
    _login(client, db_session, _user(db_session, is_godmode=True))

    def first(local):
        local.headers["Cookie"] = f"{SESSION_COOKIE}={manager_token}"
        if operation == "patch":
            return local.patch(
                f"/api/v1/workspaces/acme/members/{world.empty.id}",
                json={"role_id": str(editor.id)},
            )
        return local.put(
            f"/api/v1/workspaces/acme/projects/KIN/members/{world.empty.id}",
            json={"role_id": str(editor.id)},
        )

    narrowed = [
        {"resource": grant.resource, "action": grant.action} for grant in base
    ] + [
        {"resource": "work_item", "action": "update", "scope": "own"},
    ]
    pending, grants = _interleave_before_workspace_lock(
        first,
        lambda: client.put(
            f"/api/v1/workspaces/acme/roles/{manager_role.id}/grants",
            json={"grants": narrowed},
        ),
    )

    assert grants.status_code == 200
    assert pending.status_code == 403
    assert pending.json()["error"]["code"] == "ESCALATION_FORBIDDEN"
    assert _request_audit_rows(pending.headers["x-request-id"]) == []


@pytest.mark.parametrize(
    "operation", ["update_member", "remove_member", "put_override", "delete_override"]
)
def test_member_read_revoked_while_waiting_for_lock(client, db_session, operation):
    world = _world(db_session)
    writes = [
        Grant("project", "read"),
        Grant("member", "update"),
        Grant("member", "delete"),
    ]
    reader_role = _role(
        db_session,
        world.workspace,
        "Reader writer",
        [Grant("member", "read"), *writes],
    )
    writer_role = _role(db_session, world.workspace, "Writer only", writes)
    low = _role(db_session, world.workspace, "Low", [Grant("project", "read")])
    actor = _user(db_session)
    _member(db_session, actor, world.workspace, reader_role)
    target = world.empty
    if operation != "update_member":
        db_session.get(
            WorkspaceMembership, (target.id, world.workspace.id)
        ).role_id = low.id
        db_session.commit()
    if operation == "delete_override":
        _override(db_session, target, world.project, low)
    token = _token_for(db_session, actor)
    _login(client, db_session, _user(db_session, is_godmode=True))
    member_url = f"/api/v1/workspaces/acme/members/{target.id}"
    project_url = f"/api/v1/workspaces/acme/projects/KIN/members/{target.id}"

    def first(local):
        local.headers["Cookie"] = f"{SESSION_COOKIE}={token}"
        if operation == "update_member":
            return local.patch(member_url, json={"role_id": str(low.id)})
        if operation == "remove_member":
            return local.delete(member_url)
        if operation == "put_override":
            return local.put(project_url, json={"role_id": str(low.id)})
        return local.delete(project_url)

    pending, demotion = _interleave_before_workspace_lock(
        first,
        lambda: client.patch(
            f"/api/v1/workspaces/acme/members/{actor.id}",
            json={"role_id": str(writer_role.id)},
        ),
    )

    assert demotion.status_code == 200
    assert pending.status_code == 404, pending.text
    assert _request_audit_rows(pending.headers["x-request-id"]) == []
    with SessionLocal() as session:
        membership = session.get(WorkspaceMembership, (target.id, world.workspace.id))
        assert membership.role_id == (None if operation == "update_member" else low.id)
        override = session.get(ProjectMembership, (target.id, world.project.id))
        assert (override.role_id if override else None) == (
            low.id if operation == "delete_override" else None
        )


def _race_item(session, project, creator) -> None:
    session.add(
        WorkItem(
            project_id=project.id,
            number=1,
            title="Race item",
            state_id=UUID(_todo_state_id(session, project)),
            created_by_id=creator.id,
        )
    )
    session.commit()


def _todo_state_id(session, project) -> str:
    seed_project_states(session, project)
    session.commit()
    return str(
        session.scalar(
            select(State.id).where(State.project_id == project.id, State.name == "Todo")
        )
    )


@pytest.mark.parametrize(
    "operation",
    [
        "update_workspace",
        "create_project",
        "update_project",
        "remove_member",
        "put_override",
        "delete_override",
        "update_state",
        "update_work_item",
    ],
)
def test_mutations_recheck_actor_rights_after_workspace_lock(
    client, db_session, operation
):
    world = _world(db_session)
    grants = {
        "update_workspace": [
            Grant("workspace", "read"),
            Grant("workspace", "update"),
        ],
        "create_project": [Grant("project", "create")],
        "update_project": [
            Grant("project", "read"),
            Grant("project", "update"),
        ],
        "remove_member": [Grant("member", "read"), Grant("member", "delete")],
        "put_override": [
            Grant("project", "read"),
            Grant("member", "read"),
            Grant("member", "update"),
        ],
        "delete_override": [
            Grant("project", "read"),
            Grant("member", "read"),
            Grant("member", "delete"),
        ],
        "update_state": [Grant("project", "read"), Grant("state", "update")],
        "update_work_item": [
            Grant("project", "read"),
            Grant("work_item", "read"),
            Grant("work_item", "update"),
        ],
    }[operation]
    reduced_grants = {
        "update_workspace": [Grant("workspace", "read")],
        "create_project": [Grant("workspace", "read")],
        "update_project": [Grant("project", "read")],
        "remove_member": [Grant("member", "read")],
        "put_override": [Grant("project", "read"), Grant("member", "read")],
        "delete_override": [Grant("project", "read"), Grant("member", "read")],
        "update_state": [Grant("project", "read")],
        "update_work_item": [Grant("project", "read"), Grant("work_item", "read")],
    }[operation]
    actor = _user(db_session)
    role = _role(db_session, world.workspace, "Race actor", grants)
    reduced_role = _role(
        db_session, world.workspace, "Race actor after demotion", reduced_grants
    )
    low = _role(db_session, world.workspace, "Race low", [Grant("project", "read")])
    _member(db_session, actor, world.workspace, role)
    target = world.empty
    target_membership = db_session.get(
        WorkspaceMembership, (target.id, world.workspace.id)
    )
    target_membership.role_id = low.id
    db_session.commit()
    if operation == "delete_override":
        _override(db_session, target, world.project, low)
    state_id = (
        _todo_state_id(db_session, world.project)
        if operation == "update_state"
        else None
    )
    if operation == "update_work_item":
        _race_item(db_session, world.project, actor)
    actor_token = _token_for(db_session, actor)
    _login(client, db_session, _user(db_session, is_godmode=True))

    def first(local):
        local.headers["Cookie"] = f"{SESSION_COOKIE}={actor_token}"
        if operation == "update_work_item":
            return local.patch(
                "/api/v1/workspaces/acme/projects/KIN/work-items/KIN-1",
                json={"title": "Changed"},
            )
        if operation == "update_state":
            return local.patch(
                f"/api/v1/workspaces/acme/projects/KIN/states/{state_id}",
                json={"name": "Changed"},
            )
        if operation == "update_workspace":
            return local.patch("/api/v1/workspaces/acme", json={"name": "Changed"})
        if operation == "create_project":
            return local.post(
                "/api/v1/workspaces/acme/projects",
                json={"key": "NEW", "name": "New"},
            )
        if operation == "update_project":
            return local.patch(
                "/api/v1/workspaces/acme/projects/KIN", json={"name": "Changed"}
            )
        if operation == "remove_member":
            return local.delete(f"/api/v1/workspaces/acme/members/{target.id}")
        if operation == "put_override":
            return local.put(
                f"/api/v1/workspaces/acme/projects/KIN/members/{target.id}",
                json={"role_id": str(low.id)},
            )
        return local.delete(f"/api/v1/workspaces/acme/projects/KIN/members/{target.id}")

    pending, demotion = _interleave_before_workspace_lock(
        first,
        lambda: client.patch(
            f"/api/v1/workspaces/acme/members/{actor.id}",
            json={"role_id": str(reduced_role.id)},
        ),
    )

    assert demotion.status_code == 200
    assert pending.status_code == 403
    assert pending.json()["error"]["code"] == "FORBIDDEN"
    assert _request_audit_rows(pending.headers["x-request-id"]) == []
    with SessionLocal() as session:
        assert (
            session.get(WorkspaceMembership, (actor.id, world.workspace.id)).role_id
            == reduced_role.id
        )
        if operation == "update_workspace":
            assert session.get(Workspace, world.workspace.id).name == "ACME"
        elif operation == "create_project":
            assert (
                session.scalar(
                    select(Project).where(
                        Project.workspace_id == world.workspace.id,
                        Project.key == "NEW",
                    )
                )
                is None
            )
        elif operation == "update_project":
            assert session.get(Project, world.project.id).name == "Kinet"
        elif operation == "remove_member":
            assert (
                session.get(
                    WorkspaceMembership, (target.id, world.workspace.id)
                ).role_id
                == low.id
            )
        elif operation == "put_override":
            assert session.get(ProjectMembership, (target.id, world.project.id)) is None
        elif operation == "update_state":
            assert (
                session.scalar(select(State.name).where(State.id == state_id)) == "Todo"
            )
        elif operation == "update_work_item":
            assert session.scalar(select(WorkItem.title)) == "Race item"
        else:
            assert (
                session.get(ProjectMembership, (target.id, world.project.id)).role_id
                == low.id
            )


@pytest.mark.parametrize(
    "operation",
    [
        "update_workspace",
        "update_project",
        "update_member",
        "update_role",
        "update_state",
        "update_work_item",
    ],
)
def test_mutations_recheck_archive_state_after_workspace_lock(
    client, db_session, operation
):
    world = _world(db_session)
    god = _user(db_session, is_godmode=True)
    token = _token_for(db_session, god)
    state_id = (
        _todo_state_id(db_session, world.project)
        if operation == "update_state"
        else None
    )
    if operation == "update_work_item":
        _race_item(db_session, world.project, god)

    def first(local):
        local.headers["Cookie"] = f"{SESSION_COOKIE}={token}"
        if operation == "update_work_item":
            return local.patch(
                "/api/v1/workspaces/acme/projects/KIN/work-items/KIN-1",
                json={"title": "Changed"},
            )
        if operation == "update_state":
            return local.patch(
                f"/api/v1/workspaces/acme/projects/KIN/states/{state_id}",
                json={"name": "Changed"},
            )
        if operation == "update_workspace":
            return local.patch("/api/v1/workspaces/acme", json={"name": "Changed"})
        if operation == "update_project":
            return local.patch(
                "/api/v1/workspaces/acme/projects/KIN", json={"name": "Changed"}
            )
        if operation == "update_member":
            return local.patch(
                f"/api/v1/workspaces/acme/members/{world.viewer.id}",
                json={"role_id": str(world.roles["Owner"].id)},
            )
        return local.patch(
            f"/api/v1/workspaces/acme/roles/{world.roles['Viewer'].id}",
            json={"name": "Changed"},
        )

    def archive():
        with SessionLocal() as session:
            if operation == "update_project":
                resource = session.get(Project, world.project.id)
            else:
                resource = session.get(Workspace, world.workspace.id)
            resource.archived_at = utcnow()
            session.commit()

    pending, _ = _interleave_before_workspace_lock(first, archive)

    assert pending.status_code == 409
    assert pending.json()["error"]["code"] == "ARCHIVED"
    assert _request_audit_rows(pending.headers["x-request-id"]) == []
    with SessionLocal() as session:
        if operation == "update_project":
            assert session.get(Project, world.project.id).archived_at is not None
            assert session.get(Project, world.project.id).name == "Kinet"
            assert session.get(Workspace, world.workspace.id).archived_at is None
        else:
            assert session.get(Workspace, world.workspace.id).archived_at is not None
        if operation == "update_workspace":
            assert session.get(Workspace, world.workspace.id).name == "ACME"
        elif operation == "update_member":
            assert (
                session.get(
                    WorkspaceMembership, (world.viewer.id, world.workspace.id)
                ).role_id
                == world.roles["Viewer"].id
            )
        elif operation == "update_state":
            assert (
                session.scalar(select(State.name).where(State.id == state_id)) == "Todo"
            )
        elif operation == "update_role":
            assert session.get(Role, world.roles["Viewer"].id).name == "Viewer"
        elif operation == "update_work_item":
            assert session.scalar(select(WorkItem.title)) == "Race item"


def test_role_grant_updates_wait_for_workspace_mutations(client, db_session):
    world = _world(db_session)
    actor = _user(db_session)
    actor_role = _role(
        db_session,
        world.workspace,
        "Locking manager",
        [
            Grant("project", "read"),
            Grant("member", "read"),
            Grant("member", "update"),
        ],
    )
    low = _role(db_session, world.workspace, "Locking low", [Grant("project", "read")])
    _member(db_session, actor, world.workspace, actor_role)
    actor_token = _token_for(db_session, actor)
    _login(client, db_session, _user(db_session, is_godmode=True))
    locked = threading.Event()
    release = threading.Event()
    second_lock_attempted = threading.Event()
    locked_connection = None

    def pause_after_lock(connection, _cursor, statement, _parameters, _context, _many):
        nonlocal locked_connection
        if "FOR NO KEY UPDATE" in statement.upper() and not locked.is_set():
            locked_connection = connection
            locked.set()
            assert release.wait(timeout=15)

    def observe_second_lock(
        connection, _cursor, statement, _parameters, _context, _many
    ):
        if (
            locked.is_set()
            and connection is not locked_connection
            and "FOR NO KEY UPDATE" in statement.upper()
        ):
            second_lock_attempted.set()

    def assign_role():
        with TestClient(app, headers={"Origin": _ORIGIN}, base_url=_BASE_URL) as local:
            local.headers["Cookie"] = f"{SESSION_COOKIE}={actor_token}"
            return local.patch(
                f"/api/v1/workspaces/acme/members/{world.empty.id}",
                json={"role_id": str(low.id)},
            )

    def update_grants():
        return client.put(
            f"/api/v1/workspaces/acme/roles/{actor_role.id}/grants",
            json={
                "grants": [
                    {"resource": "project", "action": "read"},
                    {"resource": "member", "action": "read"},
                ]
            },
        )

    event.listen(engine, "after_cursor_execute", pause_after_lock)
    event.listen(engine, "before_cursor_execute", observe_second_lock)
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            assignment = executor.submit(assign_role)
            try:
                assert locked.wait(timeout=15)
                grant_update = executor.submit(update_grants)
                assert second_lock_attempted.wait(timeout=5)
                with pytest.raises(TimeoutError):
                    grant_update.result(timeout=0.2)
            finally:
                release.set()
            assigned = assignment.result(timeout=15)
            updated = grant_update.result(timeout=15)
    finally:
        event.remove(engine, "after_cursor_execute", pause_after_lock)
        event.remove(engine, "before_cursor_execute", observe_second_lock)

    assert assigned.status_code == 200
    assert updated.status_code == 200


def test_override_rechecks_project_archive_after_workspace_lock(client, db_session):
    world = _world(db_session)
    god = _user(db_session, is_godmode=True)
    token = _token_for(db_session, god)

    def first(local):
        local.headers["Cookie"] = f"{SESSION_COOKIE}={token}"
        return local.put(
            f"/api/v1/workspaces/acme/projects/KIN/members/{world.empty.id}",
            json={"role_id": str(world.roles["Viewer"].id)},
        )

    def archive_project():
        with SessionLocal() as session:
            session.scalars(
                select(Workspace)
                .where(Workspace.id == world.workspace.id)
                .with_for_update(key_share=True)
            ).one()
            project = session.get(Project, world.project.id)
            project.archived_at = utcnow()
            session.commit()

    pending, _ = _interleave_before_workspace_lock(first, archive_project)
    assert pending.status_code == 409
    assert pending.json()["error"]["code"] == "ARCHIVED"
    assert _request_audit_rows(pending.headers["x-request-id"]) == []
    with SessionLocal() as session:
        assert (
            session.get(ProjectMembership, (world.empty.id, world.project.id)) is None
        )


def test_catalog_matrix_has_a_real_route_or_explicitly_future_resource(
    client, db_session
):
    world = _world(db_session)
    god = _user(db_session, is_godmode=True)
    _login(client, db_session, god)
    workspace = "/api/v1/workspaces/acme"
    project = f"{workspace}/projects/KIN"
    member = f"{workspace}/members/{world.empty.id}"
    override = f"{project}/members/{world.empty.id}"
    cases = [
        ("workspace", "read", "GET", workspace, None, 200),
        ("workspace", "update", "PATCH", workspace, {"name": "ACME"}, 200),
        (
            "project",
            "create",
            "POST",
            f"{workspace}/projects",
            {"key": "NEW", "name": "New"},
            201,
        ),
        ("project", "read", "GET", project, None, 200),
        ("project", "update", "PATCH", project, {"name": "Kinet"}, 200),
        ("member", "read", "GET", f"{workspace}/members", None, 200),
        ("member", "update", "PATCH", member, {"role_id": None}, 200),
        ("member", "read", "GET", f"{project}/members", None, 200),
        (
            "member",
            "update",
            "PUT",
            override,
            {"role_id": str(world.roles["Viewer"].id)},
            200,
        ),
        ("member", "delete", "DELETE", override, None, 204),
        ("role", "read", "GET", f"{workspace}/roles", None, 200),
        ("member", "delete", "DELETE", member, None, 204),
    ]
    later_m1 = {("project", "delete"), ("member", "create"), ("audit_log", "read")}
    later_resources = {
        "work_item",
        "comment",
        "state",
        "label",
        "dashboard",
        "timeline",
    }
    catalog = {
        (entry.resource, entry.action)
        for entry in db_session.scalars(select(PermissionCatalog))
    }
    assert later_resources <= {resource for resource, _ in catalog}
    covered = {(resource, action) for resource, action, *_ in cases}
    pending = {
        (resource, action)
        for resource, action in catalog
        if resource in later_resources
    }
    assert catalog == covered | later_m1 | pending
    for resource, action, method, url, payload, status in cases:
        response = client.request(method, url, json=payload)
        assert response.status_code == status, (resource, action, response.text)


_ITEMS = "/api/v1/workspaces/{workspace_slug}/projects/{project_key}/items"


def _scope_gate_app() -> FastAPI:
    mini = FastAPI()
    mini.add_middleware(RequestContextMiddleware)
    register_exception_handlers(mini)

    @mini.get(_ITEMS, dependencies=[Depends(Can("work_item", "read", any_scope=True))])
    def read_any_scope():
        return {"ok": True}

    @mini.get(_ITEMS + "/all", dependencies=[Depends(Can("work_item", "read"))])
    def read_scope_all():
        return {"ok": True}

    @mini.post(
        _ITEMS, dependencies=[Depends(Can("work_item", "create", any_scope=True))]
    )
    def create_any_scope():
        return {"ok": True}

    return mini


def _scoped_user(session, world, name: str, grants) -> AppUser:
    user = _user(session)
    _member(
        session, user, world.workspace, _role(session, world.workspace, name, grants)
    )
    return user


def test_any_scope_gate_lets_own_and_assigned_grants_through(db_session):
    world = _world(db_session)
    project_read = Grant("project", "read")
    own = _scoped_user(
        db_session,
        world,
        "Own reader",
        [project_read, Grant("work_item", "read", scope="own")],
    )
    assigned = _scoped_user(
        db_session,
        world,
        "Assigned reader",
        [project_read, Grant("work_item", "read", scope="assigned")],
    )
    ungranted = _scoped_user(db_session, world, "No item grant", [project_read])
    no_project_read = _scoped_user(
        db_session,
        world,
        "No project read",
        [Grant("work_item", "read", scope="own")],
    )

    with TestClient(_scope_gate_app()) as scope_client:
        for user in (own, assigned):
            _login(scope_client, db_session, user)
            assert scope_client.get(_items("KIN")).status_code == 200
            # Scope all refuses an own or assigned grant, so the gate stays strict.
            assert scope_client.get(_items("KIN") + "/all").status_code == 403

        _login(scope_client, db_session, ungranted)
        assert scope_client.get(_items("KIN")).status_code == 403

        _login(scope_client, db_session, no_project_read)
        assert scope_client.get(_items("KIN")).status_code == 404


def test_any_scope_create_gate_is_hidden_on_archived_project(db_session):
    world = _world(db_session)
    creator = _scoped_user(
        db_session,
        world,
        "Own creator",
        [Grant("project", "read"), Grant("work_item", "create")],
    )

    with TestClient(_scope_gate_app()) as scope_client:
        _login(scope_client, db_session, creator)
        assert scope_client.post(_items("KIN")).status_code == 200

        _set_archive_state(
            db_session,
            world.workspace,
            world.project,
            workspace_archived=False,
            project_archived=True,
        )
        assert scope_client.post(_items("KIN")).status_code == 409


def _items(project_key: str) -> str:
    return _ITEMS.format(workspace_slug="acme", project_key=project_key)
