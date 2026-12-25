import logging

from sqlalchemy import exists, select, text
from sqlalchemy.dialects.postgresql import insert

from src.core.config import settings
from src.core.db import SessionLocal
from src.core.logging import configure_logging
from src.core.time import utcnow
from src.modules.access.catalog import PERMISSION_CATALOG
from src.modules.access.models import PermissionCatalog
from src.modules.instance.email import DEFAULT_EMAIL_TEMPLATES
from src.modules.instance.models import EmailTemplate, InstanceSettings
from src.modules.work_items.models import State
from src.modules.work_items.service import seed_project_states
from src.modules.workspaces.models import Project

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

        # Projects created before M2 have no states; give them the defaults once.
        projects_without_states = session.scalars(
            select(Project).where(~exists().where(State.project_id == Project.id))
        ).all()
        for project in projects_without_states:
            seed_project_states(session, project)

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
            }
        },
    )


if __name__ == "__main__":
    configure_logging(settings.log_level)
    seed()
    print("seed done")
