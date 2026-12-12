from sqlalchemy import select

from src.core.config import settings
from src.core.db import SessionLocal
from src.infra.db.seed import seed
from src.modules.access.catalog import PERMISSION_CATALOG
from src.modules.access.models import PermissionCatalog
from src.modules.instance.email import DEFAULT_EMAIL_TEMPLATES
from src.modules.instance.models import EmailTemplate, InstanceSettings


def _snapshot():
    with SessionLocal() as session:
        catalog = session.scalars(
            select(PermissionCatalog).order_by(
                PermissionCatalog.resource, PermissionCatalog.action
            )
        ).all()
        templates = session.scalars(
            select(EmailTemplate).order_by(EmailTemplate.key, EmailTemplate.locale)
        ).all()
        timezone = session.get(InstanceSettings, 1).timezone
        return (
            [
                (row.resource, row.action, row.scopes, row.has_field_groups)
                for row in catalog
            ],
            [(row.key, row.locale, row.subject, row.body) for row in templates],
            timezone,
        )


def test_seed_is_idempotent_and_keeps_godmode_edits():
    seed()
    first = _snapshot()
    seed()
    assert _snapshot() == first

    catalog, templates, timezone = first
    assert len(catalog) == len(PERMISSION_CATALOG)
    assert len(templates) == len(DEFAULT_EMAIL_TEMPLATES)
    assert timezone == settings.default_timezone

    try:
        with SessionLocal() as session:
            template = session.get(EmailTemplate, ("invite", "vi"))
            template.subject = "Godmode edited subject"
            session.get(InstanceSettings, 1).timezone = "Europe/Paris"
            session.commit()

        seed()

        edited_catalog, edited_templates, edited_timezone = _snapshot()
        assert edited_catalog == catalog
        edited_invite = next(
            row for row in edited_templates if row[0] == "invite" and row[1] == "vi"
        )
        assert edited_invite[2] == "Godmode edited subject"
        assert edited_timezone == "Europe/Paris"
    finally:
        with SessionLocal() as session:
            template = session.get(EmailTemplate, ("invite", "vi"))
            default = next(
                item
                for item in DEFAULT_EMAIL_TEMPLATES
                if item.key == "invite" and item.locale == "vi"
            )
            template.subject = default.subject
            template.body = default.body
            session.get(InstanceSettings, 1).timezone = settings.default_timezone
            session.commit()
