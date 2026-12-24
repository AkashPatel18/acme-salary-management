"""FastAPI parses a JSON body before the session check, so anybody could fill the memory
with a large one. The import reads its file itself, after the check."""

import json
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db import MAX_CONNECTIONS
from tests.conftest import EMAIL, PASSWORD, Hire

IMPORTS = ["/api/employees/import/preview", "/api/employees/import"]
JSON = {"content-type": "application/json"}


def in_two_parts(body: bytes) -> Iterator[bytes]:
    """Sent without a Content-Length header."""
    yield body[:-1]
    yield body[-1:]


@pytest.mark.parametrize("sends_length", [True, False], ids=["length", "chunked"])
@pytest.mark.parametrize("path", ["/api/auth/login", "/api/employees"])
def test_a_json_body_over_the_limit_is_413_without_a_session(
    client: TestClient, path: str, sends_length: bool
) -> None:
    def status(size: int) -> int:
        body = b"x" * size
        content = body if sends_length else in_two_parts(body)
        return client.post(path, content=content, headers=JSON).status_code

    assert status(16_000) in (401, 422)
    assert status(16_001) == 413


def test_the_longest_valid_values_fit_even_when_every_character_is_escaped(
    api: TestClient, hire: Hire
) -> None:
    letter = "\U00020000"  # twelve bytes in JSON, as \ud840\udc00
    new = {
        "code": "Q" * 20,
        "name": letter * 100,
        "country": "DE",
        "department": 1,
        "title": 1,
        "hired_on": "2025-03-01",
        "salary": "999999999999.99",
    }
    change = {
        "amount": "999999999999.99",
        "effective_on": "2025-03-01",
        "reason": letter * 200,
    }
    login = {"email": "q" * 254, "password": letter * 256}

    def status(path: str, body: dict[str, object]) -> int:
        return api.post(path, content=json.dumps(body), headers=JSON).status_code

    assert status("/api/employees", new) == 201
    assert status(f"/api/employees/{hire('E1')}/salaries", change) == 201
    assert status("/api/auth/login", login) == 401  # read, and simply not correct


@pytest.mark.parametrize("path", IMPORTS)
def test_an_import_without_a_session_is_refused_before_its_file_is_read(
    client: TestClient, path: str
) -> None:
    parts_read = []

    def file() -> Iterator[bytes]:
        parts_read.append("")
        yield b"x"

    invented = {"cookie": "session=invented"}
    for headers in ({}, invented):
        assert client.post(path, content=file(), headers=headers).status_code == 401

    assert parts_read == []


@pytest.mark.parametrize("sends_length", [True, False], ids=["length", "chunked"])
@pytest.mark.parametrize("path", IMPORTS)
def test_an_imported_file_can_have_300_000_bytes(
    api: TestClient, path: str, sends_length: bool
) -> None:
    def status(size: int) -> int:
        body = b"\n" * size
        content = body if sends_length else in_two_parts(body)
        return api.post(path, content=content).status_code

    assert status(300_000) == 422  # it was read, and is empty
    assert status(300_001) == 413


@pytest.mark.parametrize("path", IMPORTS)
def test_a_slow_upload_does_not_keep_others_from_the_database(
    login_client: TestClient, path: str
) -> None:
    app = login_client.app
    assert isinstance(app, FastAPI)
    login_client.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD})
    in_use = []

    def slow_file() -> Iterator[bytes]:
        for part in (b"code,", b"name"):
            free = app.state.db_slots._value
            in_use.append((app.state.engine.pool.checkedout(), MAX_CONNECTIONS - free))
            yield part

    response = login_client.post(path, content=slow_file())

    assert response.status_code == 422
    assert in_use == [(0, 0), (0, 0)]
