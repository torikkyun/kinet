import pytest
from sqlalchemy import func, select

from src.core.config import settings
from src.core.db import SessionLocal
from src.infra.db.seed_demo import DEMO_PASSWORD, main
from src.modules.access.models import Role, RoleGrant
from src.modules.audit.models import AuditLog
from src.modules.identity.models import AppUser, LoginThrottle, UserSession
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


@pytest.mark.parametrize(
    ("public_url", "cookie_secure"),
    (("https://kinet.local", False), ("http://localhost:3101", True)),
)
def test_seed_demo_refuses_secure_environments(monkeypatch, public_url, cookie_secure):
    monkeypatch.setattr(settings, "public_url", public_url)
    monkeypatch.setattr(settings, "cookie_secure", cookie_secure)

    with pytest.raises(SystemExit, match="Refusing to seed demo data"):
        main()
