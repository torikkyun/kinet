import pytest
from pydantic import ValidationError

from src.core.config import load_settings

_REQUIRED = ("DATABASE_URL", "SECRET_KEY")


def _set_required(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://app@db/kinet_test")
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-not-for-production")


def test_load_settings_reports_missing_credentials(monkeypatch):
    for name in (*_REQUIRED, "OWNER_DATABASE_URL"):
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(RuntimeError) as excinfo:
        load_settings(_env_file=None)

    message = str(excinfo.value)
    for name in _REQUIRED:
        assert name in message
    assert "OWNER_DATABASE_URL" not in message
    assert "ADMIN_PASSWORD" not in message
    assert ".env.example" in message


def test_load_settings_does_not_require_the_owner_credential(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://app@db/kinet_test")
    monkeypatch.delenv("OWNER_DATABASE_URL", raising=False)
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-not-for-production")

    settings = load_settings(_env_file=None)

    assert settings.owner_database_url is None
    assert settings.setup_token is None


def test_load_settings_accepts_configured_credentials(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://app@db/kinet_test")
    monkeypatch.setenv("OWNER_DATABASE_URL", "postgresql+psycopg://owner@db/kinet_test")
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-not-for-production")

    settings = load_settings(_env_file=None)

    assert settings.secret_key == "test-secret-key-not-for-production"
    assert settings.owner_database_url == "postgresql+psycopg://owner@db/kinet_test"


def test_m1_defaults_keep_cookies_secure_and_use_a_valid_timezone(monkeypatch):
    _set_required(monkeypatch)
    monkeypatch.delenv("COOKIE_SECURE", raising=False)
    monkeypatch.delenv("DEFAULT_TIMEZONE", raising=False)
    monkeypatch.delenv("PUBLIC_URL", raising=False)

    settings = load_settings(_env_file=None)

    assert settings.cookie_secure is True
    assert settings.public_url == "http://localhost:3101"
    assert settings.default_timezone == "Asia/Ho_Chi_Minh"


def test_load_settings_rejects_an_invalid_iana_timezone(monkeypatch):
    _set_required(monkeypatch)
    monkeypatch.setenv("DEFAULT_TIMEZONE", "Mars/Olympus")

    with pytest.raises(ValidationError) as excinfo:
        load_settings(_env_file=None)

    assert "DEFAULT_TIMEZONE" in str(excinfo.value)
