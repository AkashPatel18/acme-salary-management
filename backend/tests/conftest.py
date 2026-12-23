import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, text

from app import seed
from app.db import build_engine
from app.main import create_app
from app.settings import Settings

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://localhost:5432/salary_test"
)

EMAIL = "hr.manager@acme.example"
PASSWORD = "correct-horse-battery"  # noqa: S105 - exists only in the test database


class FakeClock:
    """Stands in for the app's clock, so that tests can move time without waiting."""

    def __init__(self) -> None:
        self.now = datetime(2026, 1, 5, 9, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **duration: float) -> None:
        self.now += timedelta(**duration)


@pytest.fixture(scope="session", autouse=True)
def database_url() -> str:
    """Stop the whole run unless the server says we are in a *_test database."""
    with psycopg.connect(TEST_DATABASE_URL, connect_timeout=3) as connection:
        name = connection.info.dbname
    if not name.endswith("_test"):
        pytest.exit(f"Refusing to run tests against database '{name}'", returncode=1)
    return TEST_DATABASE_URL


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    # Built without alembic.ini, whose logging setup would silence the app's loggers.
    config = Config()
    migrations = Path(__file__).resolve().parents[1] / "migrations"
    config.set_main_option("script_location", str(migrations))
    return config


@pytest.fixture(scope="session")
def engine(database_url: str, alembic_config: Config) -> Iterator[Engine]:
    """The test database, rebuilt once per run by the real migrations."""
    engine = build_engine(Settings(database_url=database_url).database_url)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    with pytest.MonkeyPatch.context() as environment:
        environment.setenv("DATABASE_URL", database_url)
        command.upgrade(alembic_config, "head")
    yield engine
    engine.dispose()


@pytest.fixture
def connection(engine: Engine) -> Iterator[Connection]:
    """Everything a test writes here is rolled back when the connection closes."""
    with engine.connect() as connection:
        yield connection


@pytest.fixture
def static_dir(tmp_path: Path) -> Path:
    """A small stand-in for the built frontend, with a private file beside it."""
    build = tmp_path / "dist"
    (build / "assets").mkdir(parents=True)
    (build / "index.html").write_text("<title>the app</title>")
    (build / "assets" / "app.js").write_text("console.log('app')")
    (tmp_path / "secret.txt").write_text("private")
    return build


@pytest.fixture
def client(database_url: str, static_dir: Path) -> Iterator[TestClient]:
    settings = Settings(database_url=database_url, static_dir=static_dir)
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def clean_accounts(engine: Engine) -> Iterator[None]:
    """For tests where the app commits accounts and sessions: remove them afterwards."""
    yield
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM session"))
        connection.execute(text("DELETE FROM app_user"))


@pytest.fixture
def login_client(
    engine: Engine,
    clean_accounts: None,
    database_url: str,
    static_dir: Path,
    clock: FakeClock,
) -> Iterator[TestClient]:
    """A browser that is not signed in, a new app, and one account (EMAIL, PASSWORD)."""
    settings = Settings(database_url=database_url, static_dir=static_dir)
    app = create_app(settings, clock=clock)
    with engine.begin() as connection:
        seed.ensure_demo_user(connection, EMAIL, PASSWORD)
    # The cookie is Secure, so the client only sends it back over https.
    with TestClient(app, base_url="https://testserver") as test_client:
        yield test_client
