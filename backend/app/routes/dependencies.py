"""What routes need from the app: a database connection, the time and the user."""

from collections.abc import Iterator
from datetime import datetime
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Request
from sqlalchemy import Connection

from app.repositories.accounts import User
from app.services import auth


def get_connection(request: Request) -> Iterator[Connection]:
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
SessionToken = Annotated[str | None, Cookie(alias="session")]


def require_user(connection: Db, now: Now, token: SessionToken = None) -> User:
    user = auth.find_user(connection, token, now) if token else None
    if user is None:
        raise HTTPException(status_code=401, detail="Not signed in")
    return user


CurrentUser = Annotated[User, Depends(require_user)]
