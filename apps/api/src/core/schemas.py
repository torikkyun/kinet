"""Shared value types for request schemas."""

import unicodedata
from typing import Annotated, Literal

from pydantic import AfterValidator, StringConstraints


def reject_control_characters(value: str) -> str:
    """Reject ASCII/Unicode control characters in free text.

    Stored text must not smuggle newlines, NULs or terminal escapes into audit
    diffs, email subjects or log lines.
    """
    if any(unicodedata.category(char) == "Cc" for char in value):
        raise ValueError("control characters are not allowed")
    return value


def reject_description_controls(value: str) -> str:
    """Free text may keep newlines and tabs; other control characters are rejected."""
    reject_control_characters(value.replace("\n", "").replace("\t", ""))
    return value


def reject_encoded_word(value: str) -> str:
    # An RFC 2047 encoded word can make a mail client show a different address.
    if "=?" in value:
        raise ValueError("encoded words are not allowed")
    return value


# Emails are stored lowercase (DB CHECK app_user_email_lower). The pattern is
# deliberately simple; real delivery is the SMTP provider's problem. The
# excluded characters let one address not name two mailboxes in a header.
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        max_length=320,
        pattern=r'^[^@\s,;:<>()\[\]\\"]+@[^@\s,;:<>()\[\]\\"]+\.[^@\s,;:<>()\[\]\\"]+$',
    ),
    AfterValidator(reject_control_characters),
    AfterValidator(reject_encoded_word),
]

Password = Annotated[str, StringConstraints(min_length=10, max_length=128)]

Locale = Literal["vi", "en"]
UserStatus = Literal["invited", "active", "disabled"]
UserKind = Literal["human", "agent"]
ActorType = Literal["user", "system", "agent"]


def reject_explicit_nulls(model, fields: tuple[str, ...]) -> None:
    """For NOT NULL columns: absent means keep, null must be a validation error.

    The PATCH convention makes null mean "clear", which a NOT NULL column
    cannot do; silently ignoring it would hide a client bug.
    """
    nulls = [
        field
        for field in fields
        if field in model.model_fields_set and getattr(model, field) is None
    ]
    if nulls:
        raise ValueError(f"{', '.join(nulls)} may not be null")
