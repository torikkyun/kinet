"""Session resolution and the Authenticated/Godmode gates (K2, K11, O1, A-08)."""

from datetime import timedelta
from threading import Event, Thread

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from src.core.context import RequestContextMiddleware, get_request_context
from src.core.db import SessionLocal
from src.core.errors import register_exception_handlers
from src.core.security import generate_token, hash_token
from src.core.time import utcnow
from src.modules.access.deps import (
    SESSION_COOKIE,
    Authenticated,
)
from src.modules.identity.models import AppUser, UserSession


def _user(session, *, status="active", is_godmode=False, locale="vi") -> AppUser:
    user = AppUser(
        email=f"{generate_token()[:8].lower()}@example.com",
        name="Person",
        status=status,
        is_godmode=is_godmode,
        locale=locale,
    )
    session.add(user)
    session.commit()
    return user


def _session(
    session,
    user: AppUser,
    *,
    last_used_at=None,
    expires_at=None,
) -> str:
    token = generate_token()
    session.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(token),
            last_used_at=last_used_at or utcnow(),
            expires_at=expires_at or utcnow() + timedelta(days=30),
        )
    )
    session.commit()
    return token


def _cookie(token: str) -> dict[str, str]:
    return {"Cookie": f"{SESSION_COOKIE}={token}"}


def _error_code(response) -> str:
    return response.json()["error"]["code"]


def test_missing_cookie_is_unauthenticated(client):
    response = client.get("/api/v1/me")

    assert response.status_code == 401
    assert _error_code(response) == "UNAUTHENTICATED"


def test_unknown_token_is_unauthenticated(client):
    response = client.get("/api/v1/me", headers=_cookie(generate_token()))

    assert response.status_code == 401
    assert _error_code(response) == "UNAUTHENTICATED"


def test_valid_session_passes_the_authenticated_gate(client, db_session):
    user = _user(db_session)
    token = _session(db_session, user)

    response = client.get("/api/v1/me", headers=_cookie(token))

    # The route body is still a contract stub; 501 proves the gate passed.
    assert response.status_code == 501
    assert _error_code(response) == "NOT_IMPLEMENTED"


def test_session_stops_after_the_absolute_expiry(client, db_session):
    user = _user(db_session)
    token = _session(
        db_session,
        user,
        last_used_at=utcnow() - timedelta(days=1),
        expires_at=utcnow() - timedelta(seconds=1),
    )

    response = client.get("/api/v1/me", headers=_cookie(token))

    assert response.status_code == 401
    assert _error_code(response) == "UNAUTHENTICATED"


def test_session_stops_after_seven_idle_days(client, db_session):
    user = _user(db_session)
    token = _session(
        db_session,
        user,
        last_used_at=utcnow() - timedelta(days=7, seconds=1),
        expires_at=utcnow() + timedelta(days=30),
    )

    response = client.get("/api/v1/me", headers=_cookie(token))

    assert response.status_code == 401
    assert _error_code(response) == "UNAUTHENTICATED"


def test_disabling_a_user_invalidates_the_session_on_the_next_request(
    client, db_session
):
    user = _user(db_session)
    token = _session(db_session, user)

    assert client.get("/api/v1/me", headers=_cookie(token)).status_code == 501

    user.status = "disabled"
    db_session.add(user)
    db_session.commit()

    response = client.get("/api/v1/me", headers=_cookie(token))

    assert response.status_code == 401
    assert _error_code(response) == "UNAUTHENTICATED"


def test_an_invited_user_cannot_use_a_session(client, db_session):
    user = _user(db_session, status="invited")
    token = _session(db_session, user)

    response = client.get("/api/v1/me", headers=_cookie(token))

    assert response.status_code == 401
    assert _error_code(response) == "UNAUTHENTICATED"


def test_last_used_at_is_refreshed_only_when_older_than_five_minutes(db_session):
    user = _user(db_session)
    stale = _session(
        db_session,
        user,
        last_used_at=utcnow() - timedelta(minutes=6),
    )
    fresh = _session(
        db_session,
        user,
        last_used_at=utcnow() - timedelta(minutes=1),
    )

    before = utcnow()
    # A 200 response commits the request transaction; the contract stubs raise
    # 501 and would roll the touched row back, hiding the K11 behaviour.
    with TestClient(_who_app()) as client:
        assert client.get("/who", headers=_cookie(stale)).status_code == 200
        assert client.get("/who", headers=_cookie(fresh)).status_code == 200

    with SessionLocal() as session:
        rows = {
            row.token_hash: row for row in session.scalars(select(UserSession)).all()
        }
    touched = rows[hash_token(stale)]
    untouched = rows[hash_token(fresh)]
    assert touched.last_used_at >= before - timedelta(seconds=2)
    assert untouched.last_used_at < before - timedelta(seconds=30)


def test_godmode_gate_rejects_a_regular_user_with_not_found(client, db_session):
    user = _user(db_session)
    token = _session(db_session, user)

    response = client.get("/api/v1/users", headers=_cookie(token))

    assert response.status_code == 404
    assert _error_code(response) == "NOT_FOUND"


def test_godmode_gate_lets_a_godmode_user_through(client, db_session):
    user = _user(db_session, is_godmode=True)
    token = _session(db_session, user)

    response = client.get("/api/v1/users", headers=_cookie(token))

    assert response.status_code == 501
    assert _error_code(response) == "NOT_IMPLEMENTED"


def _who_app() -> FastAPI:
    mini = FastAPI()
    mini.add_middleware(RequestContextMiddleware)
    register_exception_handlers(mini)

    @mini.get("/who", dependencies=[Depends(Authenticated)])
    def who():
        context = get_request_context()
        return {
            "actor_type": context.actor.actor_type,
            "actor_id": str(context.actor.actor_id),
            "locale": context.locale,
        }

    return mini


def test_the_resolved_actor_and_user_locale_reach_the_handler(db_session):
    """K2: the dependency mutates the shared context object, not a ContextVar."""

    user = _user(db_session, locale="en")
    token = _session(db_session, user)

    with TestClient(_who_app()) as client:
        response = client.get("/who", headers=_cookie(token))

    assert response.status_code == 200
    assert response.json() == {
        "actor_type": "user",
        "actor_id": str(user.id),
        "locale": "en",
    }


def _session_app(started: Event, release: Event) -> FastAPI:
    mini = FastAPI()
    mini.add_middleware(RequestContextMiddleware)
    register_exception_handlers(mini)

    @mini.get("/slow", dependencies=[Depends(Authenticated)])
    def slow():
        started.set()
        release.wait(timeout=5)
        return {"ok": True}

    @mini.get("/who", dependencies=[Depends(Authenticated)])
    def who():
        return {"ok": True}

    return mini


def test_a_session_deleted_while_a_request_runs_does_not_500(db_session):
    user = _user(db_session)
    token = _session(
        db_session,
        user,
        last_used_at=utcnow() - timedelta(minutes=6),
    )
    started = Event()
    release = Event()
    deleted = Event()

    def delete_session():
        started.wait(timeout=5)
        with SessionLocal() as other:
            row = other.scalars(
                select(UserSession).where(UserSession.token_hash == hash_token(token))
            ).one()
            other.delete(row)
            other.commit()
        deleted.set()

    response_box: dict = {}
    client = TestClient(_session_app(started, release), raise_server_exceptions=False)
    requester = Thread(
        target=lambda: response_box.update(
            response=client.get("/slow", headers=_cookie(token))
        )
    )
    deleter = Thread(target=delete_session)
    try:
        requester.start()
        deleter.start()
        # The delete must go through while the handler still runs; a held row
        # lock is exactly the bug this test exists for.
        assert deleted.wait(timeout=5)
        release.set()
    finally:
        release.set()
        requester.join(timeout=10)
        deleter.join(timeout=10)
        client.close()

    assert response_box["response"].status_code == 200


def test_a_locked_session_row_does_not_block_the_request(db_session):
    """K11 + F6: skip_locked keeps parallel requests from queueing on the row."""
    user = _user(db_session)
    token = _session(
        db_session,
        user,
        last_used_at=utcnow() - timedelta(minutes=6),
    )
    started = Event()
    release = Event()
    done = Event()
    response_box: dict = {}

    holder = SessionLocal()
    client = TestClient(_session_app(started, release), raise_server_exceptions=False)
    thread = None
    finished = False
    try:
        holder.execute(
            select(UserSession.id)
            .where(UserSession.token_hash == hash_token(token))
            .with_for_update()
        ).one()

        def call():
            response_box["response"] = client.get("/who", headers=_cookie(token))
            done.set()

        thread = Thread(target=call)
        thread.start()
        finished = done.wait(timeout=5)
    finally:
        holder.rollback()
        holder.close()
        if thread is not None:
            thread.join(timeout=5)
        client.close()

    assert finished, "the request waited on the locked session row"
    assert response_box["response"].status_code == 200


def test_parallel_requests_with_an_old_session_all_succeed(db_session):
    user = _user(db_session)
    token = _session(
        db_session,
        user,
        last_used_at=utcnow() - timedelta(minutes=6),
    )
    started = Event()
    release = Event()
    statuses: list[int] = []

    client = TestClient(_session_app(started, release), raise_server_exceptions=False)

    def call():
        statuses.append(client.get("/who", headers=_cookie(token)).status_code)

    threads = [Thread(target=call) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    client.close()

    assert statuses == [200, 200, 200, 200]


def _probe_app(token: str) -> FastAPI:
    mini = FastAPI()
    mini.add_middleware(RequestContextMiddleware)
    register_exception_handlers(mini)

    @mini.get("/probe", dependencies=[Depends(Authenticated)])
    def probe():
        # Another connection must be able to lock the session row while the
        # handler runs: revoking a session locks the user first, then the row.
        with SessionLocal() as other:
            other.execute(
                select(UserSession.id)
                .where(UserSession.token_hash == hash_token(token))
                .with_for_update(nowait=True)
            ).one()
        return {"ok": True}

    return mini


def test_a_running_request_does_not_hold_the_session_row_lock(db_session):
    """R1: the touch runs after the handler, so the row is not locked meanwhile."""
    user = _user(db_session)
    token = _session(
        db_session,
        user,
        last_used_at=utcnow() - timedelta(minutes=6),
    )

    with TestClient(_probe_app(token), raise_server_exceptions=False) as client:
        response = client.get("/probe", headers=_cookie(token))

    assert response.status_code == 200


def _outcome_app() -> FastAPI:
    mini = FastAPI()
    mini.add_middleware(RequestContextMiddleware)
    register_exception_handlers(mini)

    @mini.get("/ok", dependencies=[Depends(Authenticated)])
    def ok():
        return {"ok": True}

    @mini.get("/fail", dependencies=[Depends(Authenticated)])
    def fail():
        raise RuntimeError("boom")

    return mini


def _stored_last_used_at(token: str):
    with SessionLocal() as session:
        return (
            session.scalars(
                select(UserSession).where(UserSession.token_hash == hash_token(token))
            )
            .one()
            .last_used_at
        )


def test_an_old_session_is_touched_only_when_the_request_succeeds(db_session):
    user = _user(db_session)
    stale = utcnow() - timedelta(minutes=6)
    ok_token = _session(db_session, user, last_used_at=stale)
    error_token = _session(db_session, user, last_used_at=stale)

    before = utcnow()
    with TestClient(_outcome_app(), raise_server_exceptions=False) as client:
        assert client.get("/ok", headers=_cookie(ok_token)).status_code == 200
        assert client.get("/fail", headers=_cookie(error_token)).status_code == 500

    assert _stored_last_used_at(ok_token) >= before - timedelta(seconds=2)
    assert _stored_last_used_at(error_token) < before - timedelta(seconds=30)
