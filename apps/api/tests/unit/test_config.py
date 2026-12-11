import pytest

from src.core.config import load_settings

_REQUIRED = ("DATABASE_URL", "OWNER_DATABASE_URL", "SECRET_KEY", "ADMIN_PASSWORD")


def test_load_settings_reports_missing_credentials(monkeypatch):
    for name in _REQUIRED:
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(RuntimeError) as excinfo:
        load_settings(_env_file=None)

    message = str(excinfo.value)
    for name in _REQUIRED:
        assert name in message
    assert ".env.example" in message


def test_load_settings_accepts_configured_credentials(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://app@db/kinet_test")
    monkeypatch.setenv("OWNER_DATABASE_URL", "postgresql+psycopg://owner@db/kinet_test")
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-not-for-production")
    monkeypatch.setenv("ADMIN_PASSWORD", "test-admin-password")

    settings = load_settings(_env_file=None)

    assert settings.secret_key == "test-secret-key-not-for-production"
    assert settings.admin_password == "test-admin-password"
