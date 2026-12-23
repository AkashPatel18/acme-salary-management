from datetime import UTC, datetime, timedelta
from http.cookies import Morsel, SimpleCookie

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Connection, Engine, text
from starlette.types import Message, Receive, Scope, Send

from app.services.login_limiter import LoginLimiter
from tests.conftest import EMAIL, PASSWORD, FakeClock


def log_in(
    client: TestClient, email: str = EMAIL, password: str = PASSWORD
) -> Response:
    return client.post("/api/auth/login", json={"email": email, "password": password})


def fail_to_log_in(client: TestClient, times: int, email: str = EMAIL) -> None:
    for _ in range(times):
        assert log_in(client, email, "wrong").status_code == 401


def session_cookie(response: Response) -> Morsel[str]:
    return SimpleCookie(response.headers["set-cookie"])["session"]


def test_login_starts_a_session(login_client: TestClient) -> None:
    response = log_in(login_client)

    assert response.status_code == 200
    assert response.json() == {"email": EMAIL}
    me = login_client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json() == {"email": EMAIL}


def test_the_session_cookie_is_locked_down(login_client: TestClient) -> None:
    cookie = session_cookie(log_in(login_client))

    assert cookie["httponly"] is True
    assert cookie["secure"] is True
    assert cookie["samesite"].lower() == "strict"
    assert cookie["path"] == "/"
    assert cookie["max-age"] == str(8 * 60 * 60)


def test_email_ignores_case_and_surrounding_spaces(login_client: TestClient) -> None:
    response = log_in(login_client, email="  HR.Manager@ACME.example ")

    assert response.status_code == 200
    assert response.json() == {"email": EMAIL}


def test_wrong_email_and_wrong_password_look_the_same(login_client: TestClient) -> None:
    wrong_email = log_in(login_client, email="nobody@acme.example")
    wrong_password = log_in(login_client, password="wrong")  # noqa: S106

    assert wrong_email.status_code == wrong_password.status_code == 401
    assert wrong_email.content == wrong_password.content
    assert "set-cookie" not in wrong_email.headers
    assert "set-cookie" not in wrong_password.headers


@pytest.mark.parametrize(
    "body",
    [
        '{"password": "hunter2"}',
        '{"email": null, "password": "hunter2"}',
        '{"email": "hr.manager@acme.example", "password": ["hunter2"]}',
        '{"email": "hr.manager@acme.example", "password": "hunter2\\ud800"}',
        '{"email": "hr.manager@acme.example", "password": "' + "hunter2" * 100 + '"}',
        '{"email": "null-byte\\u0000@acme.example", "password": "hunter2"}',
        '["hunter2"]',
        '{"email": "hr.manager@acme.example", "password": "hunter2"',
    ],
    ids=[
        "no email",
        "null email",
        "list password",
        "half a character",
        "long password",
        "null byte",
        "list",
        "not JSON",
    ],
)
def test_malformed_login_is_422_and_does_not_repeat_the_password(
    login_client: TestClient, body: str
) -> None:
    response = login_client.post(
        "/api/auth/login", content=body, headers={"content-type": "application/json"}
    )

    assert response.status_code == 422
    assert "hunter2" not in response.text


def test_password_and_token_are_only_stored_as_hashes_and_never_logged(
    login_client: TestClient, connection: Connection, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    token = session_cookie(log_in(login_client)).value

    users = connection.scalars(text("SELECT app_user::text FROM app_user")).all()
    sessions = connection.scalars(text("SELECT session::text FROM session")).all()

    assert len(users) == len(sessions) == 1
    assert "$argon2id$" in users[0]
    for secret in (PASSWORD, token):
        assert secret not in users[0] + sessions[0] + caplog.text
        # A binary column is shown as hex.
        assert secret.encode().hex() not in users[0] + sessions[0]


def test_logout_ends_the_session_on_the_server(login_client: TestClient) -> None:
    token = session_cookie(log_in(login_client)).value

    response = login_client.post("/api/auth/logout")

    assert response.status_code == 204
    assert "session" not in login_client.cookies
    login_client.cookies.set("session", token)  # someone kept a copy
    assert login_client.get("/api/auth/me").status_code == 401


def test_an_invented_token_is_rejected(login_client: TestClient) -> None:
    login_client.cookies.set("session", "invented")

    assert login_client.get("/api/auth/me").status_code == 401


def test_a_session_ends_8_hours_after_login_even_if_used(
    login_client: TestClient, clock: FakeClock
) -> None:
    log_in(login_client)

    clock.advance(hours=8, seconds=-1)
    assert login_client.get("/api/auth/me").status_code == 200

    clock.advance(seconds=1)
    assert login_client.get("/api/auth/me").status_code == 401


def test_five_failures_block_the_email_until_a_minute_has_passed(
    login_client: TestClient, clock: FakeClock
) -> None:
    fail_to_log_in(login_client, times=4)
    fail_to_log_in(login_client, times=1, email=" HR.MANAGER@acme.example")

    clock.advance(seconds=20)
    blocked = log_in(login_client)
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"] == "40"
    assert "set-cookie" not in blocked.headers

    clock.advance(seconds=39)
    assert log_in(login_client).status_code == 429

    # Attempts made while blocked do not extend the block.
    clock.advance(seconds=1)
    assert log_in(login_client).status_code == 200


def test_a_block_does_not_affect_other_emails(login_client: TestClient) -> None:
    """Unknown emails are blocked too, or a 429 would reveal which accounts exist."""
    fail_to_log_in(login_client, times=5, email="nobody@acme.example")

    assert log_in(login_client, email="nobody@acme.example").status_code == 429
    assert log_in(login_client).status_code == 200


def test_failures_more_than_a_minute_apart_do_not_add_up(
    login_client: TestClient, clock: FakeClock
) -> None:
    fail_to_log_in(login_client, times=4)
    clock.advance(seconds=60)
    fail_to_log_in(login_client, times=1)

    assert log_in(login_client).status_code == 200


def test_a_successful_login_resets_the_count(login_client: TestClient) -> None:
    fail_to_log_in(login_client, times=4)
    assert log_in(login_client).status_code == 200
    fail_to_log_in(login_client, times=4)

    assert log_in(login_client).status_code == 200


def test_an_unknown_email_still_costs_a_password_check(
    login_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without it, a faster reply would reveal which accounts exist."""
    checks = []
    verify = PasswordHasher.verify

    def counted_verify(self: PasswordHasher, stored: str, password: str) -> bool:
        checks.append(password)
        return verify(self, stored, password)

    monkeypatch.setattr(PasswordHasher, "verify", counted_verify)

    assert log_in(login_client, email="nobody@acme.example").status_code == 401
    assert checks == [PASSWORD]


def test_the_session_is_saved_before_the_browser_hears_about_it(
    login_client: TestClient, engine: Engine
) -> None:
    saved = []

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        async def look_then_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                with engine.connect() as connection:
                    saved.append(
                        connection.scalar(text("SELECT count(*) FROM session"))
                    )
            await send(message)

        await login_client.app(scope, receive, look_then_send)

    assert log_in(TestClient(app)).status_code == 200
    assert saved == [1]


def test_logging_in_deletes_expired_sessions(
    login_client: TestClient, clock: FakeClock, connection: Connection
) -> None:
    log_in(login_client)
    clock.advance(hours=8)
    log_in(login_client)

    assert connection.scalar(text("SELECT count(*) FROM session")) == 1


def test_old_failures_are_forgotten_so_memory_does_not_grow() -> None:
    limiter = LoginLimiter()
    now = datetime(2026, 1, 5, tzinfo=UTC)

    limiter.start_attempt("old@acme.example", now)
    limiter.start_attempt("new@acme.example", now + timedelta(minutes=1))

    assert list(limiter._failures) == ["new@acme.example"]


@pytest.mark.parametrize(
    ("method", "path", "status"),
    [
        ("GET", "/api/health", 200),
        ("GET", "/api/auth/me", 401),
        ("GET", "/api/nope", 404),
        ("POST", "/api/auth/login", 422),
    ],
)
def test_api_answers_are_never_stored_by_the_browser(
    login_client: TestClient, method: str, path: str, status: int
) -> None:
    response = login_client.request(method, path)

    assert response.status_code == status
    assert response.headers["cache-control"] == "no-store"
