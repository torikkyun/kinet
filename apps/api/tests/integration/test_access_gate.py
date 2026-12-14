"""The real route gates: 401 -> 404 -> 403 -> 409, K5 and leak equality."""

from datetime import date, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select

from src.core.security import generate_token, hash_token
from src.core.time import utcnow
from src.modules.access import policy
from src.modules.access.catalog import DEFAULT_ROLE_GRANTS, Grant
from src.modules.access.deps import SESSION_COOKIE
from src.modules.access.models import Role, RoleGrant
from src.modules.access.service import (
    can_for_members,
    can_for_project_members,
    can_for_projects,
    can_for_roles,
    can_for_workspaces,
    project_grants,
    workspace_grants,
)
from src.modules.audit.models import AuditLog
from src.modules.identity.models import AppUser, UserSession
from src.modules.workspaces.models import (
    Project,
    ProjectMembership,
    Workspace,
    WorkspaceMembership,
)
from src.modules.workspaces.schemas import ProjectUpdate
from src.modules.workspaces.service import update_project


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
    assert unarchive.status_code == 501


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

    assert response.status_code == 501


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
    assert revoke.status_code == 501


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
    assert (
        client.post("/api/v1/workspaces/acme/roles", json={"name": "New"}).status_code
        == 501
    )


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
        assert response.status_code == 501, response.json()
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
                roles = can_for_roles(actor, world.workspace)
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
                _gate(
                    client.get("/api/v1/workspaces/acme/members"),
                    can.read_members,
                )
                _gate(
                    client.post(
                        "/api/v1/workspaces/acme/members",
                        json={"email": "new@example.com"},
                    ),
                    can.create_member,
                )
                _gate(
                    client.patch(
                        f"/api/v1/workspaces/acme/members/{target.user_id}",
                        json={"role_id": None},
                    ),
                    member.update,
                )
                _gate(
                    client.delete(f"/api/v1/workspaces/acme/members/{target.user_id}"),
                    member.delete,
                )
                _gate(client.get("/api/v1/workspaces/acme/roles"), can.read_roles)
                _gate(
                    client.post("/api/v1/workspaces/acme/roles", json={"name": "New"}),
                    roles.update,
                )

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
                _gate(
                    client.get("/api/v1/workspaces/acme/projects/KIN/members"),
                    can.read_members,
                )
                _gate(
                    client.put(
                        "/api/v1/workspaces/acme/projects/KIN/members/"
                        f"{with_override.id}",
                        json={"role_id": str(world.roles["Viewer"].id)},
                    ),
                    can.update_members,
                )
                _gate(
                    client.delete(
                        "/api/v1/workspaces/acme/projects/KIN/members/"
                        f"{with_override.id}"
                    ),
                    override_can.delete,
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
