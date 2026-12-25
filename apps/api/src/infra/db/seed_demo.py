from datetime import date

from sqlalchemy import select

from src.core.config import settings
from src.core.context import (
    Actor,
    RequestContext,
    new_request_id,
    reset_request_context,
    set_request_context,
)
from src.core.db import SessionLocal
from src.core.logging import configure_logging
from src.core.security import hash_password
from src.infra.db.seed import seed as seed_base_data
from src.modules.access import service as access
from src.modules.audit import service as audit
from src.modules.identity.models import AppUser
from src.modules.work_items.service import seed_project_states
from src.modules.workspaces.models import (
    Invitation,
    Project,
    ProjectMembership,
    Workspace,
    WorkspaceMembership,
)

DEMO_PASSWORD = "demo-password-1"
GODMODE_EMAIL = "god@kinet.local"


def main() -> None:
    if settings.public_url.lower().startswith("https://") or settings.cookie_secure:
        raise SystemExit(
            "Refusing to seed demo data when PUBLIC_URL uses HTTPS or COOKIE_SECURE is true."
        )

    account_specs = [
        ("owner", "Workspace Owner", "active"),
        ("member", "Workspace Member", "active"),
        ("viewer", "Workspace Viewer", "active"),
        ("client", "External Client", "active"),
        ("lead", "Project Lead", "active"),
        ("invited", "Invited Member", "invited"),
        ("disabled", "Disabled Member", "disabled"),
        *[
            (f"user{number:02}", f"Demo User {number:02}", "active")
            for number in range(1, 13)
        ],
    ]

    with SessionLocal() as session:
        if session.scalar(select(AppUser.id).where(AppUser.email == GODMODE_EMAIL)):
            print("demo data already present")
            return

    seed_base_data()

    with SessionLocal() as session:
        godmode = AppUser(
            email=GODMODE_EMAIL,
            name="Godmode Demo",
            password_hash=hash_password(DEMO_PASSWORD),
            is_godmode=True,
            status="active",
        )
        session.add(godmode)
        session.flush()

        context_token = set_request_context(
            RequestContext(
                request_id=new_request_id(),
                actor=Actor(actor_type="user", actor_id=godmode.id),
            )
        )
        try:
            users = {"god": godmode}
            for prefix, name, status in account_specs:
                user = AppUser(
                    email=f"{prefix}@kinet.local",
                    name=name,
                    password_hash=(
                        None if status == "invited" else hash_password(DEMO_PASSWORD)
                    ),
                    status=status,
                )
                session.add(user)
                users[prefix] = user
            session.flush()

            workspaces = {}
            roles_by_workspace = {}
            for name, slug in (("Acme Studio", "acme"), ("Beta Lab", "beta")):
                workspace = Workspace(name=name, slug=slug)
                session.add(workspace)
                session.flush()
                audit.record(
                    session,
                    "workspace",
                    workspace.id,
                    "create",
                    None,
                    {"name": workspace.name, "slug": workspace.slug},
                    workspace_id=workspace.id,
                )
                workspaces[slug] = workspace
                roles_by_workspace[slug] = {
                    role.name: role
                    for role in access.seed_workspace_roles(session, workspace.id)
                }

            project_specs = (
                (
                    "acme",
                    "WEB",
                    "Customer Portal",
                    "Redesign the customer-facing portal.",
                    date(2026, 1, 12),
                    date(2026, 6, 30),
                ),
                (
                    "acme",
                    "APP",
                    "Mobile App",
                    "Deliver the first mobile application release.",
                    date(2026, 2, 9),
                    date(2026, 8, 28),
                ),
                (
                    "acme",
                    "OPS",
                    "Operations",
                    "Improve deployment and operational readiness.",
                    date(2026, 3, 16),
                    date(2026, 10, 23),
                ),
                (
                    "beta",
                    "CORE",
                    "Core Platform",
                    "Build the shared platform foundation.",
                    date(2026, 4, 6),
                    date(2026, 11, 20),
                ),
            )
            projects = {}
            for slug, key, name, description, start_date, target_date in project_specs:
                project = Project(
                    workspace_id=workspaces[slug].id,
                    key=key,
                    name=name,
                    description=description,
                    start_date=start_date,
                    target_date=target_date,
                )
                session.add(project)
                session.flush()
                audit.record(
                    session,
                    "project",
                    project.id,
                    "create",
                    None,
                    {
                        "key": project.key,
                        "name": project.name,
                        "description": project.description,
                        "start_date": project.start_date.isoformat(),
                        "target_date": project.target_date.isoformat(),
                    },
                    workspace_id=workspaces[slug].id,
                    project_id=project.id,
                )
                seed_project_states(session, project)
                projects[(slug, key)] = project

            acme_roles = roles_by_workspace["acme"]
            for prefix, seed_role in (
                ("owner", "Owner"),
                ("member", "Member"),
                ("viewer", "Viewer"),
                ("lead", "Viewer"),
                ("invited", "Member"),
                ("disabled", "Viewer"),
                *[(f"user{number:02}", "Member") for number in range(1, 13)],
            ):
                session.add(
                    WorkspaceMembership(
                        user_id=users[prefix].id,
                        workspace_id=workspaces["acme"].id,
                        role_id=acme_roles[seed_role].id,
                    )
                )
            session.add(
                WorkspaceMembership(
                    user_id=users["client"].id,
                    workspace_id=workspaces["acme"].id,
                )
            )
            session.add(
                WorkspaceMembership(
                    user_id=users["owner"].id,
                    workspace_id=workspaces["beta"].id,
                    role_id=roles_by_workspace["beta"]["Member"].id,
                )
            )
            session.flush()
            session.add_all(
                [
                    ProjectMembership(
                        user_id=users["client"].id,
                        project_id=projects[("acme", "WEB")].id,
                        workspace_id=workspaces["acme"].id,
                        role_id=acme_roles["External-Client"].id,
                    ),
                    ProjectMembership(
                        user_id=users["lead"].id,
                        project_id=projects[("acme", "APP")].id,
                        workspace_id=workspaces["acme"].id,
                        role_id=acme_roles["Member"].id,
                    ),
                    Invitation(
                        user_id=users["invited"].id,
                        workspace_id=workspaces["acme"].id,
                        invited_by_id=users["owner"].id,
                    ),
                ]
            )
            session.commit()
        finally:
            reset_request_context(context_token)

    print(f"Demo password: {DEMO_PASSWORD}")
    print("Demo users:")
    print(f"- {GODMODE_EMAIL}")
    for prefix, _, _ in account_specs:
        email = f"{prefix}@kinet.local"
        suffix = " (invited; no password set)" if prefix == "invited" else ""
        print(f"- {email}{suffix}")


if __name__ == "__main__":
    configure_logging(settings.log_level)
    main()
