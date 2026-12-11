from __future__ import annotations

import pathlib
import sys
from logging.config import fileConfig

from sqlalchemy import create_engine, event, pool

from alembic import context

# Ensure repository root is importable when running `alembic` CLI
REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.core.config import get_database_url  # noqa: E402
from backend.app.database import models as _orm_models  # noqa: E402, F401
from backend.app.database.base import Base  # noqa: E402
from backend.app.database.connection import normalize_database_url  # noqa: E402

# Alembic Config object providing access to values within alembic.ini
config = context.config

# Interpret the config file for Python logging
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Centralized declarative metadata for autogenerate support.
# Future phase model modules must be imported above or via backend.app.database.base.
target_metadata = Base.metadata


def _resolve_sqlalchemy_url() -> str:
    """Resolve and normalize DATABASE_URL without storing secrets in alembic.ini.

    An explicit programmatic ``sqlalchemy.url`` (used by isolated local tests)
    takes precedence over ``DATABASE_URL`` so tests never touch remote DBs.
    """
    explicit_url = (config.get_main_option("sqlalchemy.url") or "").strip()
    if explicit_url:
        if explicit_url.startswith("sqlite"):
            return explicit_url
        return normalize_database_url(explicit_url)
    return normalize_database_url(get_database_url())


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode without creating an Engine."""
    url = _resolve_sqlalchemy_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
        compare_server_default=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode using a short-lived NullPool Engine."""
    url = _resolve_sqlalchemy_url()
    connectable = create_engine(url, poolclass=pool.NullPool)

    if url.startswith("sqlite"):
        @event.listens_for(connectable, "connect")
        def _enable_sqlite_fk(dbapi_conn, _conn_record):
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
