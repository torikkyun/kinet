import logging

from fastapi import Depends
from fastapi.testclient import TestClient

from src.main import app
from src.modules.access.deps import Public


def _drop_route(path: str) -> None:
    app.router.routes = [
        route for route in app.router.routes if getattr(route, "path", None) != path
    ]


def test_unhandled_500_keeps_cors_headers_and_request_id_in_log(caplog):
    path = "/_test/unhandled-boom"

    def handler():
        raise RuntimeError("secret internal detail")

    app.add_api_route(path, handler, methods=["GET"], dependencies=[Depends(Public)])
    try:
        with caplog.at_level(logging.ERROR, logger="src.core.errors"):
            with TestClient(app) as client:
                response = client.get(path, headers={"Origin": "http://localhost:3101"})

        assert response.status_code == 500
        assert response.headers["access-control-allow-origin"] == (
            "http://localhost:3101"
        )
        request_id = response.headers["X-Request-Id"]
        assert response.headers.get_list("X-Request-Id") == [request_id]
        assert response.json()["error"]["request_id"] == request_id
        assert response.json()["error"]["code"] == "INTERNAL_ERROR"
        assert "secret internal detail" not in response.text

        error_logs = [
            record for record in caplog.records if record.name == "src.core.errors"
        ]
        assert any(
            getattr(record, "context", {}).get("request_id") == request_id
            for record in error_logs
        )
    finally:
        _drop_route(path)
