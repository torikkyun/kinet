import uuid
from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    PrimaryKeyConstraint,
    UniqueConstraint,
)
from sqlmodel import Field, SQLModel

from src.core.time import utcnow


class AppUser(SQLModel, table=True):
    """A human (or, later, an agent) account. Never hard-deleted (spec 3)."""

    __tablename__ = "app_user"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_app_user"),
        UniqueConstraint("email", name="uq_app_user_email"),
        CheckConstraint("email = lower(email)", name="ck_app_user_email_lower"),
        CheckConstraint("kind IN ('human', 'agent')", name="ck_app_user_kind"),
        CheckConstraint(
            "status IN ('invited', 'active', 'disabled')",
            name="ck_app_user_status",
        ),
        CheckConstraint("locale IN ('vi', 'en')", name="ck_app_user_locale"),
    )

    id: UUID = Field(default_factory=uuid.uuid7)
    email: str
    name: str
    password_hash: str | None = None
    kind: str = "human"
    is_godmode: bool = False
    status: str = "invited"
    locale: str = "vi"
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class UserSession(SQLModel, table=True):
    """A login session. Only the token hash is stored."""

    __tablename__ = "user_session"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_user_session"),
        UniqueConstraint("token_hash", name="uq_user_session_token_hash"),
        Index("ix_user_session_user_id", "user_id"),
    )

    id: UUID = Field(default_factory=uuid.uuid7)
    user_id: UUID = Field(
        sa_column_args=(
            ForeignKey(
                "app_user.id", ondelete="CASCADE", name="fk_user_session_user_id"
            ),
        ),
    )
    token_hash: str
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    last_used_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    expires_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False)
    )
    ip: str | None = None
    user_agent: str | None = None


class PasswordResetToken(SQLModel, table=True):
    """One reset request. Hash and expiry stay null until the worker sends (K3)."""

    __tablename__ = "password_reset_token"
    __table_args__ = (
        PrimaryKeyConstraint("id", name="pk_password_reset_token"),
        UniqueConstraint("token_hash", name="uq_password_reset_token_token_hash"),
        Index("ix_password_reset_token_user_id", "user_id"),
    )

    id: UUID = Field(default_factory=uuid.uuid7)
    user_id: UUID = Field(
        sa_column_args=(
            ForeignKey(
                "app_user.id",
                ondelete="CASCADE",
                name="fk_password_reset_token_user_id",
            ),
        ),
    )
    token_hash: str | None = None
    created_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    expires_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    used_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )


class LoginThrottle(SQLModel, table=True):
    """Failed login counter keyed by the (email, IP) pair (spec M1 2)."""

    __tablename__ = "login_throttle"
    __table_args__ = (
        PrimaryKeyConstraint("email", "ip", name="pk_login_throttle"),
        CheckConstraint("failed_count >= 0", name="ck_login_throttle_failed_count"),
    )

    email: str
    ip: str
    failed_count: int = Field(default=0, sa_column=Column(Integer, nullable=False))
    window_started_at: datetime = Field(
        default_factory=utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    locked_until: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
