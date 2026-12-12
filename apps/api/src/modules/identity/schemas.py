from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, StringConstraints, model_validator

from src.core.schemas import (
    Email,
    Locale,
    Password,
    UserKind,
    UserStatus,
    reject_control_characters,
    reject_explicit_nulls,
)

Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    AfterValidator(reject_control_characters),
]
Token = Annotated[str, StringConstraints(min_length=1, max_length=512)]
# Login only needs a non-empty value: a too-short guess must still reach the
# throttle/password check and come back as INVALID_CREDENTIALS (spec 3.1, K7).
LoginPassword = Annotated[str, StringConstraints(min_length=1, max_length=128)]


class SetupStatus(BaseModel):
    closed: bool
    requires_token: bool


class SetupCreate(BaseModel):
    email: Email
    name: Name
    password: Password
    locale: Locale = "vi"
    # Required only when the SETUP_TOKEN env var is set.
    token: Token | None = None


class LoginRequest(BaseModel):
    email: Email
    password: LoginPassword


class ForgotPasswordRequest(BaseModel):
    email: Email


class ResetPasswordRequest(BaseModel):
    token: Token
    password: Password


class ActivateRequest(BaseModel):
    token: Token
    password: Password
    name: Name


class MeRead(BaseModel):
    id: UUID
    email: str
    name: str
    locale: Locale
    is_godmode: bool
    kind: UserKind
    status: UserStatus


class ProfileUpdate(BaseModel):
    name: Name | None = None
    locale: Locale | None = None

    @model_validator(mode="after")
    def _no_null_for_required_fields(self) -> "ProfileUpdate":
        reject_explicit_nulls(self, ("name", "locale"))
        return self


class PasswordChange(BaseModel):
    current_password: LoginPassword
    new_password: Password


class UserRead(BaseModel):
    id: UUID
    email: str
    name: str
    kind: UserKind
    is_godmode: bool
    status: UserStatus
    locale: Locale
    created_at: datetime
    updated_at: datetime


class UserList(BaseModel):
    items: list[UserRead] = []
    next_cursor: str | None = None


class UserPatch(BaseModel):
    """Godmode changes exactly one of email, disabled or the godmode flag."""

    email: Email | None = None
    disabled: bool | None = None
    is_godmode: bool | None = None

    @model_validator(mode="after")
    def _exactly_one_change(self) -> "UserPatch":
        # An explicit null is not "leave it alone": the PATCH convention uses
        # null to clear, and none of these three may be cleared.
        reject_explicit_nulls(self, ("email", "disabled", "is_godmode"))
        provided = [
            field
            for field in ("email", "disabled", "is_godmode")
            if field in self.model_fields_set and getattr(self, field) is not None
        ]
        if len(provided) != 1:
            raise ValueError("exactly one of email, disabled, is_godmode is allowed")
        return self
