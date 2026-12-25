import pytest
from sqlalchemy import func, select

from src.core.config import settings
from src.core.db import SessionLocal
from src.infra.db.seed_demo import DEMO_PASSWORD, main
from src.modules.access.models import Role, RoleGrant
from src.modules.audit.models import AuditLog
from src.modules.identity.models import AppUser, LoginThrottle, UserSession
from src.modules.work_items.models import State, WorkItem, WorkItemLabel, WorkItemLink
from src.modules.workspaces.models import (
    Invitation,
    Project,
    ProjectMembership,
    Workspace,
    WorkspaceMembership,
)


def _row_counts() -> tuple[int, ...]:
    models = (
        AppUser,
        UserSession,
        LoginThrottle,
        Workspace,
        Project,
        Role,
        RoleGrant,
        WorkspaceMembership,
        ProjectMembership,
        Invitation,
        AuditLog,
        WorkItem,
        WorkItemLabel,
        WorkItemLink,
    )
    with SessionLocal() as session:
        return tuple(
            session.scalar(select(func.count()).select_from(model)) for model in models
        )


def test_seed_demo_is_idempotent_and_creates_login_ready_workspace_data(
    client, monkeypatch, capsys
):
    monkeypatch.setattr(settings, "public_url", "http://localhost:3101")
    monkeypatch.setattr(settings, "cookie_secure", False)

    main()
    first_counts = _row_counts()
    main()
    output = capsys.readouterr().out

    assert _row_counts() == first_counts
    assert "demo data already present" in output
    assert DEMO_PASSWORD in output

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@kinet.local", "password": DEMO_PASSWORD},
    )
    assert login.status_code == 200

    members = client.get("/api/v1/workspaces/acme/members")
    assert members.status_code == 200
    assert len(members.json()["items"]) == 19
    assert {member["email"] for member in members.json()["items"]} == {
        "owner@kinet.local",
        "member@kinet.local",
        "viewer@kinet.local",
        "client@kinet.local",
        "lead@kinet.local",
        "invited@kinet.local",
        "disabled@kinet.local",
        *(f"user{number:02}@kinet.local" for number in range(1, 13)),
    }
    _assert_work_item_rules()


@pytest.mark.parametrize(
    ("public_url", "cookie_secure"),
    (("https://kinet.local", False), ("http://localhost:3101", True)),
)
def test_seed_demo_refuses_secure_environments(monkeypatch, public_url, cookie_secure):
    monkeypatch.setattr(settings, "public_url", public_url)
    monkeypatch.setattr(settings, "cookie_secure", cookie_secure)

    with pytest.raises(SystemExit, match="Refusing to seed demo data"):
        main()


def _assert_work_item_rules() -> None:
    """The demo items follow the work item rules: numbers run without a gap
    (deleted items keep theirs), two levels at most, completed_at follows the
    state, and due is never before start."""
    with SessionLocal() as session:
        states = {state.id: state for state in session.scalars(select(State))}
        for key, live in (("WEB", 9), ("LOAD", 500)):
            project = session.scalar(select(Project).where(Project.key == key))
            items = session.scalars(
                select(WorkItem).where(WorkItem.project_id == project.id)
            ).all()
            assert sorted(item.number for item in items) == list(
                range(1, len(items) + 1)
            )
            assert sum(item.deleted_at is None for item in items) == live
            by_id = {item.id: item for item in items}
            for item in items:
                if item.parent_id is not None:
                    assert by_id[item.parent_id].parent_id is None
                completed = states[item.state_id].category == "completed"
                assert (item.completed_at is not None) == completed, item.number
                if item.start_date is not None and item.due_date is not None:
                    assert item.due_date >= item.start_date, item.number
        assert session.scalar(
            select(func.count())
            .select_from(WorkItem)
            .join(AppUser, AppUser.id == WorkItem.assignee_id)
            .where(AppUser.status == "disabled")
        ), "no item is assigned to a disabled user"
        assert session.scalar(select(func.count()).select_from(WorkItemLink)) == 2
        assert session.scalar(select(func.count()).select_from(WorkItemLabel)) == 5 + 50
