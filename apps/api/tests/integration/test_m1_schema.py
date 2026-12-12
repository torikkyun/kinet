from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from src.core.db import SessionLocal
from src.core.security import generate_token, hash_token
from src.modules.access.models import PermissionCatalog, Role, RoleGrant
from src.modules.identity.models import AppUser, UserSession
from src.modules.workspaces.models import (
    Invitation,
    Project,
    ProjectMembership,
    Workspace,
    WorkspaceMembership,
)


def _user(email: str = "owner@example.com", name: str = "Owner") -> AppUser:
    return AppUser(email=email, name=name)


def _workspace(slug: str = "acme", name: str = "ACME") -> Workspace:
    return Workspace(slug=slug, name=name)


def _project(workspace: Workspace, key: str = "KIN") -> Project:
    return Project(workspace_id=workspace.id, key=key, name="Kinet")


def _role(workspace: Workspace, name: str = "Owner") -> Role:
    return Role(workspace_id=workspace.id, name=name)


def _seed_workspace(session, *, slug: str = "acme") -> tuple[AppUser, Workspace, Role]:
    user = _user()
    workspace = _workspace(slug)
    session.add_all([user, workspace])
    session.flush()
    role = _role(workspace)
    session.add(role)
    session.commit()
    return user, workspace, role


def test_override_requires_a_workspace_membership():
    with SessionLocal() as session:
        user, workspace, role = _seed_workspace(session)
        project = _project(workspace)
        session.add(project)
        session.commit()

        session.add(
            ProjectMembership(
                user_id=user.id,
                project_id=project.id,
                workspace_id=workspace.id,
                role_id=role.id,
            )
        )
        with pytest.raises(IntegrityError):
            session.flush()


def test_membership_rejects_a_role_from_another_workspace():
    with SessionLocal() as session:
        user = _user()
        first = _workspace("acme")
        second = _workspace("other")
        session.add_all([user, first, second])
        session.flush()
        foreign_role = _role(second)
        session.add(foreign_role)
        session.commit()

        session.add(
            WorkspaceMembership(
                user_id=user.id,
                workspace_id=first.id,
                role_id=foreign_role.id,
            )
        )
        with pytest.raises(IntegrityError):
            session.flush()


def test_override_rejects_a_role_from_another_workspace():
    with SessionLocal() as session:
        user = _user()
        first = _workspace("acme")
        second = _workspace("other")
        session.add_all([user, first, second])
        session.flush()
        home_role = _role(first)
        foreign_role = _role(second)
        session.add_all([home_role, foreign_role])
        session.commit()
        project = _project(first)
        session.add(project)
        session.add(
            WorkspaceMembership(
                user_id=user.id, workspace_id=first.id, role_id=home_role.id
            )
        )
        session.commit()

        session.add(
            ProjectMembership(
                user_id=user.id,
                project_id=project.id,
                workspace_id=first.id,
                role_id=foreign_role.id,
            )
        )
        with pytest.raises(IntegrityError):
            session.flush()


def test_email_is_unique_and_lowercase():
    with SessionLocal() as session:
        session.add(_user("person@example.com"))
        session.commit()

        session.add(_user("person@example.com"))
        with pytest.raises(IntegrityError):
            session.flush()

        session.rollback()
        # Uppercase input is rejected by the lowercase CHECK rather than stored.
        session.add(_user("PERSON@example.com"))
        with pytest.raises(IntegrityError):
            session.flush()


def test_role_name_is_unique_case_insensitively_within_a_workspace():
    with SessionLocal() as session:
        workspace = _workspace()
        session.add(workspace)
        session.flush()
        session.add(_role(workspace, "Owner"))
        session.commit()

        session.add(_role(workspace, "owner"))
        with pytest.raises(IntegrityError):
            session.flush()


def test_assigned_role_cannot_be_deleted():
    with SessionLocal() as session:
        user, workspace, role = _seed_workspace(session)
        session.add(
            WorkspaceMembership(
                user_id=user.id, workspace_id=workspace.id, role_id=role.id
            )
        )
        session.commit()

        session.delete(role)
        with pytest.raises(IntegrityError):
            session.flush()


def test_token_hash_lookup_is_a_unique_query():
    token = generate_token()
    with SessionLocal() as session:
        user = _user()
        session.add(user)
        session.flush()
        session.add(
            UserSession(
                user_id=user.id,
                token_hash=hash_token(token),
                expires_at=datetime.now(UTC) + timedelta(days=7),
            )
        )
        session.commit()

    with SessionLocal() as session:
        found = session.scalars(
            select(UserSession).where(UserSession.token_hash == hash_token(token))
        ).one()
        assert found.user_id is not None


def test_duplicate_token_hash_is_rejected():
    token = generate_token()
    with SessionLocal() as session:
        user = _user()
        session.add(user)
        session.flush()
        session.commit()

        for _ in range(2):
            session.add(
                UserSession(
                    user_id=user.id,
                    token_hash=hash_token(token),
                    expires_at=datetime.now(UTC) + timedelta(days=7),
                )
            )
        with pytest.raises(IntegrityError):
            session.flush()


def test_kinet_app_cannot_delete_durable_entities(owner_engine, app_engine):
    with owner_engine.connect() as connection:
        allowed = {
            table: connection.execute(
                text("SELECT has_table_privilege('kinet_app', :table, 'DELETE')"),
                {"table": table},
            ).scalar_one()
            for table in ("app_user", "workspace", "project")
        }
    assert allowed == {"app_user": False, "workspace": False, "project": False}

    with app_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO app_user (id, email, name, kind, is_godmode, status,"
                " locale, created_at, updated_at) VALUES"
                " (gen_random_uuid(), 'durable@example.com', 'Durable', 'human',"
                " false, 'active', 'vi', now(), now())"
            )
        )
    with pytest.raises(DBAPIError):
        with app_engine.begin() as connection:
            connection.execute(
                text("DELETE FROM app_user WHERE email = 'durable@example.com'")
            )


def test_catalog_accepts_a_new_resource_with_scope_and_field_groups():
    """M1: grant constraints must not hard-code resource names (spec 4.1)."""
    with SessionLocal() as session:
        session.add(
            PermissionCatalog(
                resource="agent",
                action="update",
                scopes=["all", "own"],
                has_field_groups=True,
            )
        )
        user = _user()
        workspace = _workspace()
        session.add_all([user, workspace])
        session.flush()
        role = _role(workspace)
        session.add(role)
        session.flush()

        session.add(
            RoleGrant(
                role_id=role.id,
                resource="agent",
                action="update",
                scope="own",
                field_groups=["content"],
            )
        )
        session.flush()
        session.rollback()


def test_singleton_tables_have_no_sequence_and_accept_explicit_id(
    owner_engine, app_engine
):
    """M2: id is always 1; a generated sequence would need privileges app lacks."""
    with owner_engine.connect() as connection:
        sequences = connection.execute(
            text(
                "SELECT count(*) FROM pg_class WHERE relkind = 'S' AND relname IN"
                " ('instance_settings_id_seq', 'smtp_settings_id_seq')"
            )
        ).scalar_one()
    assert sequences == 0

    with app_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO smtp_settings (id, host, port, from_address, from_name,"
                " use_tls, updated_at) VALUES"
                " (1, 'smtp.example.com', 587, 'from@example.com', 'Kinet', true, now())"
            )
        )
    with app_engine.connect() as connection:
        assert (
            connection.execute(text("SELECT count(*) FROM smtp_settings")).scalar_one()
            == 1
        )


def test_revoking_membership_cascades_invitation_in_the_same_workspace():
    """K12: the invitation FK is what makes revoking a membership cancel its link."""
    with SessionLocal() as session:
        user = _user()
        first = _workspace("acme")
        second = _workspace("other")
        session.add_all([user, first, second])
        session.flush()
        first_role = _role(first)
        second_role = _role(second, "Member")
        session.add_all([first_role, second_role])
        session.flush()
        session.add_all(
            [
                WorkspaceMembership(
                    user_id=user.id, workspace_id=first.id, role_id=first_role.id
                ),
                WorkspaceMembership(
                    user_id=user.id, workspace_id=second.id, role_id=second_role.id
                ),
            ]
        )
        session.flush()
        session.add_all(
            [
                Invitation(
                    user_id=user.id,
                    workspace_id=first.id,
                    invited_by_id=user.id,
                ),
                Invitation(
                    user_id=user.id,
                    workspace_id=second.id,
                    invited_by_id=user.id,
                ),
            ]
        )
        session.commit()

    with SessionLocal() as session:
        membership = session.get(WorkspaceMembership, (user.id, first.id))
        session.delete(membership)
        session.commit()

    with SessionLocal() as session:
        remaining = session.scalars(select(Invitation)).all()
    assert [(row.user_id, row.workspace_id) for row in remaining] == [
        (user.id, second.id)
    ]
