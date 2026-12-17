from datetime import UTC, datetime, timedelta

from tests.integration.test_audit_read import _audit, _session_user, _world


def test_request_records_are_reachable(client, db_session):
    _, workspace, _ = _world(client, db_session)
    slug = workspace["slug"]
    role = client.post(
        f"/api/v1/workspaces/{slug}/roles", json={"name": "Grants"}
    ).json()
    response = client.put(
        f"/api/v1/workspaces/{slug}/roles/{role['id']}/grants",
        json={
            "grants": [
                {"resource": "project", "action": "read"},
                {"resource": "member", "action": "read"},
                {"resource": "audit_log", "action": "read"},
            ]
        },
    )
    assert response.status_code == 200
    request_id = response.headers["x-request-id"]

    page = client.get(
        f"/api/v1/workspaces/{slug}/audit-logs",
        params={"resource_type": "role_grant", "limit": 1},
    ).json()
    assert page["items"][0]["request_id"] == request_id
    records = client.get(
        f"/api/v1/workspaces/{slug}/audit-logs",
        params={"request_id": request_id},
    ).json()["items"]

    assert len(records) == 3
    assert {item["request_count"] for item in records} == {3}
    assert {item["resource_type"] for item in records} == {"role_grant"}


def test_limit_counts_requests_and_never_splits_a_group(client, db_session):
    _, workspace, _ = _world(client, db_session)
    actor, _ = _session_user(db_session, name="Grouped audit actor")
    start = datetime(2026, 3, 1, tzinfo=UTC)
    rows = [
        _audit(
            db_session,
            actor_id=actor.id,
            workspace_id=workspace["id"],
            request_id=request_id,
            occurred_at=start + timedelta(seconds=second),
        )
        for request_id, seconds in (("older", (1, 2)), ("newer", (3, 4)))
        for second in seconds
    ]
    params = {
        "workspace": workspace["slug"],
        "actor_id": str(actor.id),
        "limit": 1,
    }

    first = client.get("/api/v1/audit-logs", params=params)
    assert first.status_code == 200
    first_body = first.json()
    assert {item["request_id"] for item in first_body["items"]} == {"newer"}
    assert {item["request_count"] for item in first_body["items"]} == {2}
    assert first_body["next_cursor"]

    second = client.get(
        "/api/v1/audit-logs",
        params={**params, "cursor": first_body["next_cursor"]},
    )
    assert second.status_code == 200
    second_body = second.json()
    assert {item["request_id"] for item in second_body["items"]} == {"older"}
    assert {item["request_count"] for item in second_body["items"]} == {2}
    assert second_body["next_cursor"] is None

    page_ids = [
        item["id"] for page in (first_body, second_body) for item in page["items"]
    ]
    assert len(page_ids) == len(set(page_ids)) == len(rows)
    assert set(page_ids) == {str(row.id) for row in rows}
