import asyncio
import codecs
import contextlib
import csv
import io
import json
import socket
import threading
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from uuid import UUID, uuid4

import pytest
import uvicorn

from src.core.db import SessionLocal, engine
from src.main import create_app
from src.modules.access.deps import CurrentUser
from src.modules.audit import service as audit_service
from src.modules.audit.models import AuditLog
from src.modules.audit.schemas import AuditFilters
from src.modules.identity.models import AppUser
from src.modules.workspaces.models import WorkspaceMembership
from tests.integration.test_audit_read import (
    _audit,
    _member,
    _role,
    _session_for,
    _session_user,
    _set_override,
    _set_workspace_role,
    _world,
)

# After every row the API writes while setting up a test, so a filter starting
# here selects only the rows the test plants.
FUTURE = datetime(2030, 1, 1, tzinfo=UTC)


@contextlib.contextmanager
def _serving_on_a_free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(16)
    port = sock.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(),
            host="127.0.0.1",
            port=port,
            log_level="critical",
            access_log=False,
            lifespan="off",
        )
    )
    thread = threading.Thread(
        target=server.run, kwargs={"sockets": [sock]}, daemon=True
    )
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started:
            if not thread.is_alive():
                raise RuntimeError("uvicorn stopped before accepting connections")
            if time.monotonic() >= deadline:
                raise TimeoutError("uvicorn did not start within 10 seconds")
            time.sleep(0.02)
        yield port
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        if thread.is_alive():
            server.force_exit = True
            thread.join(timeout=5)
        sock.close()


def _raw_get(port: int, path: str, token: str) -> bytes:
    request = (
        f"GET {path} HTTP/1.1\r\n"
        f"Host: 127.0.0.1:{port}\r\n"
        f"Cookie: kinet_session={token}\r\n"
        "Connection: close\r\n"
        "\r\n"
    ).encode("ascii")
    received = bytearray()
    with socket.create_connection(("127.0.0.1", port), timeout=10) as connection:
        connection.settimeout(10)
        connection.sendall(request)
        while True:
            chunk = connection.recv(65536)
            if not chunk:
                break
            received.extend(chunk)
    return bytes(received)


def _append(
    session,
    *,
    actor_id=None,
    workspace_id=None,
    project_id=None,
    resource_type="workspace",
    resource_id=None,
    request_id=None,
    user_agent=None,
):
    row = AuditLog(
        actor_type="user",
        actor_id=actor_id,
        workspace_id=workspace_id,
        project_id=project_id,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        action="update",
        changes={},
        occurred_at=FUTURE,
        request_id=request_id,
        user_agent=user_agent,
    )
    session.add(row)
    session.commit()
    return row


def _csv_rows(response) -> list[dict[str, str]]:
    assert response.status_code == 200
    text = response.content.decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(text)))


def _json_ids(client, path: str, params: dict) -> list[str]:
    ids: list[str] = []
    cursor = None
    while True:
        query = dict(params, limit=200)
        if cursor is not None:
            query["cursor"] = cursor
        response = client.get(path, params=query)
        assert response.status_code == 200
        body = response.json()
        ids.extend(item["id"] for item in body["items"])
        cursor = body["next_cursor"]
        if cursor is None:
            return ids


def _world_with_auditors(client, db_session):
    god, workspace, project = _world(client, db_session)
    slug = workspace["slug"]
    other_project = client.post(
        f"/api/v1/workspaces/{slug}/projects",
        json={"key": "OTH", "name": "Other"},
    ).json()
    workspace_auditor = _role(
        client, slug, "Workspace auditor", [("audit_log", "read")]
    )
    project_auditor = _role(
        client,
        slug,
        "Project auditor",
        [("audit_log", "read"), ("project", "read")],
    )
    workspace_user = _member(db_session, workspace["id"])
    project_user = _member(db_session, workspace["id"])
    outsider = _member(db_session, workspace["id"])
    _set_workspace_role(client, slug, workspace_user.id, workspace_auditor)
    _set_workspace_role(client, slug, project_user.id, None)
    _set_override(client, slug, "KIN", project_user.id, project_auditor)
    return {
        "god": god,
        "workspace": workspace,
        "project": project,
        "other_project": other_project,
        "workspace_user": workspace_user,
        "project_user": project_user,
        "outsider": outsider,
    }


def test_csv_ids_match_the_paged_json_list_for_every_filter_and_caller(
    client, db_session
):
    world = _world_with_auditors(client, db_session)
    workspace = world["workspace"]
    slug = workspace["slug"]
    start = datetime(2026, 4, 1, tzinfo=UTC)
    _audit(
        db_session,
        actor_id=world["god"].id,
        workspace_id=workspace["id"],
        request_id="csv-ws",
        occurred_at=start,
    )
    _audit(
        db_session,
        actor_id=world["god"].id,
        workspace_id=workspace["id"],
        project_id=world["project"]["id"],
        resource_type="project",
        resource_id=world["project"]["id"],
        request_id="csv-kin",
        occurred_at=start + timedelta(seconds=1),
    )
    _audit(
        db_session,
        actor_id=world["god"].id,
        workspace_id=workspace["id"],
        project_id=world["other_project"]["id"],
        resource_type="project",
        resource_id=world["other_project"]["id"],
        request_id="csv-oth",
        occurred_at=start + timedelta(seconds=2),
    )
    _audit(
        db_session,
        actor_type="system",
        workspace_id=workspace["id"],
        request_id="csv-system",
        occurred_at=start + timedelta(seconds=3),
    )
    _audit(
        db_session,
        actor_type="system",
        resource_type="instance_settings",
        resource_id="1",
        request_id="csv-instance",
        occurred_at=start + timedelta(seconds=4),
    )

    filters = (
        {},
        {"resource_type": "project"},
        {"project": "KIN"},
        {"actor_type": "system"},
        {
            "occurred_from": start.isoformat(),
            "occurred_to": (start + timedelta(seconds=1)).isoformat(),
        },
        {"request_id": "csv-kin"},
    )
    callers = (
        (world["god"], False),
        (world["workspace_user"], False),
        (world["project_user"], False),
        (world["outsider"], True),
    )
    for user, denied in callers:
        client.cookies.set("kinet_session", _session_for(db_session, user))
        for params in filters:
            csv_response = client.get(
                f"/api/v1/workspaces/{slug}/audit-logs.csv", params=params
            )
            if denied:
                assert csv_response.status_code == 404
                continue
            csv_ids = [row["id"] for row in _csv_rows(csv_response)]
            assert sorted(csv_ids) == sorted(
                _json_ids(client, f"/api/v1/workspaces/{slug}/audit-logs", params)
            )

    client.cookies.set("kinet_session", _session_for(db_session, world["god"]))
    for params in (
        {},
        {"instance_only": True},
        {"workspace": slug},
        {"resource_type": "project", "workspace": slug},
    ):
        csv_ids = [
            row["id"]
            for row in _csv_rows(client.get("/api/v1/audit-logs.csv", params=params))
        ]
        assert sorted(csv_ids) == sorted(
            _json_ids(client, "/api/v1/audit-logs", params)
        )


def test_csv_batches_cover_every_row_once_even_with_tied_timestamps(
    client, db_session, monkeypatch
):
    monkeypatch.setattr(audit_service, "CSV_BATCH_SIZE", 2)
    god, workspace, _ = _world(client, db_session)
    rows = [
        _audit(
            db_session,
            actor_id=god.id,
            workspace_id=workspace["id"],
            request_id=f"batch-{index}",
            occurred_at=FUTURE + timedelta(seconds=index // 2),
        )
        for index in range(7)
    ]

    response = client.get(
        f"/api/v1/workspaces/{workspace['slug']}/audit-logs.csv",
        params={"occurred_from": FUTURE.isoformat()},
    )
    ids = [row["id"] for row in _csv_rows(response)]
    assert len(ids) == len(set(ids)) == len(rows)
    assert set(ids) == {str(row.id) for row in rows}


def test_a_revoked_grant_stops_every_later_batch(client, db_session, monkeypatch):
    monkeypatch.setattr(audit_service, "CSV_BATCH_SIZE", 2)
    god, workspace, _ = _world(client, db_session)
    auditor = _role(client, workspace["slug"], "Auditor", [("audit_log", "read")])
    member = _member(db_session, workspace["id"], role_id=auditor)
    for index in range(5):
        _audit(
            db_session,
            actor_id=god.id,
            workspace_id=workspace["id"],
            request_id=f"revoke-{index}",
            occurred_at=FUTURE + timedelta(seconds=index),
        )
    actor = CurrentUser(id=member.id, is_godmode=False)

    async def drive():
        with SessionLocal() as session:
            stream = audit_service.workspace_audit_csv(
                session,
                actor,
                workspace["slug"],
                AuditFilters(occurred_from=FUTURE),
            )
        first = await stream.__anext__()
        with SessionLocal() as session:
            membership = session.get(WorkspaceMembership, (member.id, workspace["id"]))
            membership.role_id = None
            session.commit()
        with pytest.raises(StopAsyncIteration):
            await stream.__anext__()
        return first

    first = asyncio.run(drive())
    rows = list(csv.reader(io.StringIO(first.decode("utf-8-sig"))))
    assert len(rows) == 3  # header plus one full batch


def _first_batch_after_user_change(client, db_session, monkeypatch, change):
    monkeypatch.setattr(audit_service, "CSV_BATCH_SIZE", 2)
    god, workspace, _ = _world(client, db_session)
    for index in range(5):
        _audit(
            db_session,
            actor_id=god.id,
            workspace_id=workspace["id"],
            request_id=f"caller-{index}",
            occurred_at=FUTURE + timedelta(seconds=index),
        )
    actor = CurrentUser(id=god.id, is_godmode=True)

    async def drive():
        with SessionLocal() as session:
            stream = audit_service.workspace_audit_csv(
                session,
                actor,
                workspace["slug"],
                AuditFilters(occurred_from=FUTURE),
            )
        first = await stream.__anext__()
        with SessionLocal() as session:
            user = session.get(AppUser, god.id)
            change(user)
            session.add(user)
            session.commit()
        with pytest.raises(RuntimeError):
            await stream.__anext__()
        return first

    first = asyncio.run(drive())
    return list(csv.reader(io.StringIO(first.decode("utf-8-sig"))))


def test_lowering_godmode_between_batches_stops_the_export(
    client, db_session, monkeypatch
):
    rows = _first_batch_after_user_change(
        client, db_session, monkeypatch, lambda user: setattr(user, "is_godmode", False)
    )
    assert len(rows) == 3  # header plus one full batch


def test_disabling_the_user_between_batches_stops_the_export(
    client, db_session, monkeypatch
):
    rows = _first_batch_after_user_change(
        client,
        db_session,
        monkeypatch,
        lambda user: setattr(user, "status", "disabled"),
    )
    assert len(rows) == 3  # header plus one full batch


def test_a_later_batch_error_breaks_the_response(client, db_session, monkeypatch):
    monkeypatch.setattr(audit_service, "CSV_BATCH_SIZE", 1)
    god, workspace, _ = _world(client, db_session)
    for index in range(3):
        _audit(
            db_session,
            actor_id=god.id,
            workspace_id=workspace["id"],
            request_id=f"broken-{index}",
        )

    def fail(*_args):
        raise RuntimeError("later batch failed")

    monkeypatch.setattr(audit_service, "_csv_page_in_new_session", fail)
    with pytest.raises(RuntimeError):
        client.get(f"/api/v1/workspaces/{workspace['slug']}/audit-logs.csv")


def test_a_complete_csv_export_ends_with_the_chunk_terminator(
    client, db_session, monkeypatch
):
    monkeypatch.setattr(audit_service, "CSV_BATCH_SIZE", 1)
    god, workspace, _ = _world(client, db_session)
    for index in range(3):
        _audit(
            db_session,
            actor_id=god.id,
            workspace_id=workspace["id"],
            request_id=f"wire-ok-{index}",
            occurred_at=FUTURE + timedelta(seconds=index),
        )
    token = _session_for(db_session, god)
    query = urlencode({"occurred_from": FUTURE.isoformat()})
    path = f"/api/v1/workspaces/{workspace['slug']}/audit-logs.csv?{query}"

    with _serving_on_a_free_port() as port:
        raw = _raw_get(port, path, token)

    assert raw.startswith(b"HTTP/1.1 200")
    assert b"transfer-encoding: chunked" in raw.lower()
    for index in range(3):
        assert f"wire-ok-{index}".encode() in raw
    assert raw.endswith(b"0\r\n\r\n")


def test_a_later_batch_error_breaks_the_real_http_connection(
    client, db_session, monkeypatch
):
    monkeypatch.setattr(audit_service, "CSV_BATCH_SIZE", 1)
    god, workspace, _ = _world(client, db_session)
    for index in range(3):
        _audit(
            db_session,
            actor_id=god.id,
            workspace_id=workspace["id"],
            request_id=f"wire-fail-{index}",
            occurred_at=FUTURE + timedelta(seconds=index),
        )
    token = _session_for(db_session, god)
    query = urlencode({"occurred_from": FUTURE.isoformat()})
    path = f"/api/v1/workspaces/{workspace['slug']}/audit-logs.csv?{query}"

    def fail(*_args):
        raise RuntimeError("later batch failed")

    monkeypatch.setattr(audit_service, "_csv_page_in_new_session", fail)
    with _serving_on_a_free_port() as port:
        raw = _raw_get(port, path, token)

    assert raw.startswith(b"HTTP/1.1 200")
    assert b"transfer-encoding: chunked" in raw.lower()
    assert b"wire-fail-2" in raw
    assert not raw.endswith(b"0\r\n\r\n")


def test_a_client_disconnect_holds_the_slot_until_the_batch_thread_finishes(
    client, db_session, monkeypatch
):
    monkeypatch.setattr(audit_service, "CSV_BATCH_SIZE", 1)
    god, workspace, _ = _world(client, db_session)
    for index in range(3):
        _audit(
            db_session,
            actor_id=god.id,
            workspace_id=workspace["id"],
            request_id=f"cancel-{index}",
            occurred_at=FUTURE + timedelta(seconds=index),
        )
    token = _session_for(db_session, god)
    query = urlencode({"occurred_from": FUTURE.isoformat()})
    path = f"/api/v1/workspaces/{workspace['slug']}/audit-logs.csv?{query}"

    batch_started = threading.Event()
    release_batch = threading.Event()
    slot_entered = threading.Event()
    slot_released = threading.Event()
    original_slot = audit_service._connection_slot

    @contextlib.asynccontextmanager
    async def tracked_slot():
        try:
            async with original_slot():
                slot_entered.set()
                yield
        finally:
            slot_released.set()

    def blocking_page(*_args):
        batch_started.set()
        if not release_batch.wait(timeout=10):
            raise TimeoutError("test did not release the batch thread")
        return b"later-batch", None

    monkeypatch.setattr(audit_service, "_connection_slot", tracked_slot)
    monkeypatch.setattr(audit_service, "_csv_page_in_new_session", blocking_page)

    try:
        with _serving_on_a_free_port() as port:
            connection = socket.create_connection(("127.0.0.1", port), timeout=10)
            try:
                connection.settimeout(10)
                connection.sendall(
                    (
                        f"GET {path} HTTP/1.1\r\n"
                        f"Host: 127.0.0.1:{port}\r\n"
                        f"Cookie: kinet_session={token}\r\n"
                        "Connection: close\r\n"
                        "\r\n"
                    ).encode("ascii")
                )
                received = bytearray()
                while b"cancel-2" not in received:
                    chunk = connection.recv(65536)
                    assert chunk, "connection closed before the first batch arrived"
                    received.extend(chunk)
                assert batch_started.wait(timeout=10)
                assert slot_entered.is_set()
            finally:
                connection.close()

            assert not slot_released.wait(timeout=1.0)
            release_batch.set()
            assert slot_released.wait(timeout=10)
    finally:
        release_batch.set()


def test_streaming_holds_no_connection_between_batches(client, db_session, monkeypatch):
    monkeypatch.setattr(audit_service, "CSV_BATCH_SIZE", 2)
    god, workspace, _ = _world(client, db_session)
    for index in range(5):
        _audit(
            db_session,
            actor_id=god.id,
            workspace_id=workspace["id"],
            request_id=f"pool-{index}",
            occurred_at=FUTURE + timedelta(seconds=index),
        )
    actor = CurrentUser(id=god.id, is_godmode=True)

    async def drive():
        with SessionLocal() as session:
            stream = audit_service.workspace_audit_csv(
                session,
                actor,
                workspace["slug"],
                AuditFilters(occurred_from=FUTURE),
            )
        baseline = engine.pool.checkedout()
        chunks = 0
        async for _chunk in stream:
            assert engine.pool.checkedout() == baseline
            chunks += 1
        return chunks

    assert asyncio.run(drive()) == 3


@pytest.mark.parametrize("leading", ["=", "+", "-", "@", "\t", "\r", "\n"])
def test_every_formula_start_is_prefixed(client, db_session, leading):
    _, workspace, _ = _world(client, db_session)
    actor, _ = _session_user(db_session, name=f"{leading}Actor")
    _append(
        db_session,
        actor_id=actor.id,
        workspace_id=workspace["id"],
        request_id=f"{leading}request",
        user_agent=f"{leading}cmd",
    )

    rows = _csv_rows(
        client.get(
            f"/api/v1/workspaces/{workspace['slug']}/audit-logs.csv",
            params={"occurred_from": FUTURE.isoformat()},
        )
    )
    assert rows[0]["actor_name"] == "'" + f"{leading}Actor"
    assert rows[0]["request_id"] == "'" + f"{leading}request"
    assert rows[0]["user_agent"] == "'" + f"{leading}cmd"


_CHROME_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


@pytest.mark.parametrize(
    ("agent", "expected"),
    [
        ("x;=1+1", "x;'=1+1"),
        ('x;"=1+1";y', 'x;"\'=1+1";y'),
        ("x; =1+1", "x; '=1+1"),
        ("x;\t-1", "x;\t'-1"),
        (_CHROME_AGENT, _CHROME_AGENT),
    ],
)
def test_a_formula_after_a_semicolon_is_prefixed_for_excel(
    client, db_session, agent, expected
):
    _, workspace, _ = _world(client, db_session)
    actor, _ = _session_user(db_session, name="Semicolon")
    _append(
        db_session, actor_id=actor.id, workspace_id=workspace["id"], user_agent=agent
    )

    response = client.get(
        f"/api/v1/workspaces/{workspace['slug']}/audit-logs.csv",
        params={"occurred_from": FUTURE.isoformat()},
    )

    assert _csv_rows(response)[0]["user_agent"] == expected
    text = response.content.decode("utf-8-sig")
    for delimiter in (",", ";"):
        cells = [
            cell
            for row in csv.reader(io.StringIO(text), delimiter=delimiter)
            for cell in row
        ]
        assert not any(cell.startswith(("=", "+", "-", "@")) for cell in cells)


def test_resource_and_actor_names_follow_the_resource_type(client, db_session):
    god, workspace, project = _world(client, db_session)
    slug = workspace["slug"]
    role_id = _role(client, slug, "Người xem", [("audit_log", "read")])
    source, _ = _session_user(db_session, name="Nguyễn Văn A")
    member = _member(
        db_session, workspace["id"], role_id=UUID(role_id), name="Thành viên"
    )
    _append(
        db_session,
        actor_id=source.id,
        workspace_id=workspace["id"],
        resource_type="user",
        resource_id=str(source.id),
        request_id="name-user",
    )
    _append(
        db_session,
        actor_id=source.id,
        workspace_id=workspace["id"],
        resource_type="workspace_membership",
        resource_id=str(member.id),
        request_id="name-membership",
    )
    _append(
        db_session,
        actor_id=source.id,
        workspace_id=workspace["id"],
        project_id=project["id"],
        resource_type="project",
        resource_id=project["id"],
        request_id="name-project",
    )
    _append(
        db_session,
        actor_id=source.id,
        workspace_id=workspace["id"],
        resource_type="role_grant",
        resource_id=f"{role_id}:audit_log:read",
        request_id="name-grant",
    )
    _append(
        db_session,
        workspace_id=workspace["id"],
        resource_type="instance_settings",
        resource_id="1",
        request_id="name-other",
    )

    exported = _csv_rows(
        client.get(
            f"/api/v1/workspaces/{slug}/audit-logs.csv",
            params={"occurred_from": FUTURE.isoformat()},
        )
    )
    by_request = {row["request_id"]: row for row in exported}
    assert by_request["name-user"]["actor_name"] == "Nguyễn Văn A"
    assert by_request["name-user"]["resource_name"] == "Nguyễn Văn A"
    assert by_request["name-membership"]["resource_name"] == "Thành viên"
    assert by_request["name-project"]["resource_name"] == "Kinet"
    assert by_request["name-project"]["project_name"] == "Kinet"
    assert by_request["name-grant"]["resource_name"] == "Người xem"
    assert by_request["name-other"]["resource_name"] == ""
    assert by_request["name-other"]["project_id"] == ""

    system_row = _audit(
        db_session,
        actor_type="system",
        workspace_id=workspace["id"],
        request_id="name-system",
        occurred_at=FUTURE + timedelta(seconds=5),
    )
    exported = _csv_rows(
        client.get(
            f"/api/v1/workspaces/{slug}/audit-logs.csv",
            params={"occurred_from": FUTURE.isoformat(), "request_id": "name-system"},
        )
    )
    assert exported[0]["id"] == str(system_row.id)
    assert exported[0]["actor_name"] == "System"
    assert exported[0]["actor_id"] == ""
    assert exported[0]["changes"] == "{}"
    assert exported[0]["occurred_at"] == (FUTURE + timedelta(seconds=5)).isoformat()


def test_names_round_trip_through_csv_reader(client, db_session):
    _, workspace, _ = _world(client, db_session)
    name = 'Nguyễn "An", Jr.\nDòng hai'
    actor, _ = _session_user(db_session, name=name)
    _audit(
        db_session,
        actor_id=actor.id,
        workspace_id=workspace["id"],
        request_id="round-trip",
    )
    rows = _csv_rows(
        client.get(
            f"/api/v1/workspaces/{workspace['slug']}/audit-logs.csv",
            params={"request_id": "round-trip"},
        )
    )
    assert rows[0]["actor_name"] == name
    assert rows[0]["workspace_name"] == "Audit Team"


def test_bom_appears_once_and_an_empty_export_keeps_the_header(client, db_session):
    _, workspace, _ = _world(client, db_session)
    response = client.get(
        f"/api/v1/workspaces/{workspace['slug']}/audit-logs.csv",
        params={"request_id": "no-such-request"},
    )
    assert response.status_code == 200
    assert response.content.startswith(codecs.BOM_UTF8)
    assert codecs.BOM_UTF8 not in response.content[3:]
    rows = _csv_rows(response)
    assert rows == []
    assert response.content.decode("utf-8-sig").splitlines()[0] == ",".join(
        audit_service.CSV_COLUMNS
    )


def test_sensitive_values_never_reach_the_csv(client, db_session):
    _, workspace, _ = _world(client, db_session)
    response = client.put(
        "/api/v1/instance/smtp",
        json={
            "host": "smtp.example.com",
            "port": 587,
            "username": "mailer",
            "password": "hunter2-secret",
            "from_address": "mailer@example.com",
            "from_name": "Mailer",
            "use_tls": True,
        },
    )
    assert response.status_code == 200

    csv_response = client.get(
        "/api/v1/audit-logs.csv", params={"resource_type": "smtp_settings"}
    )
    rows = _csv_rows(csv_response)
    assert rows
    assert "hunter2-secret" not in csv_response.text
    for row in rows:
        changes = json.loads(row["changes"])
        assert "password" not in changes
        assert "hunter2-secret" not in row["changes"]
    assert rows[0]["resource_name"] == ""


def test_godmode_project_filter_requires_a_workspace(client, db_session):
    _world(client, db_session)
    response = client.get("/api/v1/audit-logs.csv", params={"project": "KIN"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"


def test_csv_response_headers(client, db_session):
    _, workspace, _ = _world(client, db_session)
    slug = workspace["slug"]
    workspace_csv = client.get(f"/api/v1/workspaces/{slug}/audit-logs.csv")
    assert workspace_csv.status_code == 200
    assert workspace_csv.headers["content-type"] == "text/csv; charset=utf-8"
    assert (
        workspace_csv.headers["content-disposition"]
        == f'attachment; filename="audit-{slug}.csv"'
    )
    assert workspace_csv.headers["cache-control"] == "no-store"

    instance_csv = client.get("/api/v1/audit-logs.csv")
    assert instance_csv.status_code == 200
    assert (
        instance_csv.headers["content-disposition"]
        == 'attachment; filename="audit-instance.csv"'
    )


def test_csv_writes_the_id_when_a_name_is_missing(client, db_session):
    _, workspace, _ = _world(client, db_session)
    missing = str(uuid4())
    _audit(
        db_session,
        workspace_id=workspace["id"],
        resource_type="role",
        resource_id=missing,
        request_id="csv-orphan-role",
    )

    response = client.get(
        f"/api/v1/workspaces/{workspace['slug']}/audit-logs.csv",
        params={"request_id": "csv-orphan-role"},
    )

    assert response.status_code == 200
    rows = _csv_rows(response)
    assert len(rows) == 1
    assert rows[0]["resource_name"] == missing
