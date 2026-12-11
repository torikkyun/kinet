import logging

from sqlalchemy import text

from src.core.config import settings
from src.core.db import SessionLocal
from src.core.logging import configure_logging

logger = logging.getLogger(__name__)


def seed() -> None:
    """Idempotent bootstrap. Phase 0 has no seedable rows yet.

    TODO(M1): create the first godmode user from ADMIN_EMAIL / ADMIN_PASSWORD,
    then seed instance settings and the access catalog. Everything here must stay
    safe to run on every deploy.
    """
    with SessionLocal() as session:
        session.execute(text("SELECT 1"))
        session.commit()
    logger.info(
        "seed complete",
        extra={
            "context": {
                "admin_email": settings.admin_email,
                "godmode_seed": "TODO(M1)",
            }
        },
    )


if __name__ == "__main__":
    configure_logging(settings.log_level)
    seed()
    print("seed done")
