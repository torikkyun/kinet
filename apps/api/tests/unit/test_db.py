import asyncio
import json

import pytest
from anyio import to_thread
from fastapi import FastAPI

from src.core import db
from src.core.db import (
    DATABASE_MAX_OVERFLOW,
    DATABASE_POOL_SIZE,
    MAX_CONCURRENT_REQUESTS,
    SessionDep,
    engine,
    get_session,
)


def test_the_request_limit_leaves_one_connection_for_health():
    # /health queries the engine directly and takes no slot, so session-holding
    # requests stop one connection short of the pool.
    assert MAX_CONCURRENT_REQUESTS == DATABASE_POOL_SIZE + DATABASE_MAX_OVERFLOW - 1
    assert engine.pool.size() == DATABASE_POOL_SIZE


def test_session_dependency_runs_before_the_response_is_sent():
    dependency = SessionDep.__metadata__[0]

    assert dependency.dependency is get_session
    assert dependency.scope == "function"


def test_engine_hides_sql_parameters_in_logs():
    assert engine.hide_parameters is True


def _http_scope(method: str, path: str, body: bool = False) -> dict:
    headers = [(b"host", b"testserver")]
    if body:
        headers += [
            (b"content-type", b"application/json"),
            (b"content-length", b"500"),
            (b"origin", b"http://localhost:3101"),
        ]
    return {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": headers,
        "client": ("127.0.0.1", 40000),
        "server": ("testserver", 80),
    }


async def _empty_receive():
    return {"type": "http.request", "body": b"", "more_body": False}


async def _call(app, method: str, path: str) -> list[dict]:
    messages: list[dict] = []

    async def send(message):
        messages.append(message)

    await app(_http_scope(method, path), _empty_receive, send)
    return messages


def _status(messages: list[dict]) -> int:
    return next(m["status"] for m in messages if m["type"] == "http.response.start")


def _json(messages: list[dict]):
    body = b"".join(
        m.get("body", b"") for m in messages if m["type"] == "http.response.body"
    )
    return json.loads(body)


class _FakeSession:
    def __init__(self, events: list[str], commit_error: Exception | None = None):
        self.events = events
        self.commit_error = commit_error

    def commit(self) -> None:
        self.events.append("commit")
        if self.commit_error is not None:
            raise self.commit_error

    def rollback(self) -> None:
        self.events.append("rollback")

    def close(self) -> None:
        self.events.append("close")


def _fake_session_app(monkeypatch, events: list[str], commit_errors: list[Exception]):
    """A minimal app whose routes share one slot but use no real database."""

    def factory() -> _FakeSession:
        error = commit_errors.pop(0) if commit_errors else None
        return _FakeSession(events, error)

    monkeypatch.setattr(db, "SessionLocal", factory)
    started = asyncio.Event()
    gate = asyncio.Event()
    host = FastAPI()

    @host.get("/hold")
    async def hold(session: SessionDep):
        started.set()
        await gate.wait()
        return {"ok": True}

    @host.get("/once")
    async def once(session: SessionDep):
        events.append("once")
        return {"ok": True}

    @host.get("/boom")
    async def boom(session: SessionDep):
        events.append("boom")
        raise RuntimeError("route failed")

    @host.get("/threads")
    async def threads():
        limiter = to_thread.current_default_thread_limiter()
        return {"borrowed": limiter.statistics().borrowed_tokens}

    return host, started, gate


def test_a_request_over_the_limit_waits_without_taking_a_thread(monkeypatch):
    monkeypatch.setattr(db, "MAX_CONCURRENT_REQUESTS", 1)

    async def scenario() -> None:
        events: list[str] = []
        host, started, gate = _fake_session_app(monkeypatch, events, [])

        holder = asyncio.create_task(_call(host, "GET", "/hold"))
        await asyncio.wait_for(started.wait(), timeout=2)

        waiters = [asyncio.create_task(_call(host, "GET", "/once")) for _ in range(3)]
        await asyncio.sleep(0.05)
        assert [waiter.done() for waiter in waiters] == [False, False, False]

        # The three waiters are parked on the event loop, not in the threadpool.
        threads = _json(await _call(host, "GET", "/threads"))
        assert threads["borrowed"] == 0

        gate.set()
        results = await asyncio.wait_for(asyncio.gather(holder, *waiters), timeout=2)
        assert [_status(result) for result in results] == [200] * 4

    asyncio.run(scenario())


def test_a_route_error_releases_the_slot_after_rollback_and_close(monkeypatch):
    monkeypatch.setattr(db, "MAX_CONCURRENT_REQUESTS", 1)

    async def scenario() -> None:
        events: list[str] = []
        host, _, _ = _fake_session_app(monkeypatch, events, [])

        with pytest.raises(RuntimeError):
            await _call(host, "GET", "/boom")

        # If the slot leaked, this second request would never finish.
        await asyncio.wait_for(_call(host, "GET", "/once"), timeout=1)

        assert events == ["boom", "rollback", "close", "once", "commit", "close"]

    asyncio.run(scenario())


def test_a_commit_error_releases_the_slot_after_rollback_and_close(monkeypatch):
    monkeypatch.setattr(db, "MAX_CONCURRENT_REQUESTS", 1)

    async def scenario() -> None:
        events: list[str] = []
        host, _, _ = _fake_session_app(
            monkeypatch, events, [RuntimeError("commit failed")]
        )

        with pytest.raises(RuntimeError):
            await _call(host, "GET", "/once")

        await asyncio.wait_for(_call(host, "GET", "/once"), timeout=1)

        assert events == [
            "once",
            "commit",
            "rollback",
            "close",
            "once",
            "commit",
            "close",
        ]

    asyncio.run(scenario())


def test_a_request_whose_body_is_still_arriving_does_not_hold_a_slot(monkeypatch):
    """A client stalled inside its body must not occupy a connection slot.

    FastAPI reads the whole body before running dependencies, so the slot is
    taken only after the body has arrived. The probe must itself need a slot,
    otherwise it would pass even when the stalled body holds one: GET /setup
    opens a session. With the limit at 1, a slot taken before the body is read
    would leave the probe waiting, while the real design answers it (S1).
    """
    monkeypatch.setattr(db, "MAX_CONCURRENT_REQUESTS", 1)
    from src.main import app

    async def scenario() -> None:
        limit = db.MAX_CONCURRENT_REQUESTS
        arrived = [0]
        all_arrived = asyncio.Event()

        def stalled_receive():
            calls = 0

            async def receive():
                nonlocal calls
                calls += 1
                if calls == 1:
                    arrived[0] += 1
                    if arrived[0] == limit:
                        all_arrived.set()
                    return {"type": "http.request", "body": b"{", "more_body": True}
                await asyncio.Event().wait()

            return receive

        async def noop_send(message):
            return None

        stalled = [
            asyncio.create_task(
                app(
                    _http_scope("POST", "/api/v1/auth/login", body=True),
                    stalled_receive(),
                    noop_send,
                )
            )
            for _ in range(limit)
        ]
        try:
            await asyncio.wait_for(all_arrived.wait(), timeout=5)
            messages = await asyncio.wait_for(
                _call(app, "GET", "/api/v1/setup"), timeout=1
            )
            assert _status(messages) == 200
        finally:
            for task in stalled:
                task.cancel()
            await asyncio.gather(*stalled, return_exceptions=True)

    asyncio.run(scenario())
