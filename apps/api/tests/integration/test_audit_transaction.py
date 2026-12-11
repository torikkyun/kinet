from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.core.db import SessionLocal, get_session
from src.core.errors import AppError, ErrorCode
from src.main import app
from src.modules.access.deps import Public
from src.modules.audit.models import AuditLog
from src.modules.audit.service import record


def _add_route(path: str, handler) -> None:
    app.add_api_route(path, handler, methods=["POST"], dependencies=[Depends(Public)])


def _drop_route(path: str) -> None:
    app.router.routes = [
        route for route in app.router.routes if getattr(route, "path", None) != path
    ]


def _audit_count() -> int:
    with SessionLocal() as session:
        return session.scalar(select(func.count()).select_from(AuditLog))


def test_failed_request_leaves_no_audit_row():
    path = "/_test/audit-then-fail"

    def handler(session: Session = Depends(get_session)):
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
        with TestClient(app) as client:
            response = client.post(path)
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "CONFLICT"
        assert _audit_count() == 0
    finally:
        _drop_route(path)


def test_successful_request_commits_one_audit_row():
    path = "/_test/audit-ok"

    def handler(session: Session = Depends(get_session)):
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
        with TestClient(app) as client:
            response = client.post(path, headers={"X-Request-Id": "audit-ok-1"})
        assert response.status_code == 200
        assert response.headers["X-Request-Id"] == "audit-ok-1"

        with SessionLocal() as session:
            rows = session.scalars(select(AuditLog)).all()
        assert len(rows) == 1
        row = rows[0]
        assert row.request_id == "audit-ok-1"
        assert row.actor_type == "system"
        assert row.ip is not None
        assert "password" not in row.changes
        assert row.changes["name"] == {"before": None, "after": "kept"}
    finally:
        _drop_route(path)
