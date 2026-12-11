import base64
import hashlib
import hmac
import os
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from src.core.config import settings

_SCRYPT = {"n": 2**14, "r": 8, "p": 1}

# Fields that must never reach the audit log or a log line. Matching is
# case-insensitive; a field is also sensitive when its name contains one of the
# markers below (e.g. `smtp_password_enc`, `reset_token`, `client_secret`).
SENSITIVE_FIELDS = frozenset(
    {
        "password",
        "password_hash",
        "passwd",
        "pwd",
        "new_password",
        "current_password",
        "old_password",
        "smtp_password",
        "secret",
        "secret_enc",
        "credential",
        "credentials",
        "private_key",
        "token",
        "access_token",
        "refresh_token",
        "reset_token",
        "activation_token",
        "invite_token",
        "token_hash",
        "api_key",
        "authorization",
        "cookie",
        "set-cookie",
    }
)
SENSITIVE_MARKERS = (
    "password",
    "secret",
    "token",
    "api_key",
    "authorization",
    "cookie",
)


def is_sensitive_field(name: str) -> bool:
    normalized = str(name).strip().lower()
    return normalized in SENSITIVE_FIELDS or any(
        marker in normalized for marker in SENSITIVE_MARKERS
    )


def strip_sensitive(value: Any) -> Any:
    """Return a copy with sensitive mapping keys removed, recursively."""
    if isinstance(value, dict):
        return {
            key: strip_sensitive(item)
            for key, item in value.items()
            if not is_sensitive_field(key)
        }
    if isinstance(value, list):
        return [strip_sensitive(item) for item in value]
    if isinstance(value, tuple):
        return tuple(strip_sensitive(item) for item in value)
    return value


def redact_sensitive(value: Any) -> Any:
    """Return a copy with sensitive mapping values masked, recursively."""
    if isinstance(value, dict):
        return {
            key: ("***" if is_sensitive_field(key) else redact_sensitive(item))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact_sensitive(item) for item in value]
    return value


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), **_SCRYPT)
    return hmac.compare_digest(digest.hex(), digest_hex)


def _fernet() -> Fernet:
    # The Fernet key is derived from the dedicated SECRET_KEY, never from an
    # auth/session secret. Rotating SECRET_KEY invalidates stored provider
    # secrets, which godmode re-enters anyway.
    key = base64.urlsafe_b64encode(
        hashlib.sha256(settings.secret_key.encode()).digest()
    )
    return Fernet(key)


def encrypt_secret(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt_secret(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken, ValueError:
        return ""
