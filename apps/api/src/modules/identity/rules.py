"""Pure identity rules: no database, no HTTP."""

from datetime import timedelta

COOKIE_PATH = "/"

# A session is capped at 30 days from creation; access.deps also rejects one
# unused for 7 days.
SESSION_TTL = timedelta(days=30)

# 5 failures per (email, IP) in a 15-minute window lock the pair for 15 minutes.
THROTTLE_MAX_FAILURES = 5
THROTTLE_WINDOW = timedelta(minutes=15)
THROTTLE_LOCK = timedelta(minutes=15)

# A user may request at most one reset email every five minutes; repeated
# requests still answer 204.
RESET_REQUEST_COOLDOWN = timedelta(minutes=5)

# Forgot-password requests allowed per IP in THROTTLE_WINDOW. The counter is a
# login_throttle row under this key; it has no "@", so no real email can match.
FORGOT_PASSWORD_MAX_REQUESTS = 30
FORGOT_PASSWORD_THROTTLE_KEY = "forgot-password"

# IP is a NOT NULL part of the throttle key. Requests with no peer address
# (tests, internal calls) share one bucket instead of failing.
UNKNOWN_IP = "unknown"


def normalize_email(email: str) -> str:
    """Lowercase and trim in Python, never through SQL `lower()`."""
    return email.strip().lower()
