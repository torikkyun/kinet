import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from src.core.errors import AppError, ErrorCode, register_exception_handlers

CONTRACT_CODES = {
    "UNAUTHENTICATED",
    "INVALID_CREDENTIALS",
    "LOGIN_THROTTLED",
    "RESEND_TOO_SOON",
    "TOO_MANY_REQUESTS",
    "FORBIDDEN",
    "ORIGIN_FORBIDDEN",
    "SETUP_TOKEN_INVALID",
    "SELF_MODIFY_FORBIDDEN",
    "ESCALATION_FORBIDDEN",
    "TOKEN_INVALID",
    "NOT_FOUND",
    "BAD_REQUEST",
    "METHOD_NOT_ALLOWED",
    "ARCHIVED",
    "CONFLICT",
    "SETUP_CLOSED",
    "LAST_GODMODE",
    "ALREADY_MEMBER",
    "EMAIL_TAKEN",
    "SLUG_TAKEN",
    "PROJECT_KEY_TAKEN",
    "ROLE_NAME_TAKEN",
    "ROLE_IN_USE",
    "WORK_ITEM_FIELD_FORBIDDEN",
    "WORK_ITEM_STRUCTURE_INVALID",
    "ASSIGNEE_INVALID",
    "STATE_REQUIRED",
    "STATE_NAME_TAKEN",
    "LABEL_NAME_TAKEN",
    "SMTP_NOT_CONFIGURED",
    "VALIDATION_FAILED",
    "GRANT_INVALID",
    "TEMPLATE_VARIABLE_UNKNOWN",
    "NOT_IMPLEMENTED",
    "SMTP_SEND_FAILED",
    "INTERNAL_ERROR",
}


@pytest.fixture()
def error_app() -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/app-error")
    def app_error():
        raise AppError(ErrorCode.NOT_FOUND, params={"resource": "work_item"})

    @app.get("/validation")
    def validation(limit: int = 0):
        return {"limit": limit}

    @app.get("/http-400")
    def http_400():
        raise HTTPException(status_code=400, detail="bad request")

    @app.get("/only-get")
    def only_get():
        return {"ok": True}

    @app.get("/boom")
    def boom():
        raise RuntimeError("super-secret internal detail")

    return app


def test_error_codes_match_contract_table():
    assert {code.value for code in ErrorCode} == CONTRACT_CODES


def test_app_error_response_shape(error_app):
    with TestClient(error_app) as client:
        response = client.get("/app-error")

    body = response.json()
    assert response.status_code == 404
    assert body["error"]["code"] == "NOT_FOUND"
    assert body["error"]["params"] == {"resource": "work_item"}
    assert body["error"]["request_id"]
    assert response.headers["X-Request-Id"] == body["error"]["request_id"]


def test_fastapi_validation_error_becomes_validation_failed(error_app):
    with TestClient(error_app) as client:
        response = client.get("/validation", params={"limit": "not-a-number"})

    body = response.json()
    assert response.status_code == 422
    assert body["error"]["code"] == "VALIDATION_FAILED"
    assert body["error"]["params"]["errors"]
    assert body["error"]["params"]["errors"][0]["loc"] == ["query", "limit"]
    assert "type" in body["error"]["params"]["errors"][0]


def test_http_400_becomes_bad_request(error_app):
    with TestClient(error_app) as client:
        response = client.get("/http-400")

    body = response.json()
    assert response.status_code == 400
    assert body["error"]["code"] == "BAD_REQUEST"


def test_method_not_allowed_keeps_allow_header(error_app):
    with TestClient(error_app) as client:
        response = client.post("/only-get")

    body = response.json()
    assert response.status_code == 405
    assert body["error"]["code"] == "METHOD_NOT_ALLOWED"
    assert "GET" in response.headers["allow"]


def test_unhandled_error_is_internal_error_without_details(error_app):
    with TestClient(error_app, raise_server_exceptions=False) as client:
        response = client.get("/boom")

    body = response.json()
    assert response.status_code == 500
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert body["error"]["params"] == {}
    assert "super-secret" not in response.text
