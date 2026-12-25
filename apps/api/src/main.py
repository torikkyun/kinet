from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.core.config import settings
from src.core.context import RequestContextMiddleware
from src.core.errors import UnhandledErrorMiddleware, register_exception_handlers
from src.core.logging import configure_logging
from src.core.origin import OriginMiddleware
from src.modules.access.router import router as access_router
from src.modules.audit.router import router as audit_router
from src.modules.health.router import router as health_router
from src.modules.identity.router import router as identity_router
from src.modules.instance.router import router as instance_router
from src.modules.work_items.router import router as work_items_router
from src.modules.workspaces.router import router as workspaces_router

# FastAPI documents its own HTTPValidationError shape, but every error goes
# through core/errors.py. Keep the generated contract honest.
_VALIDATION_ERROR_SCHEMA = {
    "type": "object",
    "required": ["error"],
    "properties": {
        "error": {
            "type": "object",
            "required": ["code", "params", "request_id"],
            "properties": {
                "code": {"type": "string"},
                "params": {"type": "object", "additionalProperties": True},
                "request_id": {"type": "string"},
            },
        }
    },
}


def _document_error_responses(schema: dict) -> dict:
    for methods in schema.get("paths", {}).values():
        for operation in methods.values():
            if not isinstance(operation, dict):
                continue
            responses = operation.get("responses", {})
            if "422" in responses:
                responses["422"] = {
                    "description": "Validation failed",
                    "content": {
                        "application/json": {"schema": _VALIDATION_ERROR_SCHEMA}
                    },
                }
    return schema


def create_app() -> FastAPI:
    configure_logging(settings.log_level)
    app = FastAPI(title="Kinet API")

    # Added in this order so execution is CORS -> RequestContext -> Origin ->
    # UnhandledError -> app: an Origin rejection still gets CORS headers and an
    # X-Request-Id, and a 500 still gets both too.
    app.add_middleware(UnhandledErrorMiddleware)
    app.add_middleware(OriginMiddleware)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    # The database pool limit lives in core/db.py: get_session holds one slot
    # while its session is checked out, after FastAPI has read the request body.
    # A middleware here would take the slot before the body arrives and let
    # slow clients starve every request.
    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(access_router)
    app.include_router(identity_router)
    app.include_router(workspaces_router)
    app.include_router(work_items_router)
    app.include_router(instance_router)
    app.include_router(audit_router)

    base_openapi = app.openapi

    def openapi() -> dict:
        return _document_error_responses(base_openapi())

    app.openapi = openapi
    return app


app = create_app()
