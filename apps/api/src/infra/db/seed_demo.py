from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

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
from src.modules.work_items.models import (
    Label,
    State,
    WorkItem,
    WorkItemLabel,
    WorkItemLink,
)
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
# Every work item in the demo was stamped with this time when it completed.
_DONE_AT = datetime(2026, 3, 20, 9, 0, tzinfo=UTC)
_PRIORITIES = ("none", "low", "medium", "high", "urgent")
_CYCLE = ("Backlog", "Todo", "In Progress", "In Review", "Done", "Canceled")


def _states(session: Session, project: Project) -> dict[str, State]:
    return {
        state.name: state
        for state in session.scalars(
            select(State).where(State.project_id == project.id)
        )
    }


def _item(
    session: Session,
    project: Project,
    states: dict[str, State],
    number: int,
    state_name: str,
    creator: AppUser,
    title: str,
    **fields,
) -> WorkItem:
    """One item with the rules the service keeps: completed_at follows the state,
    and the caller passes a parent only when it is a top-level item."""
    state = states[state_name]
    row = WorkItem(
        project_id=project.id,
        number=number,
        title=title,
        state_id=state.id,
        created_by_id=creator.id,
        completed_at=_DONE_AT if state.category == "completed" else None,
        **fields,
    )
    session.add(row)
    session.flush()
    return row


def _seed_web_items(session: Session, project: Project, users: dict) -> None:
    """A little of everything in one project: levels, dates, labels, links, a
    deleted item, and an assignee who is disabled."""
    states = _states(session, project)
    bug = Label(project_id=project.id, name="Bug", color="red")
    feature = Label(project_id=project.id, name="Feature", color="blue")
    session.add_all([bug, feature])
    session.flush()
    owner, member, lead, disabled = (
        users[key] for key in ("owner", "member", "lead", "disabled")
    )
    plan = _item(
        session,
        project,
        states,
        1,
        "Done",
        owner,
        "Plan the redesign",
        assignee_id=member.id,
        priority="high",
        start_date=date(2026, 1, 12),
        due_date=date(2026, 2, 1),
        estimate=Decimal("5.00"),
    )
    epic = _item(
        session,
        project,
        states,
        2,
        "In Progress",
        owner,
        "Checkout flow",
        assignee_id=lead.id,
        priority="high",
    )
    cart = _item(
        session,
        project,
        states,
        3,
        "In Progress",
        member,
        "Cart page",
        assignee_id=member.id,
        parent_id=epic.id,
        start_date=date(2026, 3, 1),
        due_date=date(2026, 4, 30),
    )
    payment = _item(
        session,
        project,
        states,
        4,
        "Todo",
        owner,
        "Payment form",
        parent_id=epic.id,
        priority="medium",
    )
    login = _item(
        session,
        project,
        states,
        5,
        "Todo",
        member,
        "Fix login timeout",
        assignee_id=disabled.id,
        priority="urgent",
    )
    _item(session, project, states, 6, "Backlog", owner, "Write release notes")
    audit = _item(
        session,
        project,
        states,
        7,
        "In Review",
        lead,
        "Accessibility audit",
        assignee_id=lead.id,
        priority="low",
    )
    _item(session, project, states, 8, "Canceled", owner, "Old spike")
    _item(
        session,
        project,
        states,
        9,
        "Todo",
        owner,
        "Removed duplicate",
        deleted_at=_DONE_AT,
        deletion_id=uuid4(),
    )
    _item(
        session,
        project,
        states,
        10,
        "Done",
        owner,
        "Ship checkout v1",
        assignee_id=member.id,
        parent_id=epic.id,
        priority="high",
    )
    session.add_all(
        [
            WorkItemLabel(
                work_item_id=epic.id, label_id=feature.id, project_id=project.id
            ),
            WorkItemLabel(
                work_item_id=cart.id, label_id=feature.id, project_id=project.id
            ),
            WorkItemLabel(
                work_item_id=payment.id, label_id=feature.id, project_id=project.id
            ),
            WorkItemLabel(
                work_item_id=login.id, label_id=bug.id, project_id=project.id
            ),
            WorkItemLabel(
                work_item_id=audit.id, label_id=bug.id, project_id=project.id
            ),
        ]
    )
    session.add(
        WorkItemLink(
            project_id=project.id,
            source_id=plan.id,
            target_id=epic.id,
            type="blocks",
        )
    )
    # `relates` is stored once, with the smaller id as source.
    low, high = sorted((payment.id, audit.id))
    session.add(
        WorkItemLink(
            project_id=project.id, source_id=low, target_id=high, type="relates"
        )
    )
    session.flush()


def _seed_load_items(session: Session, project: Project, users: dict) -> None:
    """500 live items for list measurements. Every fourth item is a child of the
    item before it, numbers run 1 to 500 without a gap."""
    states = _states(session, project)
    owner = users["owner"]
    labels = [
        Label(project_id=project.id, name=name, color=color)
        for name, color in (("Bug", "red"), ("Feature", "blue"), ("Ops", "green"))
    ]
    session.add_all(labels)
    session.flush()
    assignees = [
        users[key]
        for key in ("member", "lead", "viewer", *(f"user{n:02}" for n in range(1, 13)))
    ]
    previous = None
    for number in range(1, 501):
        start = date(2026, 1, 1) + timedelta(days=number)
        row = _item(
            session,
            project,
            states,
            number,
            _CYCLE[number % len(_CYCLE)],
            owner,
            f"Load item {number}",
            parent_id=previous.id if number % 4 == 0 else None,
            priority=_PRIORITIES[number % len(_PRIORITIES)],
            assignee_id=None
            if number % 7 == 0
            else assignees[number % len(assignees)].id,
            start_date=start,
            due_date=start + timedelta(days=number % 40),
            estimate=Decimal(number % 13) if number % 3 == 0 else None,
        )
        if number % 10 == 0:
            session.add(
                WorkItemLabel(
                    work_item_id=row.id, label_id=labels[0].id, project_id=project.id
                )
            )
        previous = row
    session.flush()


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
                    "acme",
                    "LOAD",
                    "Load test",
                    "Five hundred items, for list measurements.",
                    date(2026, 5, 1),
                    date(2026, 12, 1),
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
            _seed_web_items(session, projects[("acme", "WEB")], users)
            _seed_load_items(session, projects[("acme", "LOAD")], users)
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
