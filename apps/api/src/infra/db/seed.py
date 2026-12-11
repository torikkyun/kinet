import logging

from sqlalchemy import text

from src.core.config import settings
from src.core.db import SessionLocal
from src.core.logging import configure_logging

logger = logging.getLogger(__name__)


def seed() -> None:
    """Idempotent bootstrap. Phase 0 has no seedable rows yet.

    TODO(M1): seed instance settings and the access catalog. The first user
    registered through /setup becomes godmode; seed must not create a godmode
    user. Everything here must stay safe to run on every deploy.
    """
    with SessionLocal() as session:
        session.execute(text("SELECT 1"))
        session.commit()
    logger.info(
        "seed complete",
        extra={
            "context": {
                "first_user_becomes_godmode": "TODO(M1)",
                "setup_configured": bool(settings.setup_token),
            }
        },
    )


if __name__ == "__main__":
    configure_logging(settings.log_level)
    seed()
    print("seed done")
