import os
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://localhost:5432/salary_test"
)


@pytest.fixture(scope="session", autouse=True)
def database_url() -> str:
    """Stop the whole run unless the server says we are in a *_test database."""
    with psycopg.connect(TEST_DATABASE_URL, connect_timeout=3) as connection:
        name = connection.info.dbname
    if not name.endswith("_test"):
        pytest.exit(f"Refusing to run tests against database '{name}'", returncode=1)
    return TEST_DATABASE_URL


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
