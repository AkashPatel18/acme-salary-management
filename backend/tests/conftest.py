import os
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, insert, text

from app import seed
from app.db import build_engine
from app.main import create_app
from app.models import Employee, SalaryRecord
from app.repositories.accounts import User
from app.routes.dependencies import require_user, require_user_before_upload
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


REFERENCE_ROWS = """
INSERT INTO currency (code, minor_units, usd_rate, rate_date) VALUES
    ('EUR', 2, 1.10, '2025-12-01'),
    ('JPY', 0, 0.0067, '2025-12-01');
INSERT INTO country (code, name, currency_code) VALUES
    ('JP', 'Japan', 'JPY'), ('DE', 'Germany', 'EUR');
INSERT INTO department (id, name) VALUES (1, 'Sales'), (2, 'Engineering');
INSERT INTO job_title (id, name) VALUES (1, 'Engineer'), (2, 'Accountant');
INSERT INTO app_user (id, email, password_hash) VALUES
    (1, 'hr.manager@acme.example', '');
"""
TABLES = "salary_record employee country currency department job_title app_user".split()

Hire = Callable[..., int]


@pytest.fixture
def app(engine: Engine, database_url: str, clock: FakeClock) -> Iterator[FastAPI]:
    """Signed in, without the slow password check. test_access.py covers sessions."""
    app = create_app(Settings(database_url=database_url, static_dir=Path()), clock)
    for check in (require_user, require_user_before_upload):
        app.dependency_overrides[check] = lambda: User(1, EMAIL)
    with engine.begin() as connection:
        connection.execute(text(REFERENCE_ROWS))
    yield app
    with engine.begin() as connection:
        for table in TABLES:
            connection.execute(text(f"DELETE FROM {table}"))  # noqa: S608


@pytest.fixture
def api(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client


@pytest.fixture
def hire(app: FastAPI, engine: Engine) -> Hire:
    """Add someone. Salaries are (first day, amount) pairs, in the order entered.
    Returns the employee's id."""

    def hire(
        code: str,
        name: str = "Test Person",
        *,
        country: str = "DE",
        department: int = 1,
        title: int = 1,
        hired_on: str = "2020-01-01",
        left_on: str | None = None,
        salaries: tuple[tuple[str, str], ...] = (("2020-01-01", "50000"),),
    ) -> int:
        with engine.begin() as connection:
            employee_id = connection.scalars(
                insert(Employee).returning(Employee.id),
                {
                    "employee_code": code,
                    "full_name": name,
                    "country_code": country,
                    "department_id": department,
                    "job_title_id": title,
                    "hired_on": date.fromisoformat(hired_on),
                    "deactivated_on": left_on and date.fromisoformat(left_on),
                },
            ).one()
            for effective_on, amount in salaries:
                connection.execute(
                    insert(SalaryRecord),
                    {
                        "employee_id": employee_id,
                        "amount": amount,
                        "currency_code": {"DE": "EUR", "JP": "JPY"}[country],
                        "effective_on": date.fromisoformat(effective_on),
                        "reason": "Test",
                    },
                )
        return employee_id

    return hire
