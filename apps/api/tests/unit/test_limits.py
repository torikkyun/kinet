import asyncio
from contextlib import suppress

import pytest
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

from src.core import limits
from src.core.context import RequestContextMiddleware
from src.core.db import (
    DATABASE_MAX_OVERFLOW,
    DATABASE_POOL_SIZE,
    MAX_CONCURRENT_REQUESTS,
    engine,
)
from src.core.limits import ConcurrencyLimitMiddleware
from src.modules.access.deps import Public


async def _receive():
    return {"type": "http.request", "body": b"", "more_body": False}


async def _send(message):
    return None


def _scope() -> dict:
    return {"type": "http", "method": "GET", "path": "/", "headers": []}


def test_the_request_limit_is_the_engine_pool_capacity():
    assert MAX_CONCURRENT_REQUESTS == DATABASE_POOL_SIZE + DATABASE_MAX_OVERFLOW
    assert engine.pool.size() == DATABASE_POOL_SIZE


def test_non_http_scopes_pass_through_untouched():
    seen: list[str] = []

    async def inner(scope, receive, send):
        seen.append(scope["type"])

    asyncio.run(ConcurrencyLimitMiddleware(inner)({"type": "lifespan"}, _receive, None))

    assert seen == ["lifespan"]


def test_a_request_over_the_limit_waits_for_a_slot(monkeypatch):
    monkeypatch.setattr(limits, "MAX_CONCURRENT_REQUESTS", 1)

    async def scenario() -> None:
        entered: list[int] = []
        started = asyncio.Event()
        release = asyncio.Event()

        async def inner(scope, receive, send):
            entered.append(1)
            started.set()
            await release.wait()
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b""})

        middleware = ConcurrencyLimitMiddleware(inner)
        first = asyncio.create_task(middleware(_scope(), _receive, _send))
        await started.wait()
        second = asyncio.create_task(middleware(_scope(), _receive, _send))
        await asyncio.sleep(0.05)

        assert len(entered) == 1
        release.set()
        await asyncio.gather(first, second)
        assert len(entered) == 2

    asyncio.run(scenario())


def test_a_slot_is_released_when_the_app_raises(monkeypatch):
    monkeypatch.setattr(limits, "MAX_CONCURRENT_REQUESTS", 1)

    async def scenario() -> None:
        calls: list[int] = []

        async def inner(scope, receive, send):
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("boom")

        middleware = ConcurrencyLimitMiddleware(inner)
        with pytest.raises(RuntimeError):
            await middleware(_scope(), _receive, _send)

        # If the slot leaked, this call would wait forever.
        await asyncio.wait_for(middleware(_scope(), _receive, _send), timeout=1)
        assert len(calls) == 2

    asyncio.run(scenario())


def test_a_cancelled_request_releases_its_slot(monkeypatch):
    monkeypatch.setattr(limits, "MAX_CONCURRENT_REQUESTS", 1)

    async def scenario() -> None:
        entered: list[int] = []
        started = asyncio.Event()
        never = asyncio.Event()

        async def inner(scope, receive, send):
            entered.append(1)
            started.set()
            if len(entered) == 1:
                await never.wait()

        middleware = ConcurrencyLimitMiddleware(inner)
        first = asyncio.create_task(middleware(_scope(), _receive, _send))
        await started.wait()
        first.cancel()
        with suppress(asyncio.CancelledError):
            await first

        await asyncio.wait_for(middleware(_scope(), _receive, _send), timeout=1)
        assert len(entered) == 2

    asyncio.run(scenario())


def test_the_outermost_limit_keeps_cors_and_request_id_headers():
    host = FastAPI()
    host.add_middleware(RequestContextMiddleware)
    host.add_middleware(
        CORSMiddleware,
        allow_origins=["http://allowed"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    host.add_middleware(ConcurrencyLimitMiddleware)

    @host.get("/x", dependencies=[Depends(Public)])
    def x():
        return {"ok": True}

    with TestClient(host) as client:
        response = client.get(
            "/x", headers={"Origin": "http://allowed", "X-Request-Id": "limited-1"}
        )

    assert response.status_code == 200
    assert response.headers["X-Request-Id"] == "limited-1"
    assert response.headers["access-control-allow-origin"] == "http://allowed"
