"""Filters and batch `can` computation against the real database."""

from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import event, select

from src.core.db import SessionLocal, engine
from src.core.time import utcnow
from src.modules.access import policy
from src.modules.access.catalog import DEFAULT_ROLE_GRANTS, Grant
from src.modules.access.filters import (
    visible_audit,
    visible_projects,
    visible_workspaces,
)
from src.modules.access.models import Role, RoleGrant
from src.modules.access.service import (
    assignable_roles,
    can_for_members,
    can_for_project_members,
    can_for_projects,
    can_for_roles,
    can_for_workspaces,
    lock_workspace_access,
    workspace_grants,
)
from src.modules.audit.models import AuditLog
from src.modules.identity.models import AppUser
from src.modules.workspaces.models import (
    Project,
    ProjectMembership,
    Workspace,
    WorkspaceMembership,
)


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
    session.flush()
    return role


def _workspace(session, slug: str = "acme") -> tuple[Workspace, dict[str, Role]]:
    workspace = Workspace(name="ACME", slug=slug)
    session.add(workspace)
    session.flush()
    roles = {
        name: _role(session, workspace, name, grants)
        for name, grants in DEFAULT_ROLE_GRANTS.items()
    }
    session.commit()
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


def _actor(user) -> SimpleNamespace:
    return SimpleNamespace(id=user.id, is_godmode=user.is_godmode)


def _visible_workspace_slugs(session, user) -> set[str]:
    return set(
        session.scalars(
            select(Workspace.slug).where(visible_workspaces(_actor(user)))
        ).all()
    )


def _visible_project_keys(session, user, workspace) -> set[str]:
    return set(
        session.scalars(
            select(Project.key).where(visible_projects(_actor(user), workspace.id))
        ).all()
    )


def _visible_audit_ids(session, user, workspace) -> set:
    return set(
        session.scalars(
            select(AuditLog.id).where(visible_audit(_actor(user), workspace.id))
        ).all()
    )


def test_workspace_filter_is_membership_and_godmode(db_session):
    workspace, roles = _workspace(db_session)
    member = _user(db_session)
    outsider = _user(db_session)
    god = _user(db_session, is_godmode=True)
    _member(db_session, member, workspace, roles["Viewer"])

    assert _visible_workspace_slugs(db_session, member) == {"acme"}
    assert _visible_workspace_slugs(db_session, outsider) == set()
    assert _visible_workspace_slugs(db_session, god) == {"acme"}


def test_project_filter_uses_the_effective_role(db_session):
    workspace, roles = _workspace(db_session)
    project = _project(db_session, workspace)
    viewer = _user(db_session)
    empty_role = _user(db_session)
    override_client = _user(db_session)
    hidden_override = _user(db_session)
    _member(db_session, viewer, workspace, roles["Viewer"])
    _member(db_session, empty_role, workspace, None)
    _member(db_session, override_client, workspace, None)
    _override(db_session, override_client, project, roles["External-Client"])
    _member(db_session, hidden_override, workspace, roles["Viewer"])
    no_read = _role(
        db_session, workspace, "No Project Read", [Grant("workspace", "read")]
    )
    _override(db_session, hidden_override, project, no_read)
    db_session.commit()

    assert _visible_project_keys(db_session, viewer, workspace) == {"KIN"}
    assert _visible_project_keys(db_session, empty_role, workspace) == set()
    assert _visible_project_keys(db_session, override_client, workspace) == {"KIN"}
    # An override replaces the workspace role, it does not extend it.
    assert _visible_project_keys(db_session, hidden_override, workspace) == set()


def test_audit_filter_follows_the_scope_rules(db_session):
    workspace, roles = _workspace(db_session)
    project = _project(db_session, workspace)
    owner = _user(db_session)
    viewer = _user(db_session)
    workspace_auditor = _user(db_session)
    override_auditor = _user(db_session)
    _member(db_session, owner, workspace, roles["Owner"])
    _member(db_session, viewer, workspace, roles["Viewer"])
    workspace_audit_only = _role(
        db_session, workspace, "Workspace Auditor", [Grant("audit_log", "read")]
    )
    _member(db_session, workspace_auditor, workspace, workspace_audit_only)
    override_audit_only = _role(
        db_session, workspace, "Override Auditor", [Grant("audit_log", "read")]
    )
    _member(db_session, override_auditor, workspace, roles["Viewer"])
    _override(db_session, override_auditor, project, override_audit_only)
    auditor = _role(
        db_session,
        workspace,
        "Auditor Override",
        [Grant("audit_log", "read"), Grant("project", "read")],
    )
    auditor_user = _user(db_session)
    _member(db_session, auditor_user, workspace, roles["Viewer"])
    _override(db_session, auditor_user, project, auditor)
    db_session.commit()

    workspace_row = AuditLog(
        workspace_id=workspace.id, resource_type="workspace", action="update"
    )
    project_row = AuditLog(
        workspace_id=workspace.id,
        project_id=project.id,
        resource_type="project",
        action="update",
    )
    instance_row = AuditLog(resource_type="instance_settings", action="update")
    db_session.add_all([workspace_row, project_row, instance_row])
    db_session.commit()

    assert _visible_audit_ids(db_session, owner, workspace) == {
        workspace_row.id,
        project_row.id,
    }
    # Instance-level rows have no workspace and are godmode-only.
    assert session_audit_ids(db_session, owner) == set()
    assert _visible_audit_ids(db_session, viewer, workspace) == set()
    assert _visible_audit_ids(db_session, workspace_auditor, workspace) == {
        workspace_row.id
    }
    assert _visible_audit_ids(db_session, override_auditor, workspace) == set()
    # Project audit requires both project:read and audit_log:read.
    assert _visible_audit_ids(db_session, auditor_user, workspace) == {project_row.id}
    workspace_can = can_for_workspaces(
        db_session, _actor(workspace_auditor), [workspace]
    )[workspace.id]
    project_can = can_for_projects(
        db_session, _actor(workspace_auditor), [project], workspace_archived=False
    )[project.id]
    override_workspace_can = can_for_workspaces(
        db_session, _actor(override_auditor), [workspace]
    )[workspace.id]
    override_project_can = can_for_projects(
        db_session, _actor(override_auditor), [project], workspace_archived=False
    )[project.id]

    # Workspace-level audit permission does not imply project visibility.
    assert workspace_can.read_audit is True
    assert project_can.read_audit is False
    # An audit-only project override neither exposes project audit nor workspace audit.
    assert override_workspace_can.read_audit is False
    assert override_project_can.read_audit is False


def test_godmode_sees_every_workspace_and_audit_row(db_session):
    workspace, roles = _workspace(db_session)
    project = _project(db_session, workspace)
    god = _user(db_session, is_godmode=True)
    project_row = AuditLog(
        workspace_id=workspace.id,
        project_id=project.id,
        resource_type="project",
        action="update",
    )
    instance_row = AuditLog(resource_type="instance_settings", action="update")
    db_session.add_all([project_row, instance_row])
    db_session.commit()

    assert _visible_project_keys(db_session, god, workspace) == {"KIN"}
    assert _visible_audit_ids(db_session, god, workspace) == {project_row.id}
    assert session_audit_ids(db_session, god) == {project_row.id, instance_row.id}


def session_audit_ids(session, user) -> set:
    return set(
        session.scalars(select(AuditLog.id).where(visible_audit(_actor(user)))).all()
    )


def test_can_for_workspaces_returns_every_workspace_in_one_call(db_session):
    workspace, roles = _workspace(db_session)
    owner = _user(db_session)
    _member(db_session, owner, workspace, roles["Owner"])

    can = can_for_workspaces(db_session, _actor(owner), [workspace])[workspace.id]

    assert can.read is True
    assert can.update is True
    assert can.create_project is True
    assert can.read_members is True
    assert can.update_member is True
    assert can.delete_member is True
    assert can.read_roles is True
    assert can.read_audit is True
    assert can.manage_roles is False


def test_can_for_workspaces_masks_writes_when_archived_but_not_revoking(db_session):
    workspace, roles = _workspace(db_session)
    owner = _user(db_session)
    _member(db_session, owner, workspace, roles["Owner"])
    workspace.archived_at = workspace.updated_at
    db_session.add(workspace)
    db_session.commit()

    can = can_for_workspaces(db_session, _actor(owner), [workspace])[workspace.id]

    assert can.update is False
    assert can.create_project is False
    assert can.update_member is False
    assert can.delete_member is True
    assert can.read is True


def test_can_for_workspaces_sees_audit_through_a_project_override(db_session):
    workspace, roles = _workspace(db_session)
    project = _project(db_session, workspace)
    user = _user(db_session)
    _member(db_session, user, workspace, roles["Viewer"])
    _override(db_session, user, project, roles["Owner"])

    can = can_for_workspaces(db_session, _actor(user), [workspace])[workspace.id]

    assert can.read_audit is True
    # An override never opens workspace-level rights (spec project 4.2).
    assert can.delete_member is False


def test_lock_workspace_access_refreshes_permissions_and_archive_state(db_session):
    workspace, roles = _workspace(db_session)
    user = _user(db_session)
    _member(db_session, user, workspace, roles["Owner"])
    initial_grants = workspace_grants(db_session, user.id, [workspace.id])[workspace.id]
    assert policy.is_allowed(initial_grants, "workspace", "update")

    with SessionLocal() as concurrent_session:
        concurrent_workspace = concurrent_session.get(Workspace, workspace.id)
        concurrent_role = concurrent_session.get(Role, roles["Owner"].id)
        update_grant = concurrent_session.get(
            RoleGrant, (concurrent_role.id, "workspace", "update")
        )
        concurrent_session.delete(update_grant)
        concurrent_workspace.archived_at = utcnow()
        concurrent_session.commit()

    refreshed_workspace, refreshed_grants = lock_workspace_access(
        db_session, workspace.id, _actor(user)
    )

    assert refreshed_workspace.archived_at is not None
    assert policy.is_allowed(refreshed_grants, "workspace", "update") is False


def test_can_for_projects_uses_the_override_role(db_session):
    workspace, roles = _workspace(db_session)
    project = _project(db_session, workspace)
    user = _user(db_session)
    _member(db_session, user, workspace, roles["Owner"])
    _override(db_session, user, project, roles["External-Client"])

    can = can_for_projects(
        db_session, _actor(user), [project], workspace_archived=False
    )[project.id]

    assert can.update is False
    assert can.archive is False
    assert can.read_members is False
    assert can.update_members is False
    assert can.read_audit is False


def test_can_for_projects_hides_writes_when_the_workspace_is_archived(db_session):
    workspace, roles = _workspace(db_session)
    project = _project(db_session, workspace)
    owner = _user(db_session)
    _member(db_session, owner, workspace, roles["Owner"])

    can = can_for_projects(
        db_session, _actor(owner), [project], workspace_archived=True
    )[project.id]

    assert can.update is False
    assert can.update_members is False
    assert can.read_members is True


def test_can_for_members_does_not_query_per_row(db_session):
    workspace, roles = _workspace(db_session)
    owner = _user(db_session)
    _member(db_session, owner, workspace, roles["Owner"])

    def add_member() -> SimpleNamespace:
        user = _user(db_session)
        _member(db_session, user, workspace, roles["Viewer"])
        return SimpleNamespace(user_id=user.id, status="active")

    one = [add_member()]
    five = [add_member() for _ in range(5)]

    def count(call) -> int:
        statements: list[str] = []

        def listener(*args):
            statements.append(args[2])

        event.listen(engine, "before_cursor_execute", listener)
        try:
            call()
        finally:
            event.remove(engine, "before_cursor_execute", listener)
        return len(statements)

    small = count(lambda: can_for_members(db_session, _actor(owner), workspace, one))
    large = count(lambda: can_for_members(db_session, _actor(owner), workspace, five))

    assert small == large


def test_can_for_members_returns_one_entry_per_member_without_extra_queries(
    db_session,
):
    workspace, roles = _workspace(db_session)
    owner = _user(db_session)
    member = _user(db_session)
    other_owner = _user(db_session)
    _member(db_session, owner, workspace, roles["Owner"])
    _member(db_session, member, workspace, roles["Member"])
    _member(db_session, other_owner, workspace, roles["Owner"])

    members = [
        SimpleNamespace(user_id=owner.id, status="active"),
        SimpleNamespace(user_id=member.id, status="invited"),
        SimpleNamespace(user_id=other_owner.id, status="active"),
    ]
    can = can_for_members(db_session, _actor(owner), workspace, members)

    assert can[member.id].update is True
    assert can[member.id].delete is True
    assert can[member.id].resend_invite is True
    assert can[other_owner.id].update is False
    assert can[other_owner.id].delete is False
    assert can[owner.id].update is False  # self


def test_can_for_project_members_marks_delete_only_when_an_override_exists(
    db_session,
):
    workspace, roles = _workspace(db_session)
    project = _project(db_session, workspace)
    owner = _user(db_session)
    with_override = _user(db_session)
    without_override = _user(db_session)
    _member(db_session, owner, workspace, roles["Owner"])
    _member(db_session, with_override, workspace, roles["Viewer"])
    _member(db_session, without_override, workspace, roles["Member"])
    _override(db_session, with_override, project, roles["Member"])
    db_session.commit()

    members = [
        SimpleNamespace(user_id=with_override.id, status="active"),
        SimpleNamespace(user_id=without_override.id, status="active"),
    ]
    can = can_for_project_members(
        db_session,
        _actor(owner),
        project,
        members,
        workspace_archived=False,
    )

    assert can[with_override.id].update is True
    assert can[with_override.id].delete is True
    assert can[without_override.id].update is True
    assert can[without_override.id].delete is False


def test_assignable_roles_excludes_member_admins_and_roles_above_the_actor(
    db_session,
):
    workspace, roles = _workspace(db_session)
    owner = _user(db_session)
    viewer = _user(db_session)
    _member(db_session, owner, workspace, roles["Owner"])
    _member(db_session, viewer, workspace, roles["Viewer"])

    names = {
        role.name for role in assignable_roles(db_session, _actor(owner), workspace)
    }

    assert names == {"Member", "Viewer", "External-Client"}
    # A Viewer has neither member:create nor member:update.
    assert assignable_roles(db_session, _actor(viewer), workspace) == []


def test_assignable_roles_at_project_scope_use_the_override(db_session):
    workspace, roles = _workspace(db_session)
    project = _project(db_session, workspace)
    user = _user(db_session)
    _member(db_session, user, workspace, roles["Viewer"])
    _override(db_session, user, project, roles["Owner"])

    names = {
        role.name
        for role in assignable_roles(
            db_session, _actor(user), workspace, project=project
        )
    }

    assert names == {"Member", "Viewer", "External-Client"}


def test_can_for_project_members_uses_the_override_not_the_workspace_role(
    db_session,
):
    """The effective role decides, even when the workspace role is higher."""
    workspace, roles = _workspace(db_session)
    project = _project(db_session, workspace)
    actor = _user(db_session)
    target = _user(db_session)
    _member(db_session, actor, workspace, roles["Owner"])
    _member(db_session, target, workspace, roles["Owner"])
    _override(db_session, target, project, roles["Viewer"])

    can = can_for_project_members(
        db_session,
        _actor(actor),
        project,
        [SimpleNamespace(user_id=target.id, status="active")],
        workspace_archived=False,
    )[target.id]

    # The override is Viewer; the workspace role is the member-admin Owner.
    assert can.update is True


def test_can_for_members_ignores_roles_and_overrides_from_another_workspace(
    db_session,
):
    first, first_roles = _workspace(db_session, "acme")
    second, second_roles = _workspace(db_session, "other")
    other_project = _project(db_session, second, "OTH")
    actor = _user(db_session)
    target = _user(db_session)
    _member(db_session, actor, first, first_roles["Owner"])
    _member(db_session, target, first, first_roles["Member"])
    _member(db_session, target, second, second_roles["Owner"])
    _override(db_session, target, other_project, second_roles["Owner"])

    can = can_for_members(
        db_session,
        _actor(actor),
        first,
        [SimpleNamespace(user_id=target.id, status="active")],
    )[target.id]

    assert can.update is True
    assert can.delete is True


def test_audit_through_project_ignores_another_users_override(db_session):
    workspace, roles = _workspace(db_session)
    project = _project(db_session, workspace)
    viewer = _user(db_session)
    other = _user(db_session)
    _member(db_session, viewer, workspace, roles["Viewer"])
    _member(db_session, other, workspace, roles["Viewer"])
    _override(db_session, other, project, roles["Owner"])

    can = can_for_workspaces(db_session, _actor(viewer), [workspace])[workspace.id]

    assert can.read_audit is False


def test_audit_filter_keeps_workspace_rows_when_the_override_hides_the_project(
    db_session,
):
    workspace, roles = _workspace(db_session)
    project = _project(db_session, workspace)
    owner = _user(db_session)
    _member(db_session, owner, workspace, roles["Owner"])
    _override(db_session, owner, project, roles["Viewer"])
    workspace_row = AuditLog(
        workspace_id=workspace.id, resource_type="workspace", action="update"
    )
    project_row = AuditLog(
        workspace_id=workspace.id,
        project_id=project.id,
        resource_type="project",
        action="update",
    )
    db_session.add_all([workspace_row, project_row])
    db_session.commit()

    assert _visible_audit_ids(db_session, owner, workspace) == {workspace_row.id}


def test_project_filter_does_not_mix_workspaces(db_session):
    first, first_roles = _workspace(db_session, "acme")
    second, second_roles = _workspace(db_session, "other")
    _project(db_session, first, "KIN")
    _project(db_session, second, "OTH")
    user = _user(db_session)
    _member(db_session, user, first, first_roles["Owner"])
    _member(db_session, user, second, second_roles["Owner"])

    assert _visible_project_keys(db_session, user, first) == {"KIN"}


def test_can_with_an_override_above_the_workspace_role(db_session):
    workspace, roles = _workspace(db_session)
    project = _project(db_session, workspace)
    actor = _user(db_session)
    target = _user(db_session)
    _member(db_session, actor, workspace, roles["Owner"])
    _member(db_session, target, workspace, roles["Member"])
    _override(db_session, target, project, roles["Owner"])

    member = can_for_members(
        db_session,
        _actor(actor),
        workspace,
        [SimpleNamespace(user_id=target.id, status="active")],
    )[target.id]
    override = can_for_project_members(
        db_session,
        _actor(actor),
        project,
        [SimpleNamespace(user_id=target.id, status="active")],
        workspace_archived=False,
    )[target.id]

    assert member.update is True
    assert member.delete is False
    assert override.update is False
    assert override.delete is False


def test_can_for_a_viewer_never_includes_member_writes(db_session):
    workspace, roles = _workspace(db_session)
    project = _project(db_session, workspace)
    viewer = _user(db_session)
    target = _user(db_session)
    _member(db_session, viewer, workspace, roles["Viewer"])
    _member(db_session, target, workspace, roles["Member"])
    _override(db_session, target, project, roles["Viewer"])

    member = can_for_members(
        db_session,
        _actor(viewer),
        workspace,
        [SimpleNamespace(user_id=target.id, status="active")],
    )[target.id]
    override = can_for_project_members(
        db_session,
        _actor(viewer),
        project,
        [SimpleNamespace(user_id=target.id, status="active")],
        workspace_archived=False,
    )[target.id]

    assert member.update is False
    assert member.delete is False
    assert override.update is False
    assert override.delete is False


def test_filters_join_a_query_that_already_has_membership_tables(db_session):
    """F7: correlated EXISTS must not be auto-correlated to the outer join."""
    workspace, roles = _workspace(db_session)
    project = _project(db_session, workspace)
    user = _user(db_session)
    _member(db_session, user, workspace, roles["Viewer"])
    _override(db_session, user, project, roles["Viewer"])
    actor = _actor(user)

    project_keys = db_session.execute(
        select(Project.key)
        .join(ProjectMembership, ProjectMembership.project_id == Project.id)
        .where(visible_projects(actor, workspace.id))
    ).all()
    workspace_slugs = db_session.execute(
        select(Workspace.slug)
        .join(
            WorkspaceMembership,
            WorkspaceMembership.workspace_id == Workspace.id,
        )
        .where(visible_workspaces(actor))
    ).all()

    assert project_keys == [("KIN",)]
    assert workspace_slugs == [("acme",)]


def test_role_can_follows_godmode_and_archive(db_session):
    workspace, _ = _workspace(db_session)
    god = _user(db_session, is_godmode=True)
    regular = _user(db_session)

    assert can_for_roles(_actor(god), workspace).update is True
    assert can_for_roles(_actor(regular), workspace).update is False

    workspace.archived_at = utcnow()
    db_session.add(workspace)
    db_session.commit()

    assert can_for_roles(_actor(god), workspace).update is False
