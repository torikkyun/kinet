from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # The API and the worker connect as `kinet_app`; Alembic and seed-time
    # maintenance use `kinet_owner` via OWNER_DATABASE_URL.
    database_url: str
    # Only Alembic needs the owner credential; API/worker processes should not
    # carry it in production.
    owner_database_url: str | None = None
    # Fernet key material for instance secrets (SMTP password). Kept separate
    # from any other secret so it can be rotated on its own.
    secret_key: str
    # Optional token for the M1 /setup endpoint. The first registered user
    # becomes godmode; empty means no setup token is required.
    setup_token: str | None = None
    # The single browser origin users reach the web app on. Origin checks and
    # the activation/reset links in email use it; prod sets it through Caddy.
    public_url: str = "http://localhost:3101"
    # Session cookie Secure flag. Prod leaves it unset so the default applies.
    cookie_secure: bool = True
    # IANA timezone stored in instance_settings by seed. Godmode may change it
    # later; the env value only bootstraps a fresh instance.
    default_timezone: str = "Asia/Ho_Chi_Minh"
    cors_origins: list[str] = [
        "http://localhost:3101",
        "http://127.0.0.1:3101",
        "http://localhost:3000",
        "http://localhost:5173",
    ]
    log_level: str = "INFO"

    @field_validator("default_timezone")
    @classmethod
    def _default_timezone_is_iana(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(
                f"DEFAULT_TIMEZONE={value!r} is not a valid IANA timezone name"
            ) from exc
        return value


def load_settings(**overrides: Any) -> Settings:
    """Load settings, turning missing credentials into one actionable error."""
    try:
        return Settings(**overrides)
    except ValidationError as exc:
        missing = sorted(
            str(error["loc"][0]).upper()
            for error in exc.errors()
            if error["type"] == "missing"
        )
        if not missing:
            raise
        raise RuntimeError(
            "Missing required configuration: "
            f"{', '.join(missing)}. Copy apps/api/.env.example to apps/api/.env "
            "and set those values (docker compose reads that file as the api-dev "
            "env_file), or export them in the environment before starting the API."
        ) from exc


settings = load_settings()
