def test_health_is_ok_when_database_answers(client):
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["X-Request-Id"]


def test_health_is_503_when_database_is_down(client, monkeypatch):
    monkeypatch.setattr("src.modules.health.router.database_is_up", lambda: False)

    response = client.get("/api/v1/health")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
    assert response.headers["X-Request-Id"]


def test_request_id_is_echoed_when_valid(client):
    response = client.get("/api/v1/health", headers={"X-Request-Id": "client-req-123"})

    assert response.headers["X-Request-Id"] == "client-req-123"


def test_request_id_is_regenerated_when_invalid(client):
    response = client.get(
        "/api/v1/health", headers={"X-Request-Id": "not a valid request id"}
    )

    assert response.headers["X-Request-Id"] != "not a valid request id"
    assert response.headers["X-Request-Id"]
