from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.core.config import settings
from src.core.context import RequestContextMiddleware
from src.core.errors import register_exception_handlers
from src.core.logging import configure_logging
from src.modules.health.router import router as health_router


def create_app() -> FastAPI:
    configure_logging(settings.log_level)
    app = FastAPI(title="Kinet API")

    app.add_middleware(RequestContextMiddleware)
    # Added last so CORS is outermost and also decorates error responses.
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
