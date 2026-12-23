"""Runs migrations against DATABASE_URL, using the same settings as the app."""

from logging.config import fileConfig

from alembic import context

from app.db import build_engine
from app.models import Base  # importing the models registers their tables
from app.settings import Settings

if context.config.config_file_name:
    fileConfig(context.config.config_file_name)

with build_engine(Settings().database_url).connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
