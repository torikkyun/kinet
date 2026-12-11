"""Single import point for Alembic autogenerate. Every model must be imported here."""

from sqlmodel import SQLModel

from src.modules.audit.models import AuditLog
from src.modules.outbox.models import Outbox

__all__ = ["AuditLog", "Outbox", "SQLModel"]
