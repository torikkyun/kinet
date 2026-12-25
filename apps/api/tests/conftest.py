import os
import urllib.request
from pathlib import Path

API_ROOT = Path(__file__).resolve().parents[1]

DEFAULT_APP_URL = (
    "postgresql+psycopg://kinet_app:kinet_app_dev@127.0.0.1:5434/kinet_test"
    "?connect_timeout=5"
)
DEFAULT_OWNER_URL = (
    "postgresql+psycopg://kinet_owner:kinet_owner_dev@127.0.0.1:5434/kinet_test"
    "?connect_timeout=5"
)

APP_TEST_URL = os.environ.get("TEST_DATABASE_URL", DEFAULT_APP_URL)
OWNER_TEST_URL = os.environ.get("TEST_OWNER_DATABASE_URL", DEFAULT_OWNER_URL)

# Tests always run against postgres-test, never the dev database.
os.environ["DATABASE_URL"] = APP_TEST_URL
os.environ["OWNER_DATABASE_URL"] = OWNER_TEST_URL
# Settings refuse to load without credentials; tests supply their own so a host
# `uv run pytest` needs no real .env file.
os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production")

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from alembic import command  # noqa: E402

for label, url in (("app", APP_TEST_URL), ("owner", OWNER_TEST_URL)):
    database = make_url(url).database or ""
    if not database.endswith("_test"):
        raise RuntimeError(
            f"Refusing to run tests against non-test {label} database: {database}"
        )

from src.core.db import SessionLocal, engine  # noqa: E402
from src.infra.db.seed import seed  # noqa: E402
from src.main import app  # noqa: E402
from tests.mailpit import MAILPIT_HOST  # noqa: E402

# Every row outside the seed data. permission_catalog, email_template and
# instance_settings stay because tests exercise seed-built state (K15).
_MUTABLE_TABLES = (
    "app_user",
    "user_session",
    "password_reset_token",
    "login_throttle",
    "workspace",
    "project",
    "role",
    "role_grant",
    "workspace_membership",
    "project_membership",
    "invitation",
    "state",
    "label",
    "work_item",
    "work_item_label",
    "work_item_link",
    "comment",
    "smtp_settings",
    "outbox",
    "audit_log",
)


@pytest.fixture(scope="session")
def owner_engine():
    owner = create_engine(OWNER_TEST_URL, pool_pre_ping=True)
    yield owner
    owner.dispose()


@pytest.fixture(scope="session")
def app_engine():
    yield engine
    engine.dispose()


@pytest.fixture(scope="session", autouse=True)
def _schema(owner_engine):
    # Rebuild the public schema so every session starts from migrations only.
    with owner_engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))

    config = Config(str(API_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(API_ROOT / "alembic"))
    command.upgrade(config, "head")
    seed()
    yield


@pytest.fixture(autouse=True)
def _clean_tables(owner_engine, _schema):
    yield
    # audit_log has a BEFORE TRUNCATE trigger, so disable it only around the
    # test cleanup and always re-enable it afterwards.
    with owner_engine.begin() as connection:
        connection.execute(
            text("ALTER TABLE audit_log DISABLE TRIGGER audit_log_forbid_truncate")
        )
    try:
        with owner_engine.begin() as connection:
            connection.execute(
                text("TRUNCATE TABLE " + ", ".join(_MUTABLE_TABLES) + " CASCADE")
            )
    finally:
        with owner_engine.begin() as connection:
            connection.execute(
                text("ALTER TABLE audit_log ENABLE TRIGGER audit_log_forbid_truncate")
            )


@pytest.fixture()
def client():
    # Browser mutations carry the public Origin; tests send it by default so the
    # Origin middleware (K8) does not reject every write. https keeps the
    # Secure session cookie in the client's jar (COOKIE_SECURE defaults true).
    with TestClient(
        app, headers={"Origin": "http://localhost:3101"}, base_url="https://testserver"
    ) as test_client:
        yield test_client


@pytest.fixture()
def clean_mailpit():
    request = urllib.request.Request(
        f"http://{MAILPIT_HOST}:8025/api/v1/messages", method="DELETE"
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        assert response.status in (200, 204)


@pytest.fixture()
def db_session():
    with SessionLocal() as session:
        yield session
        session.rollback()
