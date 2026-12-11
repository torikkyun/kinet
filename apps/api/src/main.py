from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.core.config import settings
from src.core.context import RequestContextMiddleware
from src.core.errors import UnhandledErrorMiddleware, register_exception_handlers
from src.core.logging import configure_logging
from src.modules.health.router import router as health_router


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
    return app


app = create_app()
