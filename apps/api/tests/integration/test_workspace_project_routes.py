import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import event, select

from src.core.db import SessionLocal, engine
from src.core.security import hash_token
from src.core.time import utcnow
from src.main import app
from src.modules.access.catalog import DEFAULT_ROLE_GRANTS
from src.modules.access.models import Role, RoleGrant
from src.modules.audit.models import AuditLog
from src.modules.identity.models import AppUser, UserSession
from src.modules.workspaces.models import (
    Project,
    ProjectMembership,
    Workspace,
    WorkspaceMembership,
)

_ORIGIN = "http://localhost:3101"
_BASE_URL = "https://testserver"


def _user_session(session, *, godmode: bool = False) -> tuple[AppUser, str]:
    token = uuid4().hex
    now = utcnow()
    user = AppUser(
        email=f"{uuid4().hex}@example.com",
        name="Workspace API Tester",
        status="active",
        is_godmode=godmode,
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
    session.commit()
    return user, token


def _login(client: TestClient, token: str) -> None:
    client.cookies.set("kinet_session", token)


def _seed_workspace(session, slug: str = "acme") -> tuple[Workspace, dict[str, Role]]:
    workspace = Workspace(name=slug.upper(), slug=slug)
    session.add(workspace)
    session.flush()
    roles: dict[str, Role] = {}
    for name, grants in DEFAULT_ROLE_GRANTS.items():
        role = Role(workspace_id=workspace.id, name=name)
        session.add(role)
        session.flush()
        roles[name] = role
        session.add_all(
            [
                RoleGrant(
                    role_id=role.id,
                    resource=grant.resource,
                    action=grant.action,
                    scope=grant.scope,
                    field_groups=list(grant.field_groups),
                )
                for grant in grants
            ]
        )
    session.commit()
    return workspace, roles


def _add_member(session, user: AppUser, workspace: Workspace, role: Role) -> None:
    session.add(
        WorkspaceMembership(user_id=user.id, workspace_id=workspace.id, role_id=role.id)
    )
    session.commit()


def _add_project(
    session, workspace: Workspace, key: str = "KIN", *, archived: bool = False
) -> Project:
    project = Project(
        workspace_id=workspace.id,
        key=key,
        name=f"Project {key}",
        archived_at=utcnow() if archived else None,
    )
    session.add(project)
    session.commit()
    return project


def _error_without_request_id(response):
    body = response.json()
    body["error"].pop("request_id")
    return response.status_code, body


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


def test_workspace_and_project_routes_are_real_and_audited(client, db_session):
    actor, token = _user_session(db_session, godmode=True)
    _login(client, token)

    created_workspace = client.post(
        "/api/v1/workspaces", json={"name": "Kinet Team", "slug": "kinet-team"}
    )

    assert created_workspace.status_code == 201
    workspace = created_workspace.json()
    assert workspace["name"] == "Kinet Team"
    assert workspace["slug"] == "kinet-team"
    assert workspace["can"]["read"] is True
    assert workspace["can"]["manage_roles"] is True
    workspace_id = UUID(workspace["id"])
    create_request_id = created_workspace.headers["x-request-id"]

    with SessionLocal() as session:
        assert (
            session.scalar(
                select(WorkspaceMembership.user_id).where(
                    WorkspaceMembership.workspace_id == workspace_id,
                    WorkspaceMembership.user_id == actor.id,
                )
            )
            is None
        )
        assert (
            session.scalar(select(Role.id).where(Role.workspace_id == workspace_id))
            is not None
        )
        created_rows = session.scalars(
            select(AuditLog).where(AuditLog.request_id == create_request_id)
        ).all()
        expected_grants = sum(len(grants) for grants in DEFAULT_ROLE_GRANTS.values())
        assert sum(row.resource_type == "workspace" for row in created_rows) == 1
        assert sum(row.resource_type == "role" for row in created_rows) == 4
        assert sum(row.resource_type == "role_grant" for row in created_rows) == (
            expected_grants
        )
        role_rows = [row for row in created_rows if row.resource_type == "role"]
        assert all("name" in row.changes for row in role_rows)
        assert {row.actor_id for row in created_rows} == {actor.id}

    workspace_list = client.get("/api/v1/workspaces")
    assert workspace_list.status_code == 200
    assert [item["slug"] for item in workspace_list.json()["items"]] == ["kinet-team"]

    workspace_detail = client.get("/api/v1/workspaces/kinet-team")
    assert workspace_detail.status_code == 200
    assert workspace_detail.json()["id"] == str(workspace_id)

    updated_workspace = client.patch(
        "/api/v1/workspaces/kinet-team", json={"name": "Kinet Product Team"}
    )
    assert updated_workspace.status_code == 200
    assert updated_workspace.json()["name"] == "Kinet Product Team"
    workspace_audit_id = updated_workspace.headers["x-request-id"]

    unchanged_workspace = client.patch(
        "/api/v1/workspaces/kinet-team", json={"name": "Kinet Product Team"}
    )
    assert unchanged_workspace.status_code == 200
    with SessionLocal() as session:
        assert (
            session.scalar(
                select(AuditLog.id).where(AuditLog.request_id == workspace_audit_id)
            )
            is not None
        )
        assert (
            session.scalar(
                select(AuditLog.id).where(
                    AuditLog.request_id == unchanged_workspace.headers["x-request-id"]
                )
            )
            is None
        )

    created_project = client.post(
        "/api/v1/workspaces/kinet-team/projects",
        json={
            "key": "KIN",
            "name": "Kinet",
            "description": "First line\n\tSecond line",
            "start_date": "2026-01-02",
            "target_date": "2026-12-31",
        },
    )
    assert created_project.status_code == 201
    project = created_project.json()
    assert project["description"] == "First line\n\tSecond line"
    assert project["start_date"] == "2026-01-02"
    project_audit_id = created_project.headers["x-request-id"]
    with SessionLocal() as session:
        rows = session.scalars(
            select(AuditLog).where(AuditLog.request_id == project_audit_id)
        ).all()
        # One project row plus the six default states, all in one request.
        assert len(rows) == 7
        project_rows = [row for row in rows if row.resource_type == "project"]
        assert [(row.resource_type, row.action) for row in project_rows] == [
            ("project", "create")
        ]
        assert sum(row.resource_type == "state" for row in rows) == 6
        assert {str(row.project_id) for row in rows} == {project["id"]}

    project_list = client.get("/api/v1/workspaces/kinet-team/projects")
    assert project_list.status_code == 200
    assert [item["key"] for item in project_list.json()["items"]] == ["KIN"]

    project_detail = client.get("/api/v1/workspaces/kinet-team/projects/KIN")
    assert project_detail.status_code == 200
    assert project_detail.json()["id"] == project["id"]

    updated_project = client.patch(
        "/api/v1/workspaces/kinet-team/projects/KIN",
        json={"name": "Kinet Core", "description": None, "target_date": None},
    )
    assert updated_project.status_code == 200
    assert updated_project.json()["name"] == "Kinet Core"
    assert updated_project.json()["description"] is None
    assert updated_project.json()["target_date"] is None
    with SessionLocal() as session:
        rows = session.scalars(
            select(AuditLog).where(
                AuditLog.request_id == updated_project.headers["x-request-id"]
            )
        ).all()
        assert len(rows) == 1
        assert rows[0].changes["name"]["after"] == "Kinet Core"
        assert rows[0].changes["target_date"]["before"] == "2026-12-31"

    unchanged_project = client.patch(
        "/api/v1/workspaces/kinet-team/projects/KIN",
        json={"name": "Kinet Core"},
    )
    assert unchanged_project.status_code == 200
    with SessionLocal() as session:
        assert (
            session.scalar(
                select(AuditLog.id).where(
                    AuditLog.request_id == unchanged_project.headers["x-request-id"]
                )
            )
            is None
        )


def test_workspace_and_project_routes_hide_unreadable_resources(client, db_session):
    workspace, roles = _seed_workspace(db_session)
    project = _add_project(db_session, workspace)
    outsider, outsider_token = _user_session(db_session)
    member, member_token = _user_session(db_session)
    _add_member(db_session, member, workspace, roles["Owner"])
    hidden_role = Role(workspace_id=workspace.id, name="No Project Access")
    db_session.add(hidden_role)
    db_session.flush()
    db_session.add(
        ProjectMembership(
            user_id=member.id,
            project_id=project.id,
            workspace_id=workspace.id,
            role_id=hidden_role.id,
        )
    )
    db_session.commit()

    _login(client, outsider_token)
    assert client.get("/api/v1/workspaces").json()["items"] == []
    assert (
        client.post("/api/v1/workspaces", json={"name": "Nope", "slug": "nope"}).json()[
            "error"
        ]["code"]
        == "NOT_FOUND"
    )

    workspace_get = client.get("/api/v1/workspaces/acme")
    workspace_missing = client.get("/api/v1/workspaces/not-found")
    assert _error_without_request_id(workspace_get) == _error_without_request_id(
        workspace_missing
    )
    workspace_patch = client.patch("/api/v1/workspaces/acme", json={"name": "Hidden"})
    workspace_patch_missing = client.patch(
        "/api/v1/workspaces/not-found", json={"name": "Hidden"}
    )
    assert _error_without_request_id(workspace_patch) == _error_without_request_id(
        workspace_patch_missing
    )
    projects_get = client.get("/api/v1/workspaces/acme/projects")
    projects_missing = client.get("/api/v1/workspaces/not-found/projects")
    assert _error_without_request_id(projects_get) == _error_without_request_id(
        projects_missing
    )
    project_create = client.post(
        "/api/v1/workspaces/acme/projects", json={"key": "NEW", "name": "New"}
    )
    project_create_missing = client.post(
        "/api/v1/workspaces/not-found/projects",
        json={"key": "NEW", "name": "New"},
    )
    assert _error_without_request_id(project_create) == _error_without_request_id(
        project_create_missing
    )

    _login(client, member_token)
    assert client.get("/api/v1/workspaces/acme/projects").json()["items"] == []
    project_get = client.get("/api/v1/workspaces/acme/projects/KIN")
    project_missing = client.get("/api/v1/workspaces/acme/projects/OTHER")
    assert _error_without_request_id(project_get) == _error_without_request_id(
        project_missing
    )
    project_patch = client.patch(
        "/api/v1/workspaces/acme/projects/KIN", json={"name": "Hidden"}
    )
    project_patch_missing = client.patch(
        "/api/v1/workspaces/acme/projects/OTHER", json={"name": "Hidden"}
    )
    assert _error_without_request_id(project_patch) == _error_without_request_id(
        project_patch_missing
    )

    updated_workspace = client.patch(
        "/api/v1/workspaces/acme", json={"name": "ACME Updated"}
    )
    assert updated_workspace.status_code == 200
    created_project = client.post(
        "/api/v1/workspaces/acme/projects",
        json={"key": "NEW", "name": "Workspace role project"},
    )
    assert created_project.status_code == 201
    project_get = client.get("/api/v1/workspaces/acme/projects/NEW")
    assert project_get.status_code == 200
    project_patch = client.patch(
        "/api/v1/workspaces/acme/projects/NEW", json={"name": "Updated project"}
    )
    assert project_patch.status_code == 200
    assert project_patch.json()["name"] == "Updated project"


def test_workspace_and_project_lists_have_bounded_queries_and_cursor(
    client, db_session
):
    user, token = _user_session(db_session)
    _login(client, token)
    workspace, roles = _seed_workspace(db_session, "first")
    _add_member(db_session, user, workspace, roles["Owner"])

    first_workspace_list, workspace_count_small = _count_queries(
        lambda: client.get("/api/v1/workspaces")
    )
    assert first_workspace_list.status_code == 200
    for index in range(4):
        extra, extra_roles = _seed_workspace(db_session, f"extra-{index}")
        _add_member(db_session, user, extra, extra_roles["Owner"])
    many_workspace_list, workspace_count_large = _count_queries(
        lambda: client.get("/api/v1/workspaces")
    )
    assert many_workspace_list.status_code == 200
    assert workspace_count_large == workspace_count_small

    _add_project(db_session, workspace, "A01")
    first_project_list, project_count_small = _count_queries(
        lambda: client.get("/api/v1/workspaces/first/projects")
    )
    assert first_project_list.status_code == 200
    for index in range(2, 6):
        _add_project(db_session, workspace, f"A0{index}")
    many_project_list, project_count_large = _count_queries(
        lambda: client.get("/api/v1/workspaces/first/projects")
    )
    assert many_project_list.status_code == 200
    assert project_count_large == project_count_small

    assert (
        client.get("/api/v1/workspaces", params={"cursor": "invalid"}).json()["error"][
            "code"
        ]
        == "BAD_REQUEST"
    )
    assert (
        client.get(
            "/api/v1/workspaces/first/projects", params={"cursor": "invalid"}
        ).json()["error"]["code"]
        == "BAD_REQUEST"
    )

    _, godmode_token = _user_session(db_session, godmode=True)
    _login(client, godmode_token)
    assert {
        item["slug"] for item in client.get("/api/v1/workspaces").json()["items"]
    } == {"first", "extra-0", "extra-1", "extra-2", "extra-3"}
    archived_workspace = db_session.get(Workspace, workspace.id)
    archived_workspace.archived_at = utcnow()
    db_session.commit()
    assert not any(
        item["slug"] == "first"
        for item in client.get("/api/v1/workspaces").json()["items"]
    )
    assert any(
        item["slug"] == "first"
        for item in client.get(
            "/api/v1/workspaces", params={"include_archived": True}
        ).json()["items"]
    )
    archived_project = db_session.scalar(
        select(Project).where(
            Project.workspace_id == workspace.id, Project.key == "A01"
        )
    )
    archived_project.archived_at = utcnow()
    db_session.commit()
    assert not any(
        item["key"] == "A01"
        for item in client.get("/api/v1/workspaces/first/projects").json()["items"]
    )
    archived_project_read = next(
        item
        for item in client.get(
            "/api/v1/workspaces/first/projects", params={"include_archived": True}
        ).json()["items"]
        if item["key"] == "A01"
    )
    assert archived_project_read["can"]["update"] is False


def _parallel_post(token: str, path: str, payload: dict) -> list[tuple[int, dict]]:
    barrier = threading.Barrier(2)

    def request():
        with TestClient(
            app, headers={"Origin": _ORIGIN}, base_url=_BASE_URL
        ) as local_client:
            _login(local_client, token)
            barrier.wait(timeout=10)
            response = local_client.post(path, json=payload)
            return response.status_code, response.json()

    with ThreadPoolExecutor(max_workers=2) as executor:
        return list(executor.map(lambda _: request(), range(2)))


def test_concurrent_duplicate_workspace_slug_and_project_key_are_conflicts(
    db_session,
):
    _, token = _user_session(db_session, godmode=True)
    workspace_results = _parallel_post(
        token,
        "/api/v1/workspaces",
        {"name": "Race", "slug": "race-workspace"},
    )
    assert sorted(status for status, _ in workspace_results) == [201, 409]
    workspace_conflict = next(
        body for status, body in workspace_results if status == 409
    )
    assert workspace_conflict["error"]["code"] == "SLUG_TAKEN"

    project_results = _parallel_post(
        token,
        "/api/v1/workspaces/race-workspace/projects",
        {"key": "RCE", "name": "Race project"},
    )
    assert sorted(status for status, _ in project_results) == [201, 409]
    project_conflict = next(body for status, body in project_results if status == 409)
    assert project_conflict["error"]["code"] == "PROJECT_KEY_TAKEN"


def test_project_create_rechecks_archive_state_after_workspace_lock(db_session):
    _, token = _user_session(db_session, godmode=True)
    workspace = Workspace(name="Race", slug="archive-race")
    db_session.add(workspace)
    db_session.commit()

    lock_attempted = threading.Event()
    allow_lock = threading.Event()
    responses = []

    def pause_before_lock(
        _connection, _cursor, statement, _parameters, _context, _many
    ):
        if "FOR NO KEY UPDATE" in statement.upper():
            lock_attempted.set()
            allow_lock.wait(timeout=10)

    def post_project():
        with TestClient(
            app, headers={"Origin": _ORIGIN}, base_url=_BASE_URL
        ) as local_client:
            _login(local_client, token)
            responses.append(
                local_client.post(
                    "/api/v1/workspaces/archive-race/projects",
                    json={"key": "ARC", "name": "Archive race"},
                )
            )

    event.listen(engine, "before_cursor_execute", pause_before_lock)
    thread = threading.Thread(target=post_project)
    thread.start()
    try:
        assert lock_attempted.wait(timeout=10)
        with SessionLocal() as session:
            archived = session.get(Workspace, workspace.id)
            archived.archived_at = utcnow()
            session.commit()
    finally:
        allow_lock.set()
        thread.join(timeout=10)
        event.remove(engine, "before_cursor_execute", pause_before_lock)

    assert not thread.is_alive()
    assert len(responses) == 1
    assert responses[0].status_code == 409
    assert responses[0].json()["error"]["code"] == "ARCHIVED"
    with SessionLocal() as session:
        assert (
            session.scalar(
                select(Project.id).where(Project.workspace_id == workspace.id)
            )
            is None
        )
        assert (
            session.scalar(
                select(AuditLog.id).where(
                    AuditLog.request_id == responses[0].headers["x-request-id"]
                )
            )
            is None
        )


def test_workspace_and_project_names_reject_controls_but_descriptions_allow_tabs(
    client, db_session
):
    _, token = _user_session(db_session, godmode=True)
    _login(client, token)
    invalid_workspace = client.post(
        "/api/v1/workspaces",
        json={"name": "Bad\nWorkspace", "slug": "bad-workspace"},
    )
    assert invalid_workspace.status_code == 422

    created = client.post(
        "/api/v1/workspaces", json={"name": "Valid", "slug": "valid-space"}
    )
    assert created.status_code == 201
    invalid_project_name = client.post(
        "/api/v1/workspaces/valid-space/projects",
        json={"key": "BAD", "name": "Bad\tProject"},
    )
    assert invalid_project_name.status_code == 422
    invalid_project_description = client.post(
        "/api/v1/workspaces/valid-space/projects",
        json={"key": "BOD", "name": "Okay", "description": "Bad\u0000text"},
    )
    assert invalid_project_description.status_code == 422
    valid_description = client.post(
        "/api/v1/workspaces/valid-space/projects",
        json={"key": "VAL", "name": "Valid", "description": "Line one\n\tLine two"},
    )
    assert valid_description.status_code == 201
    assert valid_description.json()["description"] == "Line one\n\tLine two"
