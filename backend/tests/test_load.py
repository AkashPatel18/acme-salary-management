"""Many requests at once must queue, not block each other or use up the memory."""

import asyncio
from collections.abc import Iterator
from functools import partial
from threading import Event, Lock

import pytest
from anyio.to_thread import current_default_thread_limiter
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import create_engine

from app.main import create_app
from app.settings import Settings


@pytest.fixture
def app(database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[FastAPI]:
    # Give up on a connection quickly, not after 30 seconds, so that failures are fast.
    impatient = partial(create_engine, pool_timeout=0.1)
    monkeypatch.setattr("app.db.create_engine", impatient)
    app = create_app(Settings(database_url=database_url))
    yield app
    app.state.engine.dispose()


def browser(app: FastAPI) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app, raise_app_exceptions=False),
        base_url="https://testserver",
        cookies={"session": "invented"},  # so that the session is looked up
    )


def test_more_requests_than_connections_and_threads_are_all_answered(
    app: FastAPI,
) -> None:
    """With one thread, a request that waits for a connection while blocking the thread
    stops the requests that hold the connections. That makes the deadlock certain."""

    async def send_all() -> list[int]:
        current_default_thread_limiter().total_tokens = 1
        async with browser(app) as client:
            requests = [
                asyncio.create_task(client.get("/api/auth/me")) for _ in range(20)
            ]
            pool = app.state.engine.pool
            async with asyncio.timeout(5):
                while pool.checkedout() < pool.size():
                    await asyncio.sleep(0)
            # Health also needs a connection, and now they are all taken.
            requests += [
                asyncio.create_task(client.get("/api/health")) for _ in range(5)
            ]
            return [(await request).status_code for request in requests]

    assert asyncio.run(send_all()) == [401] * 20 + [200] * 5


def test_two_passwords_are_checked_at_once_and_waiting_logins_hold_no_connection(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One check takes 64 MB, and the live server has 512 MB."""
    lock, finish = Lock(), Event()
    running = most = 0

    def slow_verify(*_: object) -> None:
        nonlocal running, most
        with lock:
            running += 1
            most = max(most, running)
        finish.wait(timeout=5)
        with lock:
            running -= 1
        raise VerifyMismatchError

    monkeypatch.setattr(PasswordHasher, "verify", slow_verify)

    async def log_in_and_look() -> tuple[bool, list[int]]:
        async with browser(app) as client:
            logins = [
                asyncio.create_task(
                    client.post(
                        "/api/auth/login",
                        json={"email": f"{i}@acme.example", "password": "x"},
                    )
                )
                for i in range(20)
            ]
            async with asyncio.timeout(5):
                while running < 2:
                    await asyncio.sleep(0.01)
            other = asyncio.create_task(client.get("/api/auth/me"))
            await asyncio.wait({other}, timeout=1)
            answered_meanwhile = other.done()
            finish.set()
            await other
            return answered_meanwhile, [(await login).status_code for login in logins]

    answered_meanwhile, statuses = asyncio.run(log_in_and_look())

    assert statuses == [401] * 20
    assert most == 2
    assert answered_meanwhile
