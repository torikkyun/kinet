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
    username: Annotated[str, StringConstraints(max_length=320)] | None = None
    password: Annotated[str, StringConstraints(max_length=1000)] | None = None
    from_address: Email
    from_name: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    use_tls: bool = True

    @field_validator("from_name")
    @classmethod
    def _from_name_has_no_line_breaks(cls, value: str) -> str:
        if "\r" in value or "\n" in value:
            raise ValueError("from_name must not contain line breaks")
        return value


class SmtpTestRequest(BaseModel):
    to: Email | None = None


class FailedEmailRead(BaseModel):
    id: UUID
    kind: str
    # Stored addresses may predate the Email rules; a 500 here would hide the whole page.
    to_email: str | None = None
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


TemplateBody = Annotated[str, StringConstraints(min_length=1, max_length=50_000)]


class EmailTemplateUpdate(BaseModel):
    subject: Subject
    body: TemplateBody

    @field_validator("subject")
    @classmethod
    def _subject_has_no_line_breaks(cls, value: str) -> str:
        if "\r" in value or "\n" in value:
            raise ValueError("subject must not contain line breaks")
        return value


class EmailTemplatePreviewRequest(BaseModel):
    # Optional overrides let the editor preview unsaved subject/body.
    subject: Subject | None = None
    body: TemplateBody | None = None

    @field_validator("subject")
    @classmethod
    def _subject_has_no_line_breaks(cls, value: str | None) -> str | None:
        if value is not None and ("\r" in value or "\n" in value):
            raise ValueError("subject must not contain line breaks")
        return value


class EmailTemplatePreview(BaseModel):
    subject: str
    body: str
