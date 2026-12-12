"""Single import point for Alembic autogenerate. Every model must be imported here."""

from sqlmodel import SQLModel

from src.modules.access.models import PermissionCatalog, Role, RoleGrant
from src.modules.audit.models import AuditLog
from src.modules.identity.models import (
    AppUser,
    LoginThrottle,
    PasswordResetToken,
    UserSession,
)
from src.modules.instance.models import EmailTemplate, InstanceSettings, SmtpSettings
from src.modules.outbox.models import Outbox
from src.modules.workspaces.models import (
    Invitation,
    Project,
    ProjectMembership,
    Workspace,
    WorkspaceMembership,
)

__all__ = [
    "AppUser",
    "AuditLog",
    "EmailTemplate",
    "InstanceSettings",
    "Invitation",
    "LoginThrottle",
    "Outbox",
    "PasswordResetToken",
    "PermissionCatalog",
    "Project",
    "ProjectMembership",
    "Role",
    "RoleGrant",
    "SQLModel",
    "SmtpSettings",
    "UserSession",
    "Workspace",
    "WorkspaceMembership",
]
