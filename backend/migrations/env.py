"""Alembic environment. Uses the app's engine settings and models, so there is one source of truth."""

from alembic import context
from sqlalchemy import text

from app import models  # noqa: F401  (registers every table on Base.metadata)
from app.config import get_settings
from app.db import Base, _make_engine

# Any constant works; it just has to be the same for every process that migrates this database.
MIGRATION_LOCK_ID = 7_274_727


def _url() -> str:
    # Tests pass a throwaway database through the Alembic config; everything else uses DATABASE_URL.
    return context.config.get_main_option("sqlalchemy.url") or get_settings().database_url


def run_migrations_offline() -> None:
    context.configure(url=_url(), target_metadata=Base.metadata, literal_binds=True,
                      render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = _make_engine(_url())
    with engine.connect() as connection:
        postgres = connection.dialect.name == "postgresql"
        if postgres:
            # Several API pods start together and each runs `alembic upgrade head` in an init container.
            # The advisory lock makes them take turns; the later ones then find nothing to do.
            connection.execute(text("SELECT pg_advisory_lock(:id)"), {"id": MIGRATION_LOCK_ID})
            connection.commit()
        try:
            # render_as_batch lets ALTER-style migrations work on SQLite too.
            context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True,
                              compare_type=True)
            with context.begin_transaction():
                context.run_migrations()
        finally:
            if postgres:
                connection.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": MIGRATION_LOCK_ID})
                connection.commit()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
