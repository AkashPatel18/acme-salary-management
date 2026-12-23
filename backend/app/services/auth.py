"""Login rules. Callers pass in the time; nothing here reads the clock."""

from datetime import datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import Connection

from app.repositories import accounts
from app.repositories.accounts import User
from app.services.login_limiter import LoginLimiter

SESSION_LIFETIME = timedelta(hours=8)

_hasher = PasswordHasher()  # Argon2id with the library's recommended settings
# Checked when the email is unknown, so that the reply takes as long as for a real one.
_DUMMY_HASH = _hasher.hash(token_urlsafe())


class WrongCredentials(Exception):
    pass


class TooManyAttempts(Exception):
    def __init__(self, retry_after: int) -> None:
        self.retry_after = retry_after  # seconds


def normalise_email(email: str) -> str:
    return email.strip().lower()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def log_in(
    connection: Connection,
    limiter: LoginLimiter,
    email: str,
    password: str,
    now: datetime,
) -> tuple[User, str]:
    """Return the user and the token of their new session."""
    email = normalise_email(email)
    if retry_after := limiter.start_attempt(email, now):
        raise TooManyAttempts(retry_after)

    found = accounts.find_user(connection, email)
    try:
        _hasher.verify(found[1] if found else _DUMMY_HASH, password)
    except VerifyMismatchError:
        raise WrongCredentials from None
    if not found:
        raise WrongCredentials
    limiter.reset(email)

    user = found[0]
    token = token_urlsafe()
    accounts.delete_expired_sessions(connection, now)
    accounts.add_session(
        connection, _hash_token(token), user.id, now + SESSION_LIFETIME
    )
    return user, token


def find_user(connection: Connection, token: str, now: datetime) -> User | None:
    return accounts.find_session_user(connection, _hash_token(token), now)


def log_out(connection: Connection, token: str) -> None:
    accounts.delete_session(connection, _hash_token(token))


def _hash_token(token: str) -> str:
    """A fast hash is enough here: unlike a password, a random token is unguessable."""
    return sha256(token.encode()).hexdigest()
