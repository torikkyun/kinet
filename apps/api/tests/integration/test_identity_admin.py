import threading
import uuid
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from src.core.db import SessionLocal
from src.core.errors import AppError
from src.core.security import generate_token, hash_password, hash_token
from src.core.time import utcnow
from src.main import app
from src.modules.audit.models import AuditLog
from src.modules.identity import service
from src.modules.identity.models import AppUser, PasswordResetToken
from src.modules.identity.schemas import UserPatch
from src.modules.workspaces.models import Invitation, Workspace, WorkspaceMembership

PASSWORD = "correct horse battery"
_ORIGIN = {"Origin": "http://localhost:3101"}


def _make_user(
    email: str,
    password: str | None = PASSWORD,
    *,
    status: str = "active",
    is_godmode: bool = False,
) -> uuid.UUID:
    with SessionLocal() as session:
        now = utcnow()
        user = AppUser(
            email=email,
            name="Person",
            password_hash=hash_password(password) if password is not None else None,
            status=status,
            is_godmode=is_godmode,
            locale="vi",
            created_at=now,
            updated_at=now,
        )
        session.add(user)
        session.commit()
        return user.id


def _sign_in(email: str, password: str = PASSWORD) -> TestClient:
    client = TestClient(app, headers=_ORIGIN, base_url="https://testserver")
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200
    return client


def _setup_admin(client) -> dict:
    response = client.post(
        "/api/v1/setup",
        json={"email": "admin@example.com", "name": "Admin", "password": PASSWORD},
    )
    assert response.status_code == 201
    return response.json()


def _audits() -> list[AuditLog]:
    with SessionLocal() as session:
        return list(session.scalars(select(AuditLog)).all())


def _active_godmodes() -> int:
    with SessionLocal() as session:
        return session.scalar(
            select(func.count())
            .select_from(AppUser)
            .where(AppUser.is_godmode.is_(True), AppUser.status == "active")
        )


def _add_pending_tokens(user_id: uuid.UUID) -> None:
    inviter_id = _make_user("inviter@example.com")
    with SessionLocal() as session:
        workspace = Workspace(name="ACME", slug="acme")
        session.add(workspace)
        session.flush()
        session.add(
            WorkspaceMembership(
                user_id=user_id, workspace_id=workspace.id, role_id=None
            )
        )
        session.flush()
        session.add_all(
            [
                Invitation(
                    user_id=user_id,
                    workspace_id=workspace.id,
                    invited_by_id=inviter_id,
                    token_hash=hash_token(generate_token()),
                    locale="vi",
                    expires_at=utcnow() + timedelta(days=7),
                    created_at=utcnow(),
                ),
                PasswordResetToken(
                    user_id=user_id,
                    token_hash=hash_token(generate_token()),
                    created_at=utcnow(),
                    expires_at=utcnow() + timedelta(hours=1),
                ),
            ]
        )
        session.commit()


def test_users_list_paginates_with_an_opaque_cursor(client):
    admin = _setup_admin(client)
    for index in range(3):
        _make_user(f"user{index}@example.com")

    first = client.get("/api/v1/users", params={"limit": 2})
    assert first.status_code == 200
    first_body = first.json()
    assert len(first_body["items"]) == 2
    assert first_body["next_cursor"]

    second = client.get(
        "/api/v1/users",
        params={"limit": 2, "cursor": first_body["next_cursor"]},
    )
    assert second.status_code == 200
    second_body = second.json()
    assert len(second_body["items"]) == 2
    assert second_body["next_cursor"] is None

    ids = [item["id"] for item in first_body["items"] + second_body["items"]]
    assert len(set(ids)) == 4
    expected = {admin["id"]}
    for index in range(3):
        expected.add(str(_user_id_by_email(f"user{index}@example.com")))
    assert set(ids) == expected
    assert ids == sorted(ids, reverse=True)


def _user_id_by_email(email: str) -> uuid.UUID:
    with SessionLocal() as session:
        return session.scalars(select(AppUser.id).where(AppUser.email == email)).one()


def test_an_invalid_user_cursor_is_a_bad_request(client):
    _setup_admin(client)

    response = client.get("/api/v1/users", params={"cursor": "not-a-uuid"})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "BAD_REQUEST"


def test_a_non_godmode_user_cannot_list_users(client):
    _make_user("plain@example.com")
    plain = _sign_in("plain@example.com")

    response = plain.get("/api/v1/users")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_godmode_grant_and_revoke_are_audited_and_take_effect(client):
    _setup_admin(client)
    victim_id = _make_user("victim@example.com")
    victim = _sign_in("victim@example.com")
    assert victim.get("/api/v1/users").status_code == 404

    granted = client.patch(f"/api/v1/users/{victim_id}", json={"is_godmode": True})
    assert granted.status_code == 200
    assert granted.json()["is_godmode"] is True
    assert victim.get("/api/v1/users").status_code == 200

    revoked = client.patch(f"/api/v1/users/{victim_id}", json={"is_godmode": False})
    assert revoked.status_code == 200
    assert revoked.json()["is_godmode"] is False
    assert victim.get("/api/v1/users").status_code == 404

    actions = [row.action for row in _audits() if row.action.startswith("godmode_")]
    assert actions == ["godmode_grant", "godmode_revoke"]
    for row in _audits():
        if row.action.startswith("godmode_"):
            assert (row.resource_type, row.resource_id) == ("user", str(victim_id))


def test_a_godmode_user_cannot_disable_or_demote_themselves(client):
    admin = _setup_admin(client)

    disable = client.patch(f"/api/v1/users/{admin['id']}", json={"disabled": True})
    assert disable.status_code == 403
    assert disable.json()["error"]["code"] == "SELF_MODIFY_FORBIDDEN"

    demote = client.patch(f"/api/v1/users/{admin['id']}", json={"is_godmode": False})
    assert demote.status_code == 403
    assert demote.json()["error"]["code"] == "SELF_MODIFY_FORBIDDEN"
    assert [row.action for row in _audits() if row.action != "register"] == []


def test_changing_an_email_is_audited_and_cancels_pending_tokens(client):
    _setup_admin(client)
    victim_id = _make_user("victim@example.com")
    _add_pending_tokens(victim_id)

    response = client.patch(
        f"/api/v1/users/{victim_id}", json={"email": " Moved@Example.COM "}
    )

    assert response.status_code == 200
    assert response.json()["email"] == "moved@example.com"
    updates = [row for row in _audits() if row.action == "update"]
    assert len(updates) == 1
    assert updates[0].changes["email"] == {
        "before": "victim@example.com",
        "after": "moved@example.com",
    }

    with SessionLocal() as session:
        assert session.scalars(select(Invitation)).one().used_at is not None
        assert session.scalars(select(PasswordResetToken)).one().used_at is not None


def test_an_email_already_in_use_is_rejected(client):
    _setup_admin(client)
    other_id = _make_user("other@example.com")

    response = client.patch(
        f"/api/v1/users/{other_id}", json={"email": "admin@example.com"}
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_TAKEN"


def test_two_concurrent_godmode_disables_keep_one_active():
    first = _make_user("first@example.com", is_godmode=True)
    second = _make_user("second@example.com", is_godmode=True)
    results: list[str] = []
    barrier = threading.Barrier(2)

    def disable(caller_id: uuid.UUID, target_id: uuid.UUID) -> None:
        with SessionLocal() as session:
            barrier.wait()
            try:
                service.update_user(
                    session, caller_id, target_id, UserPatch(disabled=True)
                )
                session.commit()
                results.append("ok")
            except AppError as exc:
                session.rollback()
                results.append(exc.code.value)
            except Exception as exc:  # noqa: BLE001 - surface any unexpected failure
                session.rollback()
                results.append(f"unexpected: {type(exc).__name__}")

    threads = [
        threading.Thread(target=disable, args=(first, second)),
        threading.Thread(target=disable, args=(second, first)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(results) == ["UNAUTHENTICATED", "ok"]
    assert _active_godmodes() == 1


def test_two_concurrent_godmode_revokes_keep_one_active_godmode():
    first = _make_user("first@example.com", is_godmode=True)
    second = _make_user("second@example.com", is_godmode=True)
    results: list[str] = []
    barrier = threading.Barrier(2)

    def revoke(caller_id: uuid.UUID, target_id: uuid.UUID) -> None:
        with SessionLocal() as session:
            barrier.wait()
            try:
                service.update_user(
                    session, caller_id, target_id, UserPatch(is_godmode=False)
                )
                session.commit()
                results.append("ok")
            except AppError as exc:
                session.rollback()
                results.append(exc.code.value)
            except Exception as exc:  # noqa: BLE001 - surface any unexpected failure
                session.rollback()
                results.append(f"unexpected: {type(exc).__name__}")

    threads = [
        threading.Thread(target=revoke, args=(first, second)),
        threading.Thread(target=revoke, args=(second, first)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(results) == ["NOT_FOUND", "ok"]
    assert _active_godmodes() == 1


def _is_godmode(user_id: uuid.UUID) -> bool:
    with SessionLocal() as session:
        return session.get(AppUser, user_id).is_godmode


def _pause_at_record(
    monkeypatch, action: str
) -> tuple[threading.Event, threading.Event]:
    """Hold the first `action` write where it records its change, with its locks still held."""
    paused = threading.Event()
    release = threading.Event()
    real_record = service.audit.record

    def record(session, resource_type, resource_id, action_name, before, after):
        if action_name == action and not paused.is_set():
            paused.set()
            release.wait(timeout=10)
        return real_record(
            session, resource_type, resource_id, action_name, before, after
        )

    monkeypatch.setattr(service.audit, "record", record)
    return paused, release


def _run_update(outcomes: dict, name: str, caller, target, patch: UserPatch) -> None:
    with SessionLocal() as session:
        try:
            service.update_user(session, caller, target, patch)
            session.commit()
            outcomes[name] = "ok"
        except AppError as exc:
            session.rollback()
            outcomes[name] = exc.code.value


def test_a_godmode_regrant_waits_for_a_concurrent_revoke(monkeypatch):
    admin = _make_user("admin-regrant@example.com", is_godmode=True)
    target = _make_user("target-regrant@example.com", is_godmode=True)
    paused, release = _pause_at_record(monkeypatch, "godmode_revoke")
    outcomes: dict[str, str] = {}

    revoker = threading.Thread(
        target=_run_update,
        args=(outcomes, "revoke", admin, target, UserPatch(is_godmode=False)),
    )
    revoker.start()
    assert paused.wait(timeout=10)
    # The revoked user tries to grant itself back while the revoke is uncommitted.
    regrant = threading.Thread(
        target=_run_update,
        args=(outcomes, "regrant", target, target, UserPatch(is_godmode=True)),
    )
    regrant.start()
    release.set()
    revoker.join()
    regrant.join()

    assert outcomes == {"revoke": "ok", "regrant": "NOT_FOUND"}
    assert _is_godmode(target) is False


def test_a_godmode_grant_queued_behind_a_revoke_does_not_apply(monkeypatch):
    admin = _make_user("admin-queued@example.com", is_godmode=True)
    granter = _make_user("granter-queued@example.com", is_godmode=True)
    newcomer = _make_user("newcomer-queued@example.com")
    paused, release = _pause_at_record(monkeypatch, "godmode_revoke")
    outcomes: dict[str, str] = {}

    revoker = threading.Thread(
        target=_run_update,
        args=(outcomes, "revoke", admin, granter, UserPatch(is_godmode=False)),
    )
    revoker.start()
    assert paused.wait(timeout=10)
    # The grant is queued behind the revoke, which still holds the godmode lock.
    grant = threading.Thread(
        target=_run_update,
        args=(outcomes, "grant", granter, newcomer, UserPatch(is_godmode=True)),
    )
    grant.start()
    release.set()
    revoker.join()
    grant.join()

    assert outcomes == {"revoke": "ok", "grant": "NOT_FOUND"}
    assert _is_godmode(newcomer) is False
    assert _is_godmode(granter) is False


def _patch_email_concurrently(
    token: str, target_ids: tuple[uuid.UUID, uuid.UUID], email: str
):
    barrier = threading.Barrier(2)
    responses: list[object] = []

    def change(target_id: uuid.UUID) -> None:
        headers = {**_ORIGIN, "Cookie": f"kinet_session={token}"}
        with TestClient(app, headers=headers, base_url="https://testserver") as c:
            barrier.wait()
            responses.append(
                c.patch(f"/api/v1/users/{target_id}", json={"email": email})
            )

    threads = [
        threading.Thread(target=change, args=(target_ids[0],)),
        threading.Thread(target=change, args=(target_ids[1],)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return responses


def test_two_concurrent_email_changes_to_one_address_answer_email_taken(client):
    _setup_admin(client)
    token = client.cookies.get("kinet_session")
    assert token

    for attempt in range(5):
        first = _make_user(f"first{attempt}@example.com")
        second = _make_user(f"second{attempt}@example.com")
        email = f"shared{attempt}@example.com"

        responses = _patch_email_concurrently(token, (first, second), email)

        assert sorted(response.status_code for response in responses) == [200, 409]
        assert [response.status_code for response in responses].count(409) == 1
        taken = next(response for response in responses if response.status_code == 409)
        assert taken.json()["error"]["code"] == "EMAIL_TAKEN"

        with SessionLocal() as session:
            emails = {
                session.get(AppUser, first).email,
                session.get(AppUser, second).email,
            }
        assert email in emails
        assert len([current for current in emails if current != email]) == 1

    updates = [row for row in _audits() if row.action == "update"]
    assert len(updates) == 5


def _patch_godmode_concurrently(token: str, target_id: uuid.UUID, value: bool) -> list:
    barrier = threading.Barrier(2)
    responses: list[object] = []

    def change() -> None:
        headers = {**_ORIGIN, "Cookie": f"kinet_session={token}"}
        with TestClient(app, headers=headers, base_url="https://testserver") as c:
            barrier.wait()
            responses.append(
                c.patch(f"/api/v1/users/{target_id}", json={"is_godmode": value})
            )

    threads = [threading.Thread(target=change) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return responses


def test_two_concurrent_godmode_grants_record_one_audit(client):
    _setup_admin(client)
    token = client.cookies.get("kinet_session")
    assert token

    for attempt in range(5):
        target = _make_user(f"grant{attempt}@example.com")

        responses = _patch_godmode_concurrently(token, target, True)

        assert [response.status_code for response in responses] == [200, 200]
        grants = [
            row
            for row in _audits()
            if row.action == "godmode_grant" and row.resource_id == str(target)
        ]
        assert len(grants) == 1
        assert grants[0].changes == {"is_godmode": {"before": False, "after": True}}


def test_two_concurrent_godmode_revokes_record_one_audit(client):
    _setup_admin(client)
    token = client.cookies.get("kinet_session")
    assert token

    for attempt in range(5):
        target = _make_user(f"revoke{attempt}@example.com", is_godmode=True)

        responses = _patch_godmode_concurrently(token, target, False)

        assert [response.status_code for response in responses] == [200, 200]
        revokes = [
            row
            for row in _audits()
            if row.action == "godmode_revoke" and row.resource_id == str(target)
        ]
        assert len(revokes) == 1
        assert revokes[0].changes == {"is_godmode": {"before": True, "after": False}}
