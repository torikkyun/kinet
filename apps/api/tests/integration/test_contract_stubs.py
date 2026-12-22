from fastapi.testclient import TestClient

from src.main import app


def test_activation_rejects_an_unknown_token(client):
    response = client.post(
        "/api/v1/auth/activate",
        json={"token": "token", "password": "a" * 10, "name": "N"},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "TOKEN_INVALID"


def test_authenticated_stub_denies_with_unauthenticated(client):
    response = client.get("/api/v1/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_godmode_stub_denies_with_unauthenticated(client):
    response = client.get("/api/v1/users")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_workspace_member_stub_denies_with_unauthenticated(client):
    response = client.get("/api/v1/workspaces/acme/projects")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_can_stub_denies_without_a_session_first(client):
    response = client.get("/api/v1/workspaces/acme")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_csv_export_requires_a_session(client):
    response = client.get("/api/v1/workspaces/acme/audit-logs.csv")

    assert response.status_code == 401
    assert response.headers["content-type"].startswith("application/json")


def test_setup_validation_reports_the_expected_status(client):
    response = client.post("/api/v1/setup", json={})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"


def test_client_fixture_sends_the_public_origin(client):
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    # CORS middleware echoes a configured origin, proving the header is accepted.
    assert response.headers.get("access-control-allow-origin") == (
        "http://localhost:3101"
    )


def test_safe_read_without_origin_is_served():
    # K8 only guards writes; a plain GET needs no Origin.
    with TestClient(app) as bare:
        response = bare.get("/api/v1/setup")

    assert response.status_code == 200
