"""Checks and waits that several test files use."""

import time
from typing import Any

import pytest
from sqlalchemy import Engine, text

CSV = {"content-type": "text/csv"}


def invalid_fields(response: Any) -> list[str]:
    """The fields named by a 422, after checking that it has the one agreed shape."""
    assert response.status_code == 422, response.text
    errors = response.json()["detail"]
    assert all(error.keys() == {"type", "loc", "msg"} for error in errors)
    return [error["loc"][1] for error in errors]


def wait_for_blocked_requests(engine: Engine, number: int) -> None:
    """Return once this many requests are waiting for a lock in the test database."""
    blocked = text(
        "SELECT count(*) FROM pg_stat_activity"
        " WHERE datname = current_database() AND wait_event_type = 'Lock'"
    )
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        with engine.connect() as connection:  # a new transaction, to see fresh numbers
            if connection.scalar(blocked) == number:
                return
    pytest.fail(f"{number} requests should have been waiting for a lock")
