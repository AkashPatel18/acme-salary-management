"""What routes need from the app: a database connection, the time and the user."""

from collections.abc import AsyncIterator, Iterator
from datetime import datetime
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import Connection

from app.repositories.accounts import User
from app.services import auth


# Requests run in a limited number of threads, and a request changes thread between
# steps. If requests waited for a connection inside a thread, they could fill every
# thread while the requests holding the connections need one to finish: a deadlock.
# So they wait here first, before they hold a thread or a connection.
async def db_slot(request: Request) -> AsyncIterator[None]:
    async with request.app.state.db_slots:
        yield


async def login_slot(request: Request) -> AsyncIterator[None]:
    """Take this before `db_slot`, so that waiting logins do not hold connections."""
    async with request.app.state.login_slots:
        yield


def get_connection(
    request: Request, _: Annotated[None, Depends(db_slot, scope="function")]
) -> Iterator[Connection]:
    """One transaction per request, undone if the request fails."""
    with request.app.state.engine.begin() as connection:
        yield connection


def get_now(request: Request) -> datetime:
    now: datetime = request.app.state.clock()
    return now


# scope="function" commits before the response is sent. By default FastAPI would commit
# afterwards, and the browser could use a session that is not saved yet.
Db = Annotated[Connection, Depends(get_connection, scope="function")]
Now = Annotated[datetime, Depends(get_now)]


def require_token(session: Annotated[str | None, Cookie()] = None) -> str:
    if not session:
        raise HTTPException(status_code=401, detail="Not signed in")
    return session


SessionToken = Annotated[str, Depends(require_token)]


# The token comes first, so that a request without one never opens a connection.
def require_user(token: SessionToken, connection: Db, now: Now) -> User:
    user = auth.find_user(connection, token, now)
    if user is None:
        raise HTTPException(status_code=401, detail="Not signed in")
    return user


CurrentUser = Annotated[User, Depends(require_user)]


async def require_user_before_upload(
    token: SessionToken, request: Request, now: Now
) -> User:
    """The same check, for routes that read a large body afterwards. Db stays open until
    the route has finished, so a few slow uploads could keep everybody else waiting.
    This returns its connection at once."""

    def check() -> User:
        with request.app.state.engine.begin() as connection:
            return require_user(token, connection, now)

    async with request.app.state.db_slots:
        return await run_in_threadpool(check)
