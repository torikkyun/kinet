"""K8: every write must carry an Origin from PUBLIC_URL or CORS_ORIGINS."""

import pytest
from fastapi.testclient import TestClient

from src.main import app

_ALLOWED = "http://localhost:3101"

# The body is invalid on purpose: a valid Origin has to reach validation (422),
# which proves the request was not stopped by the Origin guard.
_INVALID_BODY = {}


def _post(headers=None):
    with TestClient(app) as client:
        return client.post("/api/v1/setup", json=_INVALID_BODY, headers=headers)


def test_write_without_origin_is_forbidden():
    response = _post()

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ORIGIN_FORBIDDEN"
    # The rejection still passes through RequestContext.
    assert response.headers["X-Request-Id"]
    assert response.headers["X-Request-Id"] == response.json()["error"]["request_id"]
    assert response.headers.get_list("X-Request-Id") == [
        response.json()["error"]["request_id"]
    ]


def test_write_with_a_foreign_origin_is_forbidden():
    response = _post({"Origin": "https://evil.example"})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ORIGIN_FORBIDDEN"


def test_write_with_null_origin_is_forbidden():
    response = _post({"Origin": "null"})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ORIGIN_FORBIDDEN"


def test_write_from_the_public_url_reaches_the_route():
    response = _post({"Origin": _ALLOWED})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"


def test_write_from_a_configured_cors_origin_is_allowed():
    response = _post({"Origin": "http://localhost:5173"})

    assert response.status_code == 422


def test_a_trailing_slash_on_the_origin_config_is_ignored(monkeypatch):
    from src.core.config import settings

    monkeypatch.setattr(settings, "cors_origins", ["http://app.example/"])

    response = _post({"Origin": "http://app.example"})

    assert response.status_code == 422


def test_a_mixed_case_configured_origin_still_matches(monkeypatch):
    # A browser sends the origin in lowercase; a mixed-case PUBLIC_URL must not
    # reject every write (S6).
    from src.core.config import settings

    monkeypatch.setattr(settings, "public_url", "https://Kinet.Example.com")

    response = _post({"Origin": "https://kinet.example.com"})

    assert response.status_code == 422


def test_safe_methods_do_not_need_an_origin():
    with TestClient(app) as client:
        response = client.get("/api/v1/setup")

    assert response.status_code != 403


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_every_write_method_is_guarded(method):
    with TestClient(app) as client:
        response = client.request(
            method,
            "/api/v1/setup",
            json=_INVALID_BODY,
            headers={"Origin": "https://evil.example"},
        )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ORIGIN_FORBIDDEN"


def test_a_lookalike_origin_with_the_allowed_prefix_is_forbidden():
    response = _post({"Origin": f"{_ALLOWED}.evil.example"})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ORIGIN_FORBIDDEN"


def test_the_rejection_carries_a_server_request_id():
    response = _post({"X-Request-Id": "origin-rejection-1"})

    assert response.status_code == 403
    assert response.headers["X-Request-Id"] != "origin-rejection-1"
    assert response.json()["error"]["request_id"] == response.headers["X-Request-Id"]
