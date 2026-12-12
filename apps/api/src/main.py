from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.core.config import settings
from src.core.context import RequestContextMiddleware
from src.core.errors import UnhandledErrorMiddleware, register_exception_handlers
from src.core.logging import configure_logging
from src.modules.access.router import router as access_router
from src.modules.audit.router import router as audit_router
from src.modules.health.router import router as health_router
from src.modules.identity.router import router as identity_router
from src.modules.instance.router import router as instance_router
from src.modules.workspaces.router import router as workspaces_router


def create_app() -> FastAPI:
    configure_logging(settings.log_level)
    app = FastAPI(title="Kinet API")

    # Added in this order so execution is CORS -> RequestContext -> UnhandledError
    # -> app: a 500 still gets CORS headers, X-Request-Id, and a request-id log.
    app.add_middleware(UnhandledErrorMiddleware)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(access_router)
    app.include_router(identity_router)
    app.include_router(workspaces_router)
    app.include_router(instance_router)
    app.include_router(audit_router)
    return app


app = create_app()
