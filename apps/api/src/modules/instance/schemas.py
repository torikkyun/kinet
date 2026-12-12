from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, StringConstraints, field_validator

from src.core.schemas import Email, Locale

TemplateKey = Literal["invite", "password_reset"]
Subject = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)
]


def _require_iana_timezone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"{value!r} is not a valid IANA timezone name") from exc
    return value


class InstanceSettingsRead(BaseModel):
    timezone: str


class InstanceSettingsUpdate(BaseModel):
    timezone: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
    ]

    @field_validator("timezone")
    @classmethod
    def _timezone_is_iana(cls, value: str) -> str:
        return _require_iana_timezone(value)


class SmtpSettingsRead(BaseModel):
    host: str
    port: int
    username: str | None = None
    from_address: str
    from_name: str
    use_tls: bool
    # The stored password is never returned; only whether one exists.
    has_password: bool


class SmtpSettingsUpdate(BaseModel):
    """PUT replaces the configuration.

    `password` absent keeps the stored secret; explicit `null` clears it. The
    API never returns the password, so the client sends it only to change it.
    """

    host: Annotated[str, StringConstraints(min_length=1, max_length=255)]
    port: int = Field(ge=1, le=65535)
    username: str | None = None
    password: str | None = None
    from_address: Email
    from_name: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    use_tls: bool = True


class SmtpTestRequest(BaseModel):
    to: Email | None = None


class FailedEmailRead(BaseModel):
    id: UUID
    kind: str
    to_email: Email | None = None
    attempts: int
    status: Literal["pending", "done", "failed"]
    last_error: str | None = None
    next_attempt_at: datetime | None = None
    created_at: datetime


class FailedEmailList(BaseModel):
    items: list[FailedEmailRead] = []
    next_cursor: str | None = None


class EmailTemplateRead(BaseModel):
    key: TemplateKey
    locale: Locale
    subject: str
    body: str
    updated_at: datetime


class EmailTemplateList(BaseModel):
    items: list[EmailTemplateRead] = []
    next_cursor: str | None = None


class EmailTemplateUpdate(BaseModel):
    subject: Subject
    body: Annotated[str, StringConstraints(min_length=1)]


class EmailTemplatePreviewRequest(BaseModel):
    # Optional overrides let the editor preview unsaved subject/body.
    subject: Subject | None = None
    body: Annotated[str, StringConstraints(min_length=1)] | None = None


class EmailTemplatePreview(BaseModel):
    subject: str
    body: str
