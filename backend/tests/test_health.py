from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings


def test_health_is_ok_when_the_database_answers(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_is_503_without_details_when_the_database_is_unavailable(
    static_dir: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # Nothing listens on port 1, so the connection is refused immediately.
    settings = Settings(
        database_url="postgresql://someone:hunter2@127.0.0.1:1/nowhere_test",
        static_dir=static_dir,
    )
    with TestClient(create_app(settings)) as client:
        response = client.get("/api/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable"}
    assert "health check failed" in caplog.text
    assert "someone" not in caplog.text
    assert "127.0.0.1" not in caplog.text
