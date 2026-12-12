"""CSRF guard: every state-changing request needs an allowed `Origin` (K8)."""

from starlette.datastructures import Headers
from starlette.requests import Request
from starlette.types import ASGIApp, Receive, Scope, Send

from src.core.config import settings
from src.core.errors import ErrorCode, error_response

WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def allowed_origins() -> frozenset[str]:
    """The origins a browser is allowed to mutate from: PUBLIC_URL and CORS_ORIGINS."""
    # Scheme and host are case-insensitive and browsers send them lowercased, so
    # a mixed-case PUBLIC_URL must not reject every write (S6).
    return frozenset(
        origin.rstrip("/").lower()
        for origin in (settings.public_url, *settings.cors_origins)
        if origin
    )


class OriginMiddleware:
    """Reject writes whose `Origin` is missing or not configured.

    A missing header is rejected as well: a browser always sends `Origin` on a
    cross-site or same-site write, so its absence is not a trusted caller.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in WRITE_METHODS:
            await self.app(scope, receive, send)
            return

        origin = Headers(scope=scope).get("origin")
        if origin is not None and origin.rstrip("/").lower() in allowed_origins():
            await self.app(scope, receive, send)
            return

        response = error_response(
            Request(scope), status=403, code=ErrorCode.ORIGIN_FORBIDDEN
        )
        await response(scope, receive, send)
