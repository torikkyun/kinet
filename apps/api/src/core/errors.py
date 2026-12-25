import logging
from enum import StrEnum
from typing import Any, Mapping

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from src.core.context import REQUEST_ID_HEADER, current_request_id, new_request_id

logger = logging.getLogger(__name__)


class ErrorCode(StrEnum):
    """Codes from docs/api-contract.md. Modules add their own codes here."""

    UNAUTHENTICATED = "UNAUTHENTICATED"
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    LOGIN_THROTTLED = "LOGIN_THROTTLED"
    RESEND_TOO_SOON = "RESEND_TOO_SOON"
    TOO_MANY_REQUESTS = "TOO_MANY_REQUESTS"
    FORBIDDEN = "FORBIDDEN"
    ORIGIN_FORBIDDEN = "ORIGIN_FORBIDDEN"
    SETUP_TOKEN_INVALID = "SETUP_TOKEN_INVALID"
    SELF_MODIFY_FORBIDDEN = "SELF_MODIFY_FORBIDDEN"
    ESCALATION_FORBIDDEN = "ESCALATION_FORBIDDEN"
    TOKEN_INVALID = "TOKEN_INVALID"
    NOT_FOUND = "NOT_FOUND"
    BAD_REQUEST = "BAD_REQUEST"
    METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED"
    ARCHIVED = "ARCHIVED"
    CONFLICT = "CONFLICT"
    SETUP_CLOSED = "SETUP_CLOSED"
    LAST_GODMODE = "LAST_GODMODE"
    ALREADY_MEMBER = "ALREADY_MEMBER"
    EMAIL_TAKEN = "EMAIL_TAKEN"
    SLUG_TAKEN = "SLUG_TAKEN"
    PROJECT_KEY_TAKEN = "PROJECT_KEY_TAKEN"
    ROLE_NAME_TAKEN = "ROLE_NAME_TAKEN"
    ROLE_IN_USE = "ROLE_IN_USE"
    WORK_ITEM_FIELD_FORBIDDEN = "WORK_ITEM_FIELD_FORBIDDEN"
    WORK_ITEM_STRUCTURE_INVALID = "WORK_ITEM_STRUCTURE_INVALID"
    ASSIGNEE_INVALID = "ASSIGNEE_INVALID"
    STATE_REQUIRED = "STATE_REQUIRED"
    STATE_NAME_TAKEN = "STATE_NAME_TAKEN"
    LABEL_NAME_TAKEN = "LABEL_NAME_TAKEN"
    SMTP_NOT_CONFIGURED = "SMTP_NOT_CONFIGURED"
    VALIDATION_FAILED = "VALIDATION_FAILED"
    GRANT_INVALID = "GRANT_INVALID"
    TEMPLATE_VARIABLE_UNKNOWN = "TEMPLATE_VARIABLE_UNKNOWN"
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"
    SMTP_SEND_FAILED = "SMTP_SEND_FAILED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


_DEFAULT_STATUS = {
    ErrorCode.UNAUTHENTICATED: 401,
    ErrorCode.INVALID_CREDENTIALS: 401,
    ErrorCode.LOGIN_THROTTLED: 429,
    ErrorCode.RESEND_TOO_SOON: 429,
    ErrorCode.TOO_MANY_REQUESTS: 429,
    ErrorCode.FORBIDDEN: 403,
    ErrorCode.ORIGIN_FORBIDDEN: 403,
    ErrorCode.SETUP_TOKEN_INVALID: 403,
    ErrorCode.SELF_MODIFY_FORBIDDEN: 403,
    ErrorCode.ESCALATION_FORBIDDEN: 403,
    ErrorCode.TOKEN_INVALID: 400,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.BAD_REQUEST: 400,
    ErrorCode.METHOD_NOT_ALLOWED: 405,
    ErrorCode.ARCHIVED: 409,
    ErrorCode.CONFLICT: 409,
    ErrorCode.SETUP_CLOSED: 409,
    ErrorCode.LAST_GODMODE: 409,
    ErrorCode.ALREADY_MEMBER: 409,
    ErrorCode.EMAIL_TAKEN: 409,
    ErrorCode.SLUG_TAKEN: 409,
    ErrorCode.PROJECT_KEY_TAKEN: 409,
    ErrorCode.ROLE_NAME_TAKEN: 409,
    ErrorCode.ROLE_IN_USE: 409,
    ErrorCode.WORK_ITEM_FIELD_FORBIDDEN: 403,
    ErrorCode.WORK_ITEM_STRUCTURE_INVALID: 409,
    ErrorCode.ASSIGNEE_INVALID: 409,
    ErrorCode.STATE_REQUIRED: 409,
    ErrorCode.STATE_NAME_TAKEN: 409,
    ErrorCode.LABEL_NAME_TAKEN: 409,
    ErrorCode.SMTP_NOT_CONFIGURED: 409,
    ErrorCode.VALIDATION_FAILED: 422,
    ErrorCode.GRANT_INVALID: 422,
    ErrorCode.TEMPLATE_VARIABLE_UNKNOWN: 422,
    ErrorCode.NOT_IMPLEMENTED: 501,
    ErrorCode.SMTP_SEND_FAILED: 502,
    ErrorCode.INTERNAL_ERROR: 500,
}

_STATUS_TO_CODE = {
    400: ErrorCode.BAD_REQUEST,
    401: ErrorCode.UNAUTHENTICATED,
    403: ErrorCode.FORBIDDEN,
    404: ErrorCode.NOT_FOUND,
    405: ErrorCode.METHOD_NOT_ALLOWED,
    409: ErrorCode.CONFLICT,
    422: ErrorCode.VALIDATION_FAILED,
}


class AppError(Exception):
    def __init__(
        self,
        code: ErrorCode,
        status: int | None = None,
        params: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(code.value)
        self.code = code
        self.status = status if status is not None else _DEFAULT_STATUS[code]
        self.params = dict(params or {})


def status_for(code: ErrorCode) -> int:
    """The contract status for a code, for handlers that build a response directly."""
    return _DEFAULT_STATUS[code]


def request_id_from(request: Request) -> str:
    return (
        getattr(request.state, "request_id", None)
        or current_request_id()
        or new_request_id()
    )


def error_response(
    request: Request,
    *,
    status: int,
    code: ErrorCode,
    params: Mapping[str, Any] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    request_id = request_id_from(request)
    response_headers = dict(headers or {})
    response_headers[REQUEST_ID_HEADER] = request_id
    return JSONResponse(
        status_code=status,
        content={
            "error": {
                "code": code.value,
                "params": dict(params or {}),
                "request_id": request_id,
            }
        },
        headers=response_headers,
    )


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return error_response(request, status=exc.status, code=exc.code, params=exc.params)


async def validation_error_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    errors = [
        {"loc": list(error.get("loc", ())), "type": str(error.get("type", ""))}
        for error in exc.errors()
    ]
    return error_response(
        request,
        status=422,
        code=ErrorCode.VALIDATION_FAILED,
        params={"errors": errors},
    )


async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    code = _STATUS_TO_CODE.get(exc.status_code)
    if code is None:
        code = (
            ErrorCode.BAD_REQUEST if exc.status_code < 500 else ErrorCode.INTERNAL_ERROR
        )
    return error_response(
        request, status=exc.status_code, code=code, headers=exc.headers
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    # Log the detail, never return it. The context copy is explicit because the
    # contextvar may already be reset when ServerErrorMiddleware runs.
    logger.exception(
        "unhandled error",
        exc_info=exc,
        extra={"context": {"request_id": request_id_from(request)}},
    )
    return error_response(request, status=500, code=ErrorCode.INTERNAL_ERROR)


class UnhandledErrorMiddleware:
    """Catch unexpected errors inside CORS and RequestContextMiddleware.

    Without this layer Starlette's ServerErrorMiddleware handles them outside
    both, so the response loses CORS headers and the log loses the request id.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive)
        response_started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception as exc:
            if response_started:
                raise
            response = await unhandled_exception_handler(request, exc)
            await response(scope, receive, send)


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
