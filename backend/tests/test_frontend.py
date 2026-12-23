from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings


def test_root_returns_the_built_page(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "the app" in response.text


def test_assets_are_served_as_files(client: TestClient) -> None:
    assert client.get("/assets/app.js").text == "console.log('app')"


def test_unknown_page_returns_index_so_a_refresh_works(client: TestClient) -> None:
    response = client.get("/employees/42")

    assert response.status_code == 200
    assert "the app" in response.text


def test_missing_asset_is_a_404_not_the_page(client: TestClient) -> None:
    assert client.get("/assets/from-an-old-build.js").status_code == 404


@pytest.mark.parametrize("path", ["/", "/employees/42"])
def test_browsers_recheck_the_page_after_a_deploy(
    client: TestClient, path: str
) -> None:
    assert client.get(path).headers["cache-control"] == "no-cache"


@pytest.mark.parametrize("path", ["/api/docs", "/api/openapi.json"])
def test_api_schema_is_not_public(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 404


@pytest.mark.parametrize("method", ["GET", "POST"])
@pytest.mark.parametrize("path", ["/api", "/api/", "/api/nope"])
def test_unknown_api_path_is_a_json_404(
    client: TestClient, method: str, path: str
) -> None:
    response = client.request(method, path)

    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}


@pytest.mark.parametrize(
    "path",
    ["/%2e%2e/secret.txt", "/assets/%2e%2e/%2e%2e/secret.txt", "/..%2fsecret.txt"],
)
def test_files_outside_the_build_are_never_served(
    client: TestClient, path: str
) -> None:
    response = client.get(path)

    assert response.status_code == 200
    assert "the app" in response.text


def test_api_works_without_a_built_frontend(database_url: str, tmp_path: Path) -> None:
    settings = Settings(database_url=database_url, static_dir=tmp_path / "missing")
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/").status_code == 404
