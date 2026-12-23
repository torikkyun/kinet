import uuid

from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from src.core.db import SessionDep, SessionLocal
from src.core.errors import AppError, ErrorCode
from src.main import app
from src.modules.access.deps import Public
from src.modules.audit.models import AuditLog
from src.modules.audit.service import record

_ORIGIN = {"Origin": "http://localhost:3101"}


def _add_route(path: str, handler) -> None:
    app.add_api_route(path, handler, methods=["POST"], dependencies=[Depends(Public)])


def _drop_route(path: str) -> None:
    app.router.routes = [
        route for route in app.router.routes if getattr(route, "path", None) != path
    ]


def _audit_count() -> int:
    with SessionLocal() as session:
        return session.scalar(select(func.count()).select_from(AuditLog))


def _duplicate_id_audit(duplicate):
    return AuditLog(
        id=duplicate,
        resource_type="test_resource",
        action="create",
        changes={},
    )


def test_failed_request_leaves_no_audit_row():
    path = "/_test/audit-then-fail"

    def handler(session: SessionDep):
        record(
            session,
            "test_resource",
            "r1",
            "create",
            None,
            {"name": "should not survive"},
        )
        raise AppError(ErrorCode.CONFLICT)

    _add_route(path, handler)
    try:
        with TestClient(app, headers=_ORIGIN) as client:
            response = client.post(path)
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "CONFLICT"
        assert _audit_count() == 0
    finally:
        _drop_route(path)


def test_commit_failure_returns_500_and_leaves_no_audit_row():
    path = "/_test/audit-commit-fail"
    duplicate = uuid.uuid7()

    def handler(session: SessionDep):
        # The unique primary key is only enforced when get_session commits, which
        # scope="function" now does before the response is sent.
        session.add(_duplicate_id_audit(duplicate))
        session.add(_duplicate_id_audit(duplicate))
        return {"ok": True}

    _add_route(path, handler)
    try:
        with TestClient(app, headers=_ORIGIN, raise_server_exceptions=False) as client:
            response = client.post(path)
        assert response.status_code == 500
        assert response.json()["error"]["code"] == "INTERNAL_ERROR"
        assert _audit_count() == 0
    finally:
        _drop_route(path)


def test_forwarded_for_header_does_not_forge_audit_ip():
    path = "/_test/audit-spoofed-ip"

    def handler(session: SessionDep):
        record(session, "test_resource", "r1", "create", None, {"name": "ip"})
        return {"ok": True}

    _add_route(path, handler)
    try:
        with TestClient(app, headers=_ORIGIN) as client:
            response = client.post(path, headers={"X-Forwarded-For": "1.2.3.4"})
        assert response.status_code == 200
        with SessionLocal() as session:
            row = session.scalars(select(AuditLog)).one()
        assert row.ip
        assert row.ip != "1.2.3.4"
    finally:
        _drop_route(path)


def test_successful_request_commits_one_audit_row():
    path = "/_test/audit-ok"

    def handler(session: SessionDep):
        record(
            session,
            "test_resource",
            "r1",
            "create",
            None,
            {"name": "kept", "password": "hunter2"},
        )
        return {"ok": True}

    _add_route(path, handler)
    try:
        with TestClient(app, headers=_ORIGIN) as client:
            response = client.post(path)
        assert response.status_code == 200
        request_id = response.headers["X-Request-Id"]

        with SessionLocal() as session:
            rows = session.scalars(select(AuditLog)).all()
        assert len(rows) == 1
        row = rows[0]
        assert row.request_id == request_id
        assert row.actor_type == "system"
        assert row.ip is not None
        assert "password" not in row.changes
        assert row.changes["name"] == {"before": None, "after": "kept"}
    finally:
        _drop_route(path)


def test_user_agent_is_capped_and_empty_is_stored_as_none():
    path = "/_test/audit-user-agent"

    def handler(session: SessionDep):
        record(session, "test_resource", "r1", "create", None, {"name": "x"})
        return {"ok": True}

    _add_route(path, handler)
    try:
        with TestClient(app, headers=_ORIGIN) as client:
            client.post(path, headers={"User-Agent": "a" * 2000})
            client.post(path, headers={"User-Agent": ""})

        with SessionLocal() as session:
            rows = session.scalars(
                select(AuditLog).order_by(AuditLog.occurred_at)
            ).all()
        assert [len(row.user_agent or "") for row in rows] == [512, 0]
        assert rows[1].user_agent is None
    finally:
        _drop_route(path)
