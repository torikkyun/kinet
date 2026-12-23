from fastapi import Depends

from src.main import app
from src.modules.access.deps import Public
from tests.integration.test_audit_read import _session_for, _session_user


def _cache_control(response) -> list[str]:
    return response.headers.get_list("cache-control")


def test_every_api_response_says_no_store_exactly_once(client, db_session):
    user, _ = _session_user(db_session, godmode=True)
    client.cookies.set("kinet_session", _session_for(db_session, user))

    ok = client.get("/api/v1/me")
    assert ok.status_code == 200
    assert _cache_control(ok) == ["no-store"]

    csv = client.get("/api/v1/audit-logs.csv")
    assert csv.status_code == 200
    assert _cache_control(csv) == ["no-store"]

    client.cookies.clear()
    unauthenticated = client.get("/api/v1/me")
    assert unauthenticated.status_code == 401
    assert _cache_control(unauthenticated) == ["no-store"]


def test_an_unhandled_500_says_no_store_exactly_once(client):
    path = "/_test/cache-control-boom"

    def handler():
        raise RuntimeError("boom")

    app.add_api_route(path, handler, methods=["GET"], dependencies=[Depends(Public)])
    try:
        response = client.get(path)
    finally:
        app.router.routes = [
            route for route in app.router.routes if getattr(route, "path", None) != path
        ]

    assert response.status_code == 500
    assert _cache_control(response) == ["no-store"]
