from __future__ import annotations

import os
import pathlib
import sys
from logging.config import fileConfig
from urllib.parse import urlsplit

from sqlalchemy import create_engine, event, pool

from alembic import context

# Ensure repository root is importable when running `alembic` CLI
REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.core.config import (  # noqa: E402
    get_database_url,
    get_supabase_database_url,
    get_test_database_url,
)
from backend.app.database import models as _orm_models  # noqa: E402, F401
from backend.app.database.base import Base  # noqa: E402
from backend.app.database.connection import (  # noqa: E402
    DatabaseConfigError,
    normalize_database_url,
)

# Alembic Config object providing access to values within alembic.ini
config = context.config

# Interpret the config file for Python logging
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Centralized declarative metadata for autogenerate support.
# Future phase model modules must be imported above or via backend.app.database.base.
target_metadata = Base.metadata


def _resolve_target_name() -> str:
    """Determine explicit migration target ('local', 'test', or 'supabase')."""
    try:
        x_args = context.get_x_argument(as_dictionary=True)
    except Exception:
        x_args = {}
    raw_target = (
        x_args.get("target")
        or os.getenv("ALEMBIC_TARGET", "")
        or "local"
    )
    target = str(raw_target).strip().lower()
    if target not in {"local", "test", "supabase"}:
        raise DatabaseConfigError(
            f"Unsupported ALEMBIC_TARGET '{raw_target}'. Allowed values: local, test, supabase."
        )
    return target


def _block_supabase_downgrade(target: str) -> None:
    """Prevent accidental alembic downgrade commands when targeting remote Supabase."""
    if target != "supabase" or config.cmd_opts is None:
        return
    cmd_fn = getattr(config.cmd_opts, "cmd", None)
    if isinstance(cmd_fn, (list, tuple)) and cmd_fn:
        cmd_name = getattr(cmd_fn[0], "__name__", "")
    else:
        cmd_name = getattr(cmd_fn, "__name__", "")
    if cmd_name == "downgrade":
        raise DatabaseConfigError(
            "Destructive alembic downgrade operations are blocked for target 'supabase'."
        )


def _is_supabase_host(hostname: str | None) -> bool:
    host = (hostname or "").strip().lower()
    return host.endswith(".supabase.co") or host.endswith(".supabase.com") or ".supabase." in host


def _resolve_sqlalchemy_url() -> str:
    """Resolve and validate the Alembic target URL without storing secrets in alembic.ini.

    Precedence:
    1. Explicit programmatic ``sqlalchemy.url`` (preserves isolated local/test runs).
    2. Explicit ``-x target=...`` or ``ALEMBIC_TARGET`` (``local`` default, ``test``, ``supabase``).
    """
    explicit_url = (config.get_main_option("sqlalchemy.url") or "").strip()
    if explicit_url:
        if explicit_url.startswith("sqlite"):
            return explicit_url
        return normalize_database_url(explicit_url)

    target = _resolve_target_name()
    _block_supabase_downgrade(target)

    if target == "supabase":
        raw_url = get_supabase_database_url()
        if not raw_url:
            raise DatabaseConfigError(
                "SUPABASE_DATABASE_URL is not configured for ALEMBIC_TARGET=supabase."
            )
        normalized = normalize_database_url(raw_url)
        host = urlsplit(normalized).hostname
        if not _is_supabase_host(host):
            raise DatabaseConfigError(
                f"ALEMBIC_TARGET=supabase resolved to non-Supabase host '{host}'."
            )
        return normalized

    if target == "test":
        raw_url = get_test_database_url()
        if not raw_url:
            raise DatabaseConfigError(
                "TEST_DATABASE_URL is not configured for ALEMBIC_TARGET=test."
            )
        normalized = normalize_database_url(raw_url)
        host = urlsplit(normalized).hostname
        if _is_supabase_host(host):
            raise DatabaseConfigError(
                "Safety check failed: TEST_DATABASE_URL must never point to Supabase."
            )
        return normalized

    normalized = normalize_database_url(get_database_url())
    host = urlsplit(normalized).hostname
    if _is_supabase_host(host):
        raise DatabaseConfigError(
            "Safety check failed: default 'local' target resolved to a Supabase host. "
            "Use ALEMBIC_TARGET=supabase or `-x target=supabase` explicitly for remote migrations."
        )
    return normalized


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
