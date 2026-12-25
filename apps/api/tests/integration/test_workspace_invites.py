import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import event, select

from src.core.config import settings
from src.core.db import SessionLocal, engine
from src.core.security import hash_token
from src.core.time import utcnow
from src.main import app
from src.modules.access import service as access_service
from src.modules.access.models import Role, RoleGrant
from src.modules.audit.models import AuditLog
from src.modules.identity.models import AppUser, UserSession
from src.modules.instance import email as smtp_email
from src.modules.instance.models import InstanceSettings, SmtpSettings
from src.modules.outbox.models import Outbox
from src.modules.workspaces import email as invite_email
from src.modules.workspaces.models import (
    Invitation,
    Project,
    ProjectMembership,
    Workspace,
    WorkspaceMembership,
)
from src.worker import process_once
from tests.invitations import backdate_invitation
from tests.mailpit import MAILPIT_HOST


def _setup(client, *, smtp=True):
    with SessionLocal() as session:
        token = uuid4().hex
        user = AppUser(
            email="owner@example.com", name="Owner", status="active", is_godmode=True
        )
        workspace = Workspace(name="Example", slug="example")
        session.add_all([user, workspace])
        session.flush()
        session.add(
            UserSession(
                user_id=user.id,
                token_hash=hash_token(token),
                expires_at=utcnow() + timedelta(days=1),
            )
        )
        if smtp:
            session.add(
                SmtpSettings(
                    host=MAILPIT_HOST,
                    port=1025,
                    from_address="sender@example.com",
                    from_name="Sender",
                    use_tls=False,
                )
            )
        session.commit()
        workspace_id = workspace.id
    client.cookies.set("kinet_session", token)
    return token, workspace_id


def test_resend_is_refused_within_a_minute_of_the_last_send(client, monkeypatch):
    _, workspace_id = _setup(client)
    sent = []
    monkeypatch.setattr(
        invite_email,
        "send_email",
        lambda *args, **kwargs: sent.append(args),
    )
    created = client.post(
        "/api/v1/workspaces/example/members",
        json={"email": "wait@example.com", "locale": "en"},
    )
    assert created.status_code == 201, created.text
    user_id = UUID(created.json()["user_id"])
    with SessionLocal() as session:
        assert process_once(session) == 1
    assert len(sent) == 1
    token = sent[0][4]["activation_url"].split("#token=", 1)[1]
    url = f"/api/v1/workspaces/example/members/{user_id}/resend-invite"

    with SessionLocal() as session:
        before = session.get(Invitation, (user_id, workspace_id))
        old_id, old_hash = before.id, before.token_hash
        jobs = len(session.scalars(select(Outbox)).all())
        audits = len(
            session.scalars(
                select(AuditLog).where(AuditLog.action == "invite_resend")
            ).all()
        )
    early = client.post(url)
    assert early.status_code == 429, early.text
    assert early.json()["error"]["code"] == "RESEND_TOO_SOON"
    with SessionLocal() as session:
        after = session.get(Invitation, (user_id, workspace_id))
        assert after.id == old_id
        # The link already sent still works: its hash is still the stored one.
        assert after.token_hash == old_hash == hash_token(token)
        assert len(session.scalars(select(Outbox)).all()) == jobs
        assert (
            len(
                session.scalars(
                    select(AuditLog).where(AuditLog.action == "invite_resend")
                ).all()
            )
            == audits
        )

    backdate_invitation(user_id, workspace_id, seconds=61)
    assert client.post(url).status_code == 202

    backdate_invitation(user_id, workspace_id, seconds=61)
    barrier = threading.Barrier(2)

    def resend():
        with TestClient(
            app,
            base_url="https://testserver",
            headers={"Origin": "http://localhost:3101"},
        ) as other:
            other.cookies.set("kinet_session", client.cookies["kinet_session"])
            barrier.wait(timeout=10)
            return other.post(url).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(lambda _: resend(), range(2)))
    assert sorted(statuses) == [202, 429]


def test_invite_resend_and_worker_states(client, monkeypatch):
    _, workspace_id = _setup(client)
    sent = []
    monkeypatch.setattr(
        invite_email,
        "send_email",
        lambda *args, **kwargs: sent.append(args),
    )
    response = client.post(
        "/api/v1/workspaces/example/members",
        json={"email": "NEW@example.com", "locale": "en"},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    user_id = UUID(data["user_id"])
    assert data["name"] == ""
    assert data["invite"]["status"] == "sending"
    assert data["can"]["resend_invite"]
    with SessionLocal() as session:
        invitation = session.get(Invitation, (user_id, workspace_id))
        old_id = invitation.id
        job = session.scalar(select(Outbox).where(Outbox.kind == "invite"))
        assert job.payload == {"user_id": str(user_id), "invitation_id": str(old_id)}
        audit = session.scalars(
            select(AuditLog).where(
                AuditLog.request_id == response.headers["x-request-id"]
            )
        ).all()
        assert {(row.resource_type, row.action) for row in audit} == {
            ("user", "create"),
            ("workspace_membership", "invite"),
        }
        assert (
            next(row for row in audit if row.resource_type == "user").workspace_id
            is None
        )
    with SessionLocal() as session:
        assert process_once(session) == 1
    assert len(sent) == 1
    assert sent[0][1:4] == ("invite", "en", "new@example.com")
    assert "/activate#token=" in sent[0][4]["activation_url"]
    with SessionLocal() as session:
        invitation = session.get(Invitation, (user_id, workspace_id))
        first_hash = invitation.token_hash
        assert first_hash
        timezone = ZoneInfo(session.get(InstanceSettings, 1).timezone)
        assert sent[0][4]["expires_at"] == invitation.expires_at.astimezone(
            timezone
        ).strftime("%Y-%m-%d %H:%M %Z")
        payload = {"user_id": str(user_id), "invitation_id": str(old_id)}
        invite_email.handle_invite(session, payload)
        session.commit()
        assert invitation.token_hash != first_hash
    assert (
        client.get("/api/v1/workspaces/example/members").json()["items"][0]["invite"][
            "status"
        ]
        == "sent"
    )
    backdate_invitation(user_id, workspace_id, seconds=61)
    resend = client.post(f"/api/v1/workspaces/example/members/{user_id}/resend-invite")
    assert resend.status_code == 202
    assert resend.json()["invite"]["status"] == "sending"
    with SessionLocal() as session:
        audit = session.scalars(
            select(AuditLog).where(
                AuditLog.request_id == resend.headers["x-request-id"]
            )
        ).all()
        assert [(row.resource_type, row.action) for row in audit] == [
            ("workspace_membership", "invite_resend")
        ]
        invitation = session.get(Invitation, (user_id, workspace_id))
        assert invitation.id != old_id and invitation.token_hash is None
        invite_email.handle_invite(session, payload)
        session.commit()
    assert len(sent) == 2
    with SessionLocal() as session:
        assert process_once(session) == 1
        assert session.get(Invitation, (user_id, workspace_id)).token_hash
    assert len(sent) == 3


def test_worker_sets_invitation_expiry_seven_days_after_sending(client, monkeypatch):
    _, workspace_id = _setup(client)
    sent_at = utcnow()
    monkeypatch.setattr(invite_email, "utcnow", lambda: sent_at)
    monkeypatch.setattr(invite_email, "send_email", lambda *args, **kwargs: None)
    response = client.post(
        "/api/v1/workspaces/example/members",
        json={"email": "new@example.com"},
    )
    assert response.status_code == 201
    user_id = UUID(response.json()["user_id"])

    with SessionLocal() as session:
        assert process_once(session) == 1

    with SessionLocal() as session:
        invitation = session.get(Invitation, (user_id, workspace_id))
        assert invitation.expires_at - sent_at == timedelta(days=7)


def test_resend_invite_requires_member_read_before_member_lookup(client, clean_mailpit):
    _, workspace_id = _setup(client)
    with SessionLocal() as session:
        actor = AppUser(email="inviter@example.com", name="Inviter", status="active")
        role = Role(workspace_id=workspace_id, name="Inviter")
        active = AppUser(email="private-active@example.com", name="Active")
        invited = AppUser(
            email="private-invited@example.com", name="Invited", status="invited"
        )
        session.add_all([actor, role, active, invited])
        session.flush()
        session.add_all(
            [
                RoleGrant(role_id=role.id, resource="workspace", action="read"),
                RoleGrant(role_id=role.id, resource="member", action="create"),
                WorkspaceMembership(
                    user_id=actor.id, workspace_id=workspace_id, role_id=role.id
                ),
                WorkspaceMembership(user_id=active.id, workspace_id=workspace_id),
                WorkspaceMembership(user_id=invited.id, workspace_id=workspace_id),
            ]
        )
        actor_token = uuid4().hex
        session.add(
            UserSession(
                user_id=actor.id,
                token_hash=hash_token(actor_token),
                expires_at=utcnow() + timedelta(days=1),
            )
        )
        session.commit()
        member_ids = {"random": uuid4(), "active": active.id, "invited": invited.id}

    client.cookies.set("kinet_session", actor_token)
    responses = {
        label: client.post(
            f"/api/v1/workspaces/example/members/{user_id}/resend-invite"
        )
        for label, user_id in member_ids.items()
    }
    assert {response.status_code for response in responses.values()} == {404}
    bodies = []
    for response in responses.values():
        body = response.json()
        body["error"].pop("request_id", None)
        bodies.append(body)
    assert bodies[0] == bodies[1] == bodies[2]
    with SessionLocal() as session:
        assert session.scalars(select(Outbox)).all() == []
    with urllib.request.urlopen(
        f"http://{MAILPIT_HOST}:8025/api/v1/messages", timeout=5
    ) as response:
        assert json.load(response)["messages"] == []


def test_invite_existing_user_and_smtp_requirement(client):
    _setup(client, smtp=False)
    with SessionLocal() as session:
        session.add_all(
            [
                AppUser(email="active@example.com", name="Active", status="active"),
                AppUser(
                    email="disabled@example.com", name="Disabled", status="disabled"
                ),
                AppUser(email="invited@example.com", name="Invited", status="invited"),
            ]
        )
        session.commit()
    for email in ("active@example.com", "disabled@example.com"):
        response = client.post(
            "/api/v1/workspaces/example/members", json={"email": email}
        )
        assert response.status_code == 201
        assert response.json()["invite"] is None
        member_id = response.json()["user_id"]
        resend = client.post(
            f"/api/v1/workspaces/example/members/{member_id}/resend-invite"
        )
        assert (
            resend.status_code == 409 and resend.json()["error"]["code"] == "CONFLICT"
        )
        again = client.post("/api/v1/workspaces/example/members", json={"email": email})
        assert (
            again.status_code == 409
            and again.json()["error"]["code"] == "ALREADY_MEMBER"
        )
    for email in ("invited@example.com", "new@example.com"):
        response = client.post(
            "/api/v1/workspaces/example/members", json={"email": email}
        )
        assert (
            response.status_code == 409
            and response.json()["error"]["code"] == "SMTP_NOT_CONFIGURED"
        )


def test_concurrent_invites_same_email(client):
    token, _ = _setup(client)
    for index in range(20):
        barrier = threading.Barrier(2)

        def invite():
            with TestClient(
                app,
                base_url="https://testserver",
                headers={"Origin": "http://localhost:3101"},
            ) as other:
                other.cookies.set("kinet_session", token)
                barrier.wait(timeout=10)
                response = other.post(
                    "/api/v1/workspaces/example/members",
                    json={"email": f"race-{index}@example.com"},
                )
                return response.status_code, response.json()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: invite(), range(2)))
        assert sorted(status for status, _ in results) == [201, 409]
        assert next(body for status, body in results if status == 409)["error"][
            "code"
        ] in ("ALREADY_MEMBER", "EMAIL_TAKEN")


def test_inviting_member_and_member_inviting_others_do_not_deadlock(
    client, monkeypatch
):
    god_token, workspace_id = _setup(client)
    with SessionLocal() as session:
        role = Role(workspace_id=workspace_id, name="Inviter")
        member = AppUser(email="member@example.com", name="Member", status="active")
        session.add_all([role, member])
        session.flush()
        session.add_all(
            [
                RoleGrant(role_id=role.id, resource="workspace", action="read"),
                RoleGrant(role_id=role.id, resource="member", action="create"),
                RoleGrant(role_id=role.id, resource="member", action="read"),
                WorkspaceMembership(
                    user_id=member.id, workspace_id=workspace_id, role_id=role.id
                ),
            ]
        )
        member_token = uuid4().hex
        session.add(
            UserSession(
                user_id=member.id,
                token_hash=hash_token(member_token),
                expires_at=utcnow() + timedelta(days=1),
            )
        )
        session.commit()

    user_locked = threading.Event()
    continue_godmode = threading.Event()
    original_lookup = access_service.workspace_by_slug

    def pause_after_user_lock(session, slug):
        if not user_locked.is_set():
            user_locked.set()
            assert continue_godmode.wait(timeout=10)
        return original_lookup(session, slug)

    monkeypatch.setattr(access_service, "workspace_by_slug", pause_after_user_lock)
    results = {}

    def send_invite(label, token, email):
        with TestClient(
            app,
            base_url="https://testserver",
            headers={"Origin": "http://localhost:3101"},
        ) as concurrent_client:
            concurrent_client.cookies.set("kinet_session", token)
            response = concurrent_client.post(
                "/api/v1/workspaces/example/members", json={"email": email}
            )
            results[label] = response.status_code

    godmode_invite = threading.Thread(
        target=send_invite, args=("godmode", god_token, "member@example.com")
    )
    member_invite = threading.Thread(
        target=send_invite, args=("member", member_token, "new@example.com")
    )
    godmode_invite.start()
    assert user_locked.wait(timeout=10)
    member_invite.start()
    member_invite.join(timeout=2)
    continue_godmode.set()
    godmode_invite.join(timeout=30)
    member_invite.join(timeout=30)

    assert not godmode_invite.is_alive()
    assert not member_invite.is_alive()
    assert sorted(results.values()) == [201, 409], results


def test_invite_authorization_escalation_and_privacy(client):
    god_token, workspace_id = _setup(client)
    with SessionLocal() as session:
        actor = AppUser(email="actor@example.com", name="Actor", status="active")
        role = Role(workspace_id=workspace_id, name="Inviter")
        higher = Role(workspace_id=workspace_id, name="Privileged")
        other_workspace = Workspace(name="Other", slug="other")
        project = Project(workspace_id=workspace_id, key="ONE", name="One")
        session.add_all([actor, role, higher, other_workspace, project])
        session.flush()
        foreign = Role(workspace_id=other_workspace.id, name="Foreign")
        session.add(foreign)
        session.add_all(
            [
                RoleGrant(role_id=role.id, resource="member", action="create"),
                RoleGrant(role_id=role.id, resource="member", action="read"),
                RoleGrant(role_id=role.id, resource="project", action="read"),
                RoleGrant(role_id=higher.id, resource="workspace", action="update"),
                WorkspaceMembership(
                    user_id=actor.id, workspace_id=workspace_id, role_id=role.id
                ),
            ]
        )
        token = uuid4().hex
        session.add(
            UserSession(
                user_id=actor.id,
                token_hash=hash_token(token),
                expires_at=utcnow() + timedelta(days=1),
            )
        )
        session.commit()
        higher_id, foreign_id, project_id = higher.id, foreign.id, project.id
        actor_id, role_id = actor.id, role.id
    client.cookies.set("kinet_session", token)
    base = "/api/v1/workspaces/example/members"
    response = client.post(
        base, json={"email": "target@example.com", "role_id": str(higher_id)}
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ESCALATION_FORBIDDEN"
    response = client.post(
        base, json={"email": "target@example.com", "role_id": str(foreign_id)}
    )
    assert response.status_code == 404
    response = client.post(
        base,
        json={
            "email": "target@example.com",
            "overrides": [{"project_key": "ONE", "role_id": str(higher_id)}],
        },
    )
    assert response.status_code == 403
    with SessionLocal() as session:
        session.add(RoleGrant(role_id=role_id, resource="member", action="update"))
        session.commit()
    response = client.post(
        base,
        json={
            "email": "target@example.com",
            "overrides": [{"project_key": "ONE", "role_id": str(higher_id)}],
        },
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ESCALATION_FORBIDDEN"
    with SessionLocal() as session:
        restricted = Role(workspace_id=workspace_id, name="Restricted")
        session.add(restricted)
        session.flush()
        session.add(RoleGrant(role_id=restricted.id, resource="project", action="read"))
        session.add(
            ProjectMembership(
                user_id=actor_id,
                workspace_id=workspace_id,
                project_id=project_id,
                role_id=restricted.id,
            )
        )
        session.commit()
    response = client.post(
        base,
        json={
            "email": "target@example.com",
            "overrides": [{"project_key": "ONE", "role_id": str(higher_id)}],
        },
    )
    assert response.status_code == 404

    client.cookies.set("kinet_session", god_token)
    target = client.post(base, json={"email": "target@example.com"})
    assert target.status_code == 201
    target_id = target.json()["user_id"]
    with SessionLocal() as session:
        actor = session.get(AppUser, actor_id)
        session.delete(session.get(WorkspaceMembership, (actor.id, workspace_id)))
        session.commit()
    client.cookies.set("kinet_session", token)
    for suffix, payload in (
        ("", {"email": "another@example.com"}),
        (f"/{target_id}/resend-invite", None),
    ):
        real = client.post(base + suffix, json=payload)
        missing = client.post(
            "/api/v1/workspaces/missing/members" + suffix, json=payload
        )
        assert real.status_code == missing.status_code == 404
        assert (
            real.json()["error"]["code"]
            == missing.json()["error"]["code"]
            == "NOT_FOUND"
        )


def test_worker_ignores_invalidated_invites_and_reports_failure(client, monkeypatch):
    _, workspace_id = _setup(client)
    sent = []
    monkeypatch.setattr(
        invite_email,
        "send_email",
        lambda *args, **kwargs: sent.append(args),
    )
    for state in ("used", "active", "revoked"):
        response = client.post(
            "/api/v1/workspaces/example/members", json={"email": f"{state}@example.com"}
        )
        user_id = UUID(response.json()["user_id"])
        with SessionLocal() as session:
            if state == "used":
                session.get(Invitation, (user_id, workspace_id)).used_at = utcnow()
            elif state == "active":
                session.get(AppUser, user_id).status = "active"
            else:
                session.delete(
                    session.get(WorkspaceMembership, (user_id, workspace_id))
                )
            session.commit()
        with SessionLocal() as session:
            assert process_once(session) == 1
    assert not sent
    response = client.post(
        "/api/v1/workspaces/example/members", json={"email": "fail@example.com"}
    )
    user_id = UUID(response.json()["user_id"])
    with SessionLocal() as session:
        job = session.scalars(select(Outbox).where(Outbox.status == "pending")).one()
        job.status = "failed"
        session.commit()
    items = client.get("/api/v1/workspaces/example/members").json()["items"]
    assert (
        next(item for item in items if item["user_id"] == str(user_id))["invite"][
            "status"
        ]
        == "failed"
    )


def test_existing_invited_user_gets_another_workspace_invitation(client):
    token, workspace_id = _setup(client)
    with SessionLocal() as session:
        user = AppUser(email="pending@example.com", name="Pending", status="invited")
        other = Workspace(name="Other", slug="other")
        actor_id = session.scalar(
            select(AppUser.id).where(AppUser.is_godmode.is_(True))
        )
        session.add_all([user, other])
        session.flush()
        session.add(WorkspaceMembership(user_id=user.id, workspace_id=other.id))
        session.flush()
        previous = Invitation(
            user_id=user.id,
            workspace_id=other.id,
            invited_by_id=actor_id,
            token_hash="old-hash",
            expires_at=utcnow() + timedelta(days=1),
        )
        session.add(previous)
        session.commit()
        user_id, other_id = user.id, other.id
    client.cookies.set("kinet_session", token)
    response = client.post(
        "/api/v1/workspaces/example/members", json={"email": "pending@example.com"}
    )
    assert response.status_code == 201
    assert UUID(response.json()["user_id"]) == user_id
    assert response.json()["invite"]["status"] == "sending"
    with SessionLocal() as session:
        assert session.get(Invitation, (user_id, other_id)).token_hash == "old-hash"
        assert session.get(Invitation, (user_id, workspace_id)) is not None


def test_invite_list_query_count_and_permission_filter(client):
    god_token, workspace_id = _setup(client)

    def count_list():
        statements = []

        def capture(conn, cursor, statement, params, context, many):
            statements.append(statement)

        event.listen(engine, "before_cursor_execute", capture)
        try:
            response = client.get("/api/v1/workspaces/example/members")
        finally:
            event.remove(engine, "before_cursor_execute", capture)
        assert response.status_code == 200
        return response.json()["items"], len(statements)

    client.post("/api/v1/workspaces/example/members", json={"email": "one@example.com"})
    _, small = count_list()
    for index in range(10):
        response = client.post(
            "/api/v1/workspaces/example/members",
            json={"email": f"more-{index}@example.com"},
        )
        assert response.status_code == 201
    items, large = count_list()
    assert len(items) == 11 and small == large
    assert all(item["invite"]["status"] == "sending" for item in items)
    with SessionLocal() as session:
        viewer = AppUser(email="viewer@example.com", name="Viewer", status="active")
        role = Role(workspace_id=workspace_id, name="Reader")
        session.add_all([viewer, role])
        session.flush()
        session.add(RoleGrant(role_id=role.id, resource="member", action="read"))
        session.add(
            WorkspaceMembership(
                user_id=viewer.id, workspace_id=workspace_id, role_id=role.id
            )
        )
        token = uuid4().hex
        session.add(
            UserSession(
                user_id=viewer.id,
                token_hash=hash_token(token),
                expires_at=utcnow() + timedelta(days=1),
            )
        )
        session.commit()
    client.cookies.set("kinet_session", token)
    items, _ = count_list()
    assert all(
        item["invite"] is None and not item["can"]["resend_invite"] for item in items
    )
    client.cookies.set("kinet_session", god_token)
    user_id = next(item["user_id"] for item in items if item["status"] == "invited")
    response = client.patch(
        f"/api/v1/workspaces/example/members/{user_id}", json={"role_id": None}
    )
    assert response.status_code == 200
    assert response.json()["invite"]["status"] == "sending"


def test_invite_failure_rolls_back_token_and_reports_retry(client, monkeypatch):
    _, workspace_id = _setup(client)
    response = client.post(
        "/api/v1/workspaces/example/members", json={"email": "retry@example.com"}
    )
    user_id = UUID(response.json()["user_id"])

    leaked_tokens = []

    def fail(smtp, recipient, subject, body):
        token = re.search(r"#token=([A-Za-z0-9_-]+)", body).group(1)
        leaked_tokens.append(token)
        raise RuntimeError(f"SMTP error: {token}")

    monkeypatch.setattr(smtp_email, "send_smtp", fail)
    with SessionLocal() as session:
        assert process_once(session) == 1
        invitation = session.get(Invitation, (user_id, workspace_id))
        job = session.scalar(select(Outbox).where(Outbox.kind == "invite"))
        assert invitation.token_hash is None and invitation.expires_at is None
        assert job.status == "pending" and job.attempts == 1
        assert leaked_tokens[0] not in job.last_error
        assert "[redacted]" in job.last_error
        job.attempts = 9
        job.next_attempt_at = utcnow()
        session.commit()
    assert (
        client.get("/api/v1/workspaces/example/members").json()["items"][0]["invite"][
            "status"
        ]
        == "sending"
    )
    with SessionLocal() as session:
        assert process_once(session) == 1
    invite = client.get("/api/v1/workspaces/example/members").json()["items"][0][
        "invite"
    ]
    assert invite["status"] == "failed" and "error" not in invite


def test_real_worker_sends_invites_in_both_locales(client, clean_mailpit):
    _, workspace_id = _setup(client)
    recipients = ("invite-vi@example.com", "invite-en@example.com")
    user_ids = {}
    for locale, recipient in zip(("vi", "en"), recipients, strict=True):
        response = client.post(
            "/api/v1/workspaces/example/members",
            json={"email": recipient, "locale": locale},
        )
        assert response.status_code == 201
        user_ids[recipient] = response.json()["user_id"]
    worker = subprocess.Popen(
        [sys.executable, "-m", "src.worker"],
        cwd=Path(__file__).resolve().parents[2],
        env=os.environ.copy(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    details = {}
    try:
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            assert worker.poll() is None
            with urllib.request.urlopen(
                f"http://{MAILPIT_HOST}:8025/api/v1/messages", timeout=5
            ) as response:
                messages = json.load(response)["messages"]
            for message in messages:
                for recipient in recipients:
                    if recipient in json.dumps(message):
                        with urllib.request.urlopen(
                            f"http://{MAILPIT_HOST}:8025/api/v1/message/{message['ID']}",
                            timeout=5,
                        ) as response:
                            details[recipient] = json.load(response)
            if len(details) == 2:
                break
            time.sleep(0.25)
        assert len(details) == 2
    finally:
        worker.terminate()
        try:
            worker.wait(timeout=5)
        except subprocess.TimeoutExpired:
            worker.kill()
            worker.wait(timeout=5)
    for recipient, detail in details.items():
        body = detail.get("HTML", "") + detail.get("Text", "")
        locale = "vi" if recipient == recipients[0] else "en"
        subject = (
            "Mời bạn tham gia Example"
            if locale == "vi"
            else "You are invited to Example"
        )
        assert detail["Subject"] == subject
        assert "Owner" in body
        assert "Example" in body
        link_text = "Kích hoạt tài khoản" if locale == "vi" else "Activate your account"
        assert link_text in body
        match = re.search(
            rf"{re.escape(settings.public_url)}/activate#token=([A-Za-z0-9_-]+)",
            body,
        )
        assert match
        with SessionLocal() as session:
            user = session.scalar(select(AppUser).where(AppUser.email == recipient))
            invitation = session.get(Invitation, (user.id, workspace_id))
            assert invitation.token_hash == hash_token(match.group(1))
        activated = client.post(
            "/api/v1/auth/activate",
            json={
                "token": match.group(1),
                "password": "another correct horse",
                "name": "Activated",
            },
        )
        assert activated.status_code == 200
        assert activated.json()["id"] == user_ids[recipient]
        assert activated.json()["status"] == "active"
        assert client.get("/api/v1/me").json()["id"] == user_ids[recipient]
    assert details[recipients[0]]["Subject"] != details[recipients[1]]["Subject"]
