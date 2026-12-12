"""Bound in-flight HTTP requests to the database connection pool (S1)."""

import asyncio

from starlette.types import ASGIApp, Receive, Scope, Send

from src.core.db import MAX_CONCURRENT_REQUESTS


class ConcurrencyLimitMiddleware:
    """Wait for a free slot before handing an HTTP request to the app.

    The limit equals the engine pool capacity. Without it, FastAPI's 40
    threadpool threads can all block on a 15-connection pool or on a row lock
    while holding a connection; the request that would release the connection
    then has no thread to run on, and the API hangs until the 30-second pool
    timeout. ``async with`` releases the slot on success, on an exception and on
    client-disconnect cancellation. Lifespan and other non-HTTP scopes pass
    through untouched.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self._loop: asyncio.AbstractEventLoop | None = None
        self._slots: asyncio.Semaphore | None = None

    def _semaphore(self) -> asyncio.Semaphore:
        # Test clients run the same app on a fresh event loop per client, and a
        # Semaphore binds to the loop where it first waits; recreate it on a
        # loop change instead of raising "bound to a different event loop".
        loop = asyncio.get_running_loop()
        if self._slots is None or self._loop is not loop:
            self._loop = loop
            self._slots = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)
        return self._slots

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        async with self._semaphore():
            await self.app(scope, receive, send)
