"""Session resolution and the Authenticated/Godmode gates (K2, K11, O1, A-08)."""

from datetime import timedelta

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
