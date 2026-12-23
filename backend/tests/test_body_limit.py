"""The body is read before the session check, so its size is limited for everybody."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize("sends_length", [True, False], ids=["length", "chunked"])
@pytest.mark.parametrize(
    ("path", "limit"),
    [
        ("/api/auth/login", 64_000),
        ("/api/employees", 64_000),
        ("/api/employees/import/preview", 2_000_000),
        ("/api/employees/import", 2_000_000),
    ],
)
def test_a_body_over_the_limit_is_413_without_a_session(
    client: TestClient, path: str, limit: int, sends_length: bool
) -> None:
    def status(size: int) -> int:
        def chunks() -> Iterator[bytes]:
            yield b"x" * (size - 1)
            yield b"x"

        body = b"x" * size if sends_length else chunks()
        headers = {"content-type": "application/json"}
        return client.post(path, content=body, headers=headers).status_code

    assert status(limit) in (401, 422)
    assert status(limit + 1) == 413


def test_the_largest_file_the_import_accepts_fits_however_it_is_written(
    api: TestClient,
) -> None:
    # JSON can write one character as six bytes, such as \u000a, a line break.
    body = b'{"csv": "' + rb"\u000a" * 300_000 + b'"}'

    response = api.post(
        "/api/employees/import/preview",
        content=body,
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 422
    assert response.json()["detail"][0]["msg"] == "The file is empty"  # so it was read
