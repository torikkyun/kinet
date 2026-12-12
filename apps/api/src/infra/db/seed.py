import logging

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert

from src.core.config import settings
from src.core.db import SessionLocal
from src.core.logging import configure_logging
from src.core.time import utcnow
from src.modules.access.catalog import PERMISSION_CATALOG
from src.modules.access.models import PermissionCatalog
from src.modules.instance.email import DEFAULT_EMAIL_TEMPLATES
from src.modules.instance.models import EmailTemplate, InstanceSettings

logger = logging.getLogger(__name__)


def seed() -> None:
    """Idempotent bootstrap: catalog, email templates, instance timezone.

    Safe to run on every deploy. Templates and the timezone use DO NOTHING so
    a value godmode edited is never overwritten; the catalog stays in sync with
    the code because nothing else may edit it.
    """
    with SessionLocal() as session:
        session.execute(text("SELECT 1"))

        for entry in PERMISSION_CATALOG:
            session.execute(
                insert(PermissionCatalog)
                .values(
                    resource=entry.resource,
                    action=entry.action,
                    scopes=list(entry.scopes),
                    has_field_groups=entry.has_field_groups,
                )
                .on_conflict_do_update(
                    index_elements=["resource", "action"],
                    set_={
                        "scopes": list(entry.scopes),
                        "has_field_groups": entry.has_field_groups,
                    },
                )
            )

        for template in DEFAULT_EMAIL_TEMPLATES:
            session.execute(
                insert(EmailTemplate)
                .values(
                    key=template.key,
                    locale=template.locale,
                    subject=template.subject,
                    body=template.body,
                    updated_at=utcnow(),
                )
                .on_conflict_do_nothing(index_elements=["key", "locale"])
            )

        session.execute(
            insert(InstanceSettings)
            .values(id=1, timezone=settings.default_timezone, updated_at=utcnow())
            .on_conflict_do_nothing(index_elements=["id"])
        )

        session.commit()
    logger.info(
        "seed complete",
        extra={
            "context": {
                "permission_catalog": len(PERMISSION_CATALOG),
                "email_templates": len(DEFAULT_EMAIL_TEMPLATES),
                "setup_configured": bool(settings.setup_token),
            }
        },
    )


if __name__ == "__main__":
    configure_logging(settings.log_level)
    seed()
    print("seed done")
