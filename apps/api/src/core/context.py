import re
from contextvars import ContextVar, Token
from dataclasses import dataclass
from uuid import UUID, uuid7

from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

REQUEST_ID_HEADER = "X-Request-Id"
SUPPORTED_LOCALES = ("vi", "en")
DEFAULT_LOCALE = "vi"

_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


@dataclass(slots=True, frozen=True)
class Actor:
    """Who is acting. Phase 0 always sees `system`; M1 fills it from the session."""

    actor_type: str = "system"
    actor_id: UUID | None = None


@dataclass(slots=True)
class RequestContext:
    request_id: str
    actor: Actor | None = None
    ip: str | None = None
    user_agent: str | None = None
    locale: str = DEFAULT_LOCALE


_current: ContextVar[RequestContext | None] = ContextVar(
    "kinet_request_context", default=None
)


def get_request_context() -> RequestContext | None:
    return _current.get()


def set_request_context(context: RequestContext) -> Token:
    """Bind a context from middleware, in the caller's own task.

    Code that runs in FastAPI's threadpool (sync dependencies and handlers) must
    not call this: it receives a *copy* of the contextvars state, so a token set
    there never reaches the service. Resolve the actor by mutating
    `get_request_context()` in place instead (K2).
    """
    return _current.set(context)


def reset_request_context(token: Token) -> None:
    _current.reset(token)


def current_request_id() -> str | None:
    context = _current.get()
    return context.request_id if context is not None else None


def new_request_id() -> str:
    return str(uuid7())


def clean_request_id(value: str | None) -> str | None:
    """Return the client request id when it is safe to echo, otherwise None."""
    if value is None:
        return None
    candidate = value.strip()
    if _REQUEST_ID_PATTERN.match(candidate):
        return candidate
    return None


def _client_ip(request: Request) -> str | None:
    # Proxy headers are handled by uvicorn's ProxyHeadersMiddleware, which only
    # trusts peers listed in FORWARDED_ALLOW_IPS. Never parse X-Forwarded-For
    # here: a direct client could forge the audit trail.
    if request.client is None:
        return None
    return request.client.host


def _locale_from_request(request: Request) -> str:
    header = request.headers.get("accept-language", "")
    for part in header.split(","):
        language = part.split(";", 1)[0].strip().lower()
        primary = language.split("-", 1)[0]
        if primary in SUPPORTED_LOCALES:
            return primary
    return DEFAULT_LOCALE


class RequestContextMiddleware:
    """Build a RequestContext per request and echo/normalize X-Request-Id.

    Raw ASGI rather than BaseHTTPMiddleware: the latter turns an app error
    after a 200 into a normal end-of-stream, making a truncated CSV look full.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope)
        request_id = (
            clean_request_id(request.headers.get(REQUEST_ID_HEADER)) or new_request_id()
        )
        context = RequestContext(
            request_id=request_id,
            actor=None,
            ip=_client_ip(request),
            user_agent=request.headers.get("user-agent"),
            locale=_locale_from_request(request),
        )
        # The state copy survives for exception handlers; the contextvar copy is
        # what service code reads while the request is being handled.
        request.state.request_id = request_id

        header_name = REQUEST_ID_HEADER.lower().encode("latin-1")
        header_value = request_id.encode("latin-1")

        async def send_with_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = [
                    (name, value)
                    for name, value in message.get("headers", [])
                    if name.lower() != header_name
                ] + [(header_name, header_value)]
                # Responses carry session data; a route may still set its own policy.
                if not any(name.lower() == b"cache-control" for name, _ in headers):
                    headers.append((b"cache-control", b"no-store"))
                message = {**message, "headers": headers}
            await send(message)

        token = set_request_context(context)
        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            reset_request_context(token)
