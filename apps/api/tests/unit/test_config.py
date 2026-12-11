import pytest

from src.core.config import load_settings

_REQUIRED = ("DATABASE_URL", "SECRET_KEY", "ADMIN_PASSWORD")


def test_load_settings_reports_missing_credentials(monkeypatch):
    for name in (*_REQUIRED, "OWNER_DATABASE_URL"):
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(RuntimeError) as excinfo:
        load_settings(_env_file=None)

    message = str(excinfo.value)
    for name in _REQUIRED:
        assert name in message
    assert "OWNER_DATABASE_URL" not in message
    assert ".env.example" in message


def test_load_settings_does_not_require_the_owner_credential(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://app@db/kinet_test")
    monkeypatch.delenv("OWNER_DATABASE_URL", raising=False)
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-not-for-production")
    monkeypatch.setenv("ADMIN_PASSWORD", "test-admin-password")

    settings = load_settings(_env_file=None)

    assert settings.owner_database_url is None


def test_load_settings_accepts_configured_credentials(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://app@db/kinet_test")
    monkeypatch.setenv("OWNER_DATABASE_URL", "postgresql+psycopg://owner@db/kinet_test")
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-not-for-production")
    monkeypatch.setenv("ADMIN_PASSWORD", "test-admin-password")

    settings = load_settings(_env_file=None)

    assert settings.secret_key == "test-secret-key-not-for-production"
    assert settings.owner_database_url == "postgresql+psycopg://owner@db/kinet_test"
    assert settings.admin_password == "test-admin-password"
