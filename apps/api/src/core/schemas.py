"""Shared value types for request schemas."""

from typing import Annotated, Literal

from pydantic import StringConstraints

# Emails are stored lowercase (DB CHECK app_user_email_lower). The pattern is
# deliberately simple; real delivery is the SMTP provider's problem.
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        max_length=320,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    ),
]

Password = Annotated[str, StringConstraints(min_length=10, max_length=128)]

Locale = Literal["vi", "en"]
