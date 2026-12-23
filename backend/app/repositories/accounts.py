"""SQL for accounts and sessions."""

from datetime import datetime
from typing import NamedTuple

from sqlalchemy import Connection, delete, insert, select
from sqlalchemy.dialects import postgresql

from app.models import AppUser, Session


class User(NamedTuple):
    id: int
    email: str


def add_user_if_missing(connection: Connection, email: str, password_hash: str) -> None:
    connection.execute(
        postgresql.insert(AppUser)
        .values(email=email, password_hash=password_hash)
        .on_conflict_do_nothing(index_elements=[AppUser.email])
    )


def find_user(connection: Connection, email: str) -> tuple[User, str] | None:
    """The user with this email, and their password hash."""
    row = connection.execute(
        select(AppUser.id, AppUser.email, AppUser.password_hash).where(
            AppUser.email == email
        )
    ).one_or_none()
    return (User(row.id, row.email), row.password_hash) if row else None


def add_session(
    connection: Connection, token_hash: str, user_id: int, expires_at: datetime
) -> None:
    connection.execute(
        insert(Session).values(
            token_hash=token_hash, user_id=user_id, expires_at=expires_at
        )
    )


def find_session_user(
    connection: Connection, token_hash: str, now: datetime
) -> User | None:
    row = connection.execute(
        select(AppUser.id, AppUser.email)
        .join(Session, Session.user_id == AppUser.id)
        .where(Session.token_hash == token_hash, Session.expires_at > now)
    ).one_or_none()
    return User(row.id, row.email) if row else None


def delete_session(connection: Connection, token_hash: str) -> None:
    connection.execute(delete(Session).where(Session.token_hash == token_hash))


def delete_expired_sessions(connection: Connection, now: datetime) -> None:
    connection.execute(delete(Session).where(Session.expires_at <= now))
