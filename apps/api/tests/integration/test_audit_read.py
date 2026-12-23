from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import event

from src.core.db import engine
from src.core.security import hash_token
from src.core.time import utcnow
from src.modules.audit.models import AuditLog
from src.modules.identity.models import AppUser, UserSession
from src.modules.workspaces.models import Workspace, WorkspaceMembership


def _session_user(session, *, godmode=False, name="Audit tester"):
    token = uuid4().hex
    now = utcnow()
    user = AppUser(
        email=f"{uuid4().hex}@example.com",
        name=name,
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


def _session_for(session, user):
    token = uuid4().hex
    now = utcnow()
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
    return token


def _world(client: TestClient, session, slug="audit-team"):
    god, token = _session_user(session, godmode=True)
    client.cookies.set("kinet_session", token)
    workspace_response = client.post(
        "/api/v1/workspaces", json={"name": "Audit Team", "slug": slug}
    )
    assert workspace_response.status_code == 201
    workspace = workspace_response.json()
    project_response = client.post(
        f"/api/v1/workspaces/{slug}/projects",
        json={"key": "KIN", "name": "Kinet"},
    )
    assert project_response.status_code == 201
    return god, workspace, project_response.json()


def _role(client, slug, name, grants):
    response = client.post(f"/api/v1/workspaces/{slug}/roles", json={"name": name})
    assert response.status_code == 201
    role_id = response.json()["id"]
    response = client.put(
        f"/api/v1/workspaces/{slug}/roles/{role_id}/grants",
        json={
            "grants": [
                {"resource": resource, "action": action} for resource, action in grants
            ]
        },
    )
    assert response.status_code == 200
    return role_id


def _member(session, workspace_id: UUID, role_id=None, *, name="Audit member"):
    user = AppUser(
        email=f"{uuid4().hex}@example.com",
        name=name,
        status="active",
    )
    session.add(user)
    session.flush()
    session.add(
        WorkspaceMembership(
            user_id=user.id,
            workspace_id=workspace_id,
            role_id=role_id,
        )
    )
    session.commit()
    return user


def _set_workspace_role(client, slug, user_id, role_id):
    response = client.patch(
        f"/api/v1/workspaces/{slug}/members/{user_id}",
        json={"role_id": role_id},
    )
    assert response.status_code == 200


def _set_override(client, slug, project_key, user_id, role_id):
    response = client.put(
        f"/api/v1/workspaces/{slug}/projects/{project_key}/members/{user_id}",
        json={"role_id": role_id},
    )
    assert response.status_code == 200


def _audit(
    session,
    *,
    actor_id=None,
    actor_type="user",
    workspace_id=None,
    project_id=None,
    resource_type="workspace",
    resource_id=None,
    request_id=None,
    occurred_at=None,
    changes=None,
):
    row = AuditLog(
        actor_type=actor_type,
        actor_id=actor_id,
        workspace_id=workspace_id,
        project_id=project_id,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        action="update",
        changes=changes or {},
        request_id=request_id,
        occurred_at=occurred_at or utcnow(),
    )
    session.add(row)
    session.commit()
    return row


def _query_count(call):
    statements = []

    def listener(_connection, _cursor, statement, _parameters, _context, _many):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", listener)
    try:
        response = call()
    finally:
        event.remove(engine, "before_cursor_execute", listener)
    return response, len(statements)


def test_workspace_audit_uses_effective_project_permissions(client, db_session):
    god, workspace, project = _world(client, db_session)
    slug = workspace["slug"]
    other_project = client.post(
        f"/api/v1/workspaces/{slug}/projects",
        json={"key": "OTH", "name": "Other"},
    ).json()
    workspace_auditor = _role(
        client, slug, "Workspace auditor", [("audit_log", "read")]
    )
    override_no_project_read = _role(
        client, slug, "Audit without project read", [("audit_log", "read")]
    )
    override_auditor = _role(
        client,
        slug,
        "Project auditor",
        [("audit_log", "read"), ("project", "read")],
    )

    workspace_user = _member(db_session, workspace["id"])
    override_user = _member(db_session, workspace["id"])
    readable_user = _member(db_session, workspace["id"])
    _set_workspace_role(client, slug, workspace_user.id, workspace_auditor)
    _set_workspace_role(client, slug, readable_user.id, None)
    _set_workspace_role(client, slug, override_user.id, workspace_auditor)
    _set_override(client, slug, "KIN", override_user.id, override_no_project_read)
    _set_override(client, slug, "KIN", readable_user.id, override_auditor)

    workspace_row = _audit(
        db_session, actor_id=god.id, workspace_id=workspace["id"], request_id="scope"
    )
    project_row = _audit(
        db_session,
        actor_id=god.id,
        workspace_id=workspace["id"],
        project_id=project["id"],
        request_id="scope",
    )
    _audit(
        db_session,
        actor_id=god.id,
        workspace_id=workspace["id"],
        project_id=other_project["id"],
        request_id="other-project",
    )

    workspace_user_token = _session_for(db_session, workspace_user)
    client.cookies.set("kinet_session", workspace_user_token)
    response = client.get(
        f"/api/v1/workspaces/{slug}/audit-logs", params={"request_id": "scope"}
    )
    assert response.status_code == 200
    workspace_items = response.json()["items"]
    assert {item["id"] for item in workspace_items} == {str(workspace_row.id)}
    assert {item["request_count"] for item in workspace_items} == {1}
    assert "Other" not in response.json()["names"].values()

    client.cookies.set("kinet_session", _session_for(db_session, override_user))
    response = client.get(
        f"/api/v1/workspaces/{slug}/audit-logs", params={"request_id": "scope"}
    )
    assert response.status_code == 200
    assert {item["id"] for item in response.json()["items"]} == {str(workspace_row.id)}
    assert response.json()["items"][0]["request_count"] == 1

    readable_user_token = _session_for(db_session, readable_user)
    client.cookies.set("kinet_session", readable_user_token)
    # The user has no audit grant at workspace scope, but the project override
    # grants both audit_log:read and project:read for KIN only.
    response = client.get(
        f"/api/v1/workspaces/{slug}/audit-logs", params={"request_id": "scope"}
    )
    assert response.status_code == 200
    readable_items = response.json()["items"]
    assert {item["id"] for item in readable_items} == {str(project_row.id)}
    assert {item["request_count"] for item in readable_items} == {1}

    # A project key the caller cannot read is an empty result, not a 404 oracle.
    response = client.get(
        f"/api/v1/workspaces/{slug}/audit-logs", params={"project": "OTH"}
    )
    assert response.status_code == 200
    assert response.json()["items"] == []


def test_workspace_audit_actors_hide_unreadable_project_actors(client, db_session):
    god, workspace, _ = _world(client, db_session)
    slug = workspace["slug"]
    secret_project = client.post(
        f"/api/v1/workspaces/{slug}/projects",
        json={"key": "SEC", "name": "Secret Project"},
    ).json()
    secret_role = _role(client, slug, "Secret Role", [("project", "read")])
    auditor_role = _role(client, slug, "Workspace auditor", [("audit_log", "read")])
    hidden_actor, _ = _session_user(db_session, name="Hidden Actor")
    auditor = _member(db_session, workspace["id"])
    _set_workspace_role(client, slug, auditor.id, auditor_role)
    hidden_row = _audit(
        db_session,
        actor_id=hidden_actor.id,
        workspace_id=workspace["id"],
        project_id=secret_project["id"],
        resource_type="project_membership",
        resource_id=hidden_actor.id,
        request_id="hidden-project-actor",
        changes={"role_id": {"before": None, "after": secret_role}},
    )
    visible_row = _audit(
        db_session,
        actor_id=god.id,
        workspace_id=workspace["id"],
        request_id="hidden-project-actor",
    )
    client.cookies.set("kinet_session", _session_for(db_session, auditor))

    logs = client.get(f"/api/v1/workspaces/{slug}/audit-logs", params={"limit": 200})
    assert logs.status_code == 200
    log_body = logs.json()
    hidden_group = [
        item
        for item in log_body["items"]
        if item["request_id"] == "hidden-project-actor"
    ]
    assert [item["id"] for item in hidden_group] == [str(visible_row.id)]
    assert hidden_group[0]["request_count"] == 1
    assert secret_project["id"] not in {
        item["project_id"] for item in log_body["items"]
    }
    assert "Secret Project" not in log_body["names"].values()
    assert "Hidden Actor" not in log_body["names"].values()
    assert str(hidden_row.id) not in {item["id"] for item in log_body["items"]}

    actors = client.get(
        f"/api/v1/workspaces/{slug}/audit-actors", params={"limit": 200}
    )
    assert actors.status_code == 200
    assert str(hidden_actor.id) not in {
        item["actor_id"] for item in actors.json()["items"]
    }


def test_audit_filters_request_counts_and_instance_only(client, db_session):
    god, workspace, project = _world(client, db_session)
    slug = workspace["slug"]
    other_project = client.post(
        f"/api/v1/workspaces/{slug}/projects",
        json={"key": "OTH", "name": "Other"},
    ).json()
    start = datetime(2026, 1, 1, tzinfo=UTC)
    project_row = _audit(
        db_session,
        actor_id=god.id,
        workspace_id=workspace["id"],
        project_id=project["id"],
        resource_type="project",
        resource_id=project["id"],
        request_id="group-1",
        occurred_at=start,
    )
    workspace_row = _audit(
        db_session,
        actor_id=god.id,
        workspace_id=workspace["id"],
        request_id="group-1",
        occurred_at=start + timedelta(seconds=1),
    )
    instance_row = _audit(
        db_session,
        actor_type="system",
        resource_type="instance_settings",
        resource_id="1",
        request_id="instance-1",
        occurred_at=start + timedelta(seconds=2),
    )
    instance_without_request = _audit(
        db_session,
        actor_type="system",
        resource_type="instance_settings",
        resource_id="1",
        occurred_at=start + timedelta(seconds=4),
    )
    other_row = _audit(
        db_session,
        actor_id=god.id,
        workspace_id=workspace["id"],
        project_id=other_project["id"],
        resource_type="project",
        resource_id=other_project["id"],
        request_id="other-project",
        occurred_at=start + timedelta(seconds=3),
    )

    response = client.get(
        "/api/v1/audit-logs",
        params={"workspace": slug, "occurred_from": start.isoformat()},
    )
    assert response.status_code == 200
    by_id = {item["id"]: item for item in response.json()["items"]}
    group = by_id[str(workspace_row.id)]
    assert group["request_count"] == 2
    assert by_id[str(project_row.id)]["request_count"] == 2

    cases = (
        (
            {
                "actor_id": str(god.id),
                "workspace": slug,
                "occurred_from": start.isoformat(),
                "occurred_to": (start + timedelta(seconds=3)).isoformat(),
            },
            {str(workspace_row.id), str(project_row.id), str(other_row.id)},
        ),
        (
            {"actor_type": "system"},
            {str(instance_row.id), str(instance_without_request.id)},
        ),
        (
            {
                "resource_type": "project",
                "project": "KIN",
                "workspace": slug,
                "request_id": "group-1",
            },
            {str(project_row.id)},
        ),
        ({"request_id": "group-1", "resource_type": "project"}, {str(project_row.id)}),
        (
            {
                "workspace": slug,
                "occurred_from": start.isoformat(),
                "occurred_to": (start + timedelta(seconds=1)).isoformat(),
            },
            {str(project_row.id), str(workspace_row.id)},
        ),
    )
    for params, expected in cases:
        filtered = client.get("/api/v1/audit-logs", params=params)
        assert filtered.status_code == 200
        assert {item["id"] for item in filtered.json()["items"]} == expected

    actors = client.get("/api/v1/audit-actors", params={"workspace": slug})
    assert actors.status_code == 200
    assert all(item["actor_type"] != "system" for item in actors.json()["items"])

    filtered = client.get(
        "/api/v1/audit-logs",
        params={"workspace": slug, "project": "MISSING"},
    )
    assert filtered.status_code == 200
    assert filtered.json()["items"] == []
    filtered = client.get("/api/v1/audit-logs", params={"instance_only": True})
    assert filtered.status_code == 200
    instance_items = filtered.json()["items"]
    assert {item["id"] for item in instance_items} == {
        str(instance_row.id),
        str(instance_without_request.id),
    }
    assert all(item["request_count"] == 1 for item in instance_items)


def test_audit_cursor_is_stable_and_rejects_malformed_values(client, db_session):
    _, workspace, _ = _world(client, db_session)
    actor, _ = _session_user(db_session, name="Cursor actor")
    start = datetime(2026, 2, 1, tzinfo=UTC)
    rows = [
        _audit(
            db_session,
            actor_id=actor.id,
            workspace_id=workspace["id"],
            request_id=f"cursor-{index}",
            occurred_at=start + timedelta(seconds=index),
        )
        for index in range(3)
    ]

    first = client.get(
        "/api/v1/audit-logs",
        params={"workspace": workspace["slug"], "actor_id": str(actor.id), "limit": 1},
    )
    assert first.status_code == 200
    assert first.json()["items"][0]["id"] == str(rows[2].id)
    cursor = first.json()["next_cursor"]
    assert cursor
    inserted = _audit(
        db_session,
        actor_id=actor.id,
        workspace_id=workspace["id"],
        request_id="inserted-later",
        occurred_at=start + timedelta(seconds=10),
    )

    second = client.get(
        "/api/v1/audit-logs",
        params={
            "workspace": workspace["slug"],
            "actor_id": str(actor.id),
            "limit": 1,
            "cursor": cursor,
        },
    )
    assert second.status_code == 200
    assert second.json()["items"][0]["id"] == str(rows[1].id)
    assert second.json()["items"][0]["id"] != str(inserted.id)

    malformed = client.get("/api/v1/audit-logs", params={"cursor": "not-a-cursor"})
    assert malformed.status_code == 400
    assert malformed.json()["error"]["code"] == "BAD_REQUEST"


def test_names_include_deleted_roles_only_for_page_ids(client, db_session):
    god, workspace, _ = _world(client, db_session)
    slug = workspace["slug"]
    role_id = _role(client, slug, "Former role", [("audit_log", "read")])
    deleted = client.delete(f"/api/v1/workspaces/{slug}/roles/{role_id}")
    assert deleted.status_code == 204
    member = _member(db_session, workspace["id"], name="Retained member")
    row = _audit(
        db_session,
        actor_id=god.id,
        workspace_id=workspace["id"],
        resource_type="workspace_membership",
        resource_id=member.id,
        request_id="deleted-role-reference",
        changes={"role_id": {"before": None, "after": role_id}},
    )

    response = client.get(
        f"/api/v1/workspaces/{slug}/audit-logs",
        params={"resource_type": "workspace_membership", "request_id": row.request_id},
    )
    assert response.status_code == 200
    result = response.json()
    assert [item["id"] for item in result["items"]] == [str(row.id)]
    assert result["names"][role_id] == "Former role"
    assert result["names"][str(member.id)] == "Retained member"
    assert set(result["names"]) <= {
        str(god.id),
        str(workspace["id"]),
        str(member.id),
        role_id,
    }


def test_audit_actors_include_system_and_page_queries_are_batched(client, db_session):
    god, workspace, _ = _world(client, db_session)
    audit_reader = _role(
        client, workspace["slug"], "Audit reader", [("audit_log", "read")]
    )
    member = _member(
        db_session, workspace["id"], role_id=audit_reader, name="Revoked actor"
    )
    db_session.delete(db_session.get(WorkspaceMembership, (member.id, workspace["id"])))
    db_session.commit()
    for index in range(30):
        _audit(
            db_session,
            actor_id=member.id,
            workspace_id=workspace["id"],
            request_id=f"actor-row-{index}",
        )
    _audit(
        db_session,
        actor_type="system",
        workspace_id=workspace["id"],
        request_id="system-row",
    )
    _audit(
        db_session,
        actor_id=god.id,
        resource_type="instance_settings",
        resource_id="1",
        request_id="instance-row",
    )
    caller = _member(db_session, workspace["id"], role_id=audit_reader)
    client.cookies.set("kinet_session", _session_for(db_session, caller))

    actors = client.get(
        f"/api/v1/workspaces/{workspace['slug']}/audit-actors",
        params={"limit": 1},
    )
    assert actors.status_code == 200
    actor_rows = list(actors.json()["items"])
    cursor = actors.json()["next_cursor"]
    assert cursor
    while cursor:
        page = client.get(
            f"/api/v1/workspaces/{workspace['slug']}/audit-actors",
            params={"limit": 1, "cursor": cursor},
        )
        assert page.status_code == 200
        actor_rows.extend(page.json()["items"])
        cursor = page.json()["next_cursor"]
    assert any(
        row["actor_id"] == str(member.id) and row["name"] == "Revoked actor"
        for row in actor_rows
    )
    assert any(
        row["actor_type"] == "system" and row["name"] == "System" for row in actor_rows
    )
    assert len({(row["actor_type"], row["actor_id"]) for row in actor_rows}) == len(
        actor_rows
    )
    malformed = client.get(
        f"/api/v1/workspaces/{workspace['slug']}/audit-actors",
        params={"cursor": "not-a-cursor"},
    )
    assert malformed.status_code == 400
    assert malformed.json()["error"]["code"] == "BAD_REQUEST"

    small, small_count = _query_count(
        lambda: client.get(
            f"/api/v1/workspaces/{workspace['slug']}/audit-logs",
            params={"limit": 1},
        )
    )
    large, large_count = _query_count(
        lambda: client.get(
            f"/api/v1/workspaces/{workspace['slug']}/audit-logs",
            params={"limit": 50},
        )
    )
    assert small.status_code == large.status_code == 200
    assert small_count == large_count


def test_workspace_audit_without_any_visible_scope_is_404_even_when_empty(
    client, db_session
):
    _world(client, db_session)
    bare = Workspace(name="Bare", slug="bare")
    db_session.add(bare)
    db_session.flush()
    bare_user = _member(db_session, bare.id)
    db_session.commit()

    client.cookies.set("kinet_session", _session_for(db_session, bare_user))
    foreign = client.get("/api/v1/workspaces/bare/audit-logs")
    missing = client.get("/api/v1/workspaces/missing/audit-logs")
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json()["error"]["code"] == missing.json()["error"]["code"]
    assert foreign.json()["error"]["params"] == missing.json()["error"]["params"]


def test_an_id_without_a_name_does_not_fail_the_page(client, db_session, caplog):
    god, workspace, _ = _world(client, db_session)
    slug = workspace["slug"]
    missing = str(uuid4())
    row = _audit(
        db_session,
        actor_id=god.id,
        workspace_id=workspace["id"],
        resource_type="workspace",
        resource_id=workspace["id"],
        request_id="orphan-role-id",
        changes={"role_id": {"before": None, "after": missing}},
    )

    with caplog.at_level("WARNING", logger="src.modules.audit.service"):
        response = client.get(
            f"/api/v1/workspaces/{slug}/audit-logs",
            params={"request_id": row.request_id},
        )

    assert response.status_code == 200
    result = response.json()
    assert [item["id"] for item in result["items"]] == [str(row.id)]
    assert missing not in result["names"]
    assert result["names"][str(god.id)] == god.name
    assert any(
        record.getMessage() == "audit page has ids without names"
        and record.context["missing"] == {"role": 1}
        for record in caplog.records
        if hasattr(record, "context")
    )

    orphan_actor = uuid4()
    _audit(
        db_session,
        actor_id=orphan_actor,
        workspace_id=workspace["id"],
        resource_type="workspace",
        resource_id=workspace["id"],
        request_id="orphan-actor",
        changes={},
    )
    actors = client.get(f"/api/v1/workspaces/{slug}/audit-actors")
    assert actors.status_code == 200
    assert str(orphan_actor) in {item["name"] for item in actors.json()["items"]}
