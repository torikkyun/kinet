"""Pure identity rules: no database, no HTTP."""

from datetime import timedelta

COOKIE_NAME = "kinet_session"
COOKIE_PATH = "/"

# A session is capped at 30 days from creation; slice 2 also rejects one left
# unused for 7 days using `last_used_at` (spec M1 2).
SESSION_TTL = timedelta(days=30)

# IP is a NOT NULL part of the throttle key. Requests with no peer address
# (tests, internal calls) share one bucket instead of failing (plan 4.3).
UNKNOWN_IP = "unknown"


def normalize_email(email: str) -> str:
    """Lowercase and trim in Python, never through SQL `lower()` (plan 4.3)."""
    return email.strip().lower()
