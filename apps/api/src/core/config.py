from typing import Any

from pydantic import ValidationError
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
    cors_origins: list[str] = [
        "http://localhost:3101",
        "http://127.0.0.1:3101",
        "http://localhost:3000",
        "http://localhost:5173",
    ]
    log_level: str = "INFO"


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
