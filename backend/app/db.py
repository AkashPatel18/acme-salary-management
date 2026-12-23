from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import DeclarativeBase

MAX_CONNECTIONS = 15


class Base(DeclarativeBase):
    """Parent of every table model. Alembic compares its metadata with the database."""


def build_engine(database_url: str) -> Engine:
    # pool_pre_ping replaces connections that died while the app or database was idle.
    # connect_timeout stops a request hanging when the database cannot be reached.
    # hide_parameters keeps salaries and other values out of error messages and logs.
    return create_engine(
        database_url,
        pool_pre_ping=True,
        hide_parameters=True,
        pool_size=MAX_CONNECTIONS,
        max_overflow=0,
        connect_args={"connect_timeout": 3},
    )


def ping(engine: Engine) -> None:
    """Raise SQLAlchemyError if the database does not answer."""
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
