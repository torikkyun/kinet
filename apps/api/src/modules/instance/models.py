from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Integer,
    PrimaryKeyConstraint,
    Text,
)
from sqlmodel import Field, SQLModel

from src.core.time import utcnow


class InstanceSettings(SQLModel, table=True):
    """Single-row instance configuration (timezone)."""

    __tablename__ = "instance_settings"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_instance_settings"),
        CheckConstraint("id = 1", name="ck_instance_settings_singleton"),
    )

    # autoincrement=False: the singleton id is always 1 and must not get a
    # sequence, which kinet_app could not use and model/migration would diverge.
    id: int = Field(
        default=1,
        sa_column=Column(Integer, autoincrement=False, nullable=False),
    )
    timezone: str
    updated_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class SmtpSettings(SQLModel, table=True):
    """Single-row SMTP provider configuration. Password is Fernet-encrypted."""

    __tablename__ = "smtp_settings"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_smtp_settings"),
        CheckConstraint("id = 1", name="ck_smtp_settings_singleton"),
        CheckConstraint("port BETWEEN 1 AND 65535", name="ck_smtp_settings_port"),
    )

    id: int = Field(
        default=1,
        sa_column=Column(Integer, autoincrement=False, nullable=False),
    )
    host: str
    port: int
    username: str | None = None
    password_enc: str | None = None
    from_address: str
    from_name: str
    use_tls: bool = True
    updated_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class EmailTemplate(SQLModel, table=True):
    """Editable subject/body per template key and locale."""

    __tablename__ = "email_template"
    __table_args__ = (
        PrimaryKeyConstraint("key", "locale", name="pk_email_template"),
        CheckConstraint("locale IN ('vi', 'en')", name="ck_email_template_locale"),
    )

    key: str
    locale: str
    subject: str
    body: str = Field(sa_column=Column(Text, nullable=False))
    updated_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
