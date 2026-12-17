"""PostgreSQL / Supabase SQLAlchemy 2.x engine and connectivity management."""

from __future__ import annotations

import logging
import os
import threading
from typing import Any
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit, urlunsplit

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from backend.app.core.config import get_database_url, get_settings
from backend.app.core.exceptions import ReflowException

logger = logging.getLogger(__name__)

_ENGINE_LOCK = threading.RLock()
_CACHED_ENGINE: Engine | None = None
_CACHED_URL: str | None = None

_POSTGRES_SCHEMES = {
    "postgres",
    "postgresql",
    "postgresql+psycopg",
    "postgresql+psycopg2",
}
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class DatabaseConfigError(ReflowException):
    """Raised when DATABASE_URL is missing, empty, or malformed."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code="DATABASE_CONFIG_ERROR", details=details)


class DatabaseConnectionError(ReflowException):
    """Raised when the PostgreSQL database is unreachable or fails health checks."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code="DATABASE_CONNECTION_ERROR", details=details)


class DatabaseEmptyError(ReflowException):
    """Raised when PostgreSQL is reachable but contains no usable canonical graph data."""

    def __init__(
        self,
        message: str = "PostgreSQL database contains no usable supply-chain graph records.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code="DATABASE_EMPTY", details=details)


def mask_database_url(url: str) -> str:
    """Return a log-safe connection string with any password masked."""
    if not url:
        return "<unset>"
    try:
        parts = urlsplit(url)
        if parts.password is None:
            return url
        user = parts.username or ""
        host = parts.hostname or ""
        port = f":{parts.port}" if parts.port else ""
        netloc = f"{user}:***@{host}{port}" if user else f"***@{host}{port}"
        return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))
    except Exception:
        return "<redacted-database-url>"


def normalize_database_url(raw_url: str | None) -> str:
    """Validate and normalize a PostgreSQL URL to the Psycopg 3 SQLAlchemy scheme.

    Converts ``postgres://``, ``postgresql://``, and ``postgresql+psycopg2://``
    into ``postgresql+psycopg://``. Automatically enforces ``sslmode=require``
    for non-local hosts (such as Supabase) when ``sslmode`` is not already set.
    """
    if raw_url is None or not str(raw_url).strip():
        raise DatabaseConfigError(
            "DATABASE_URL environment variable is not configured. "
            "Set DATABASE_URL=postgresql+psycopg://username:password@host:port/database?sslmode=require"
        )

    cleaned = str(raw_url).strip()
    if "://" not in cleaned:
        raise DatabaseConfigError(
            "Unsupported database scheme 'none'. Expected a PostgreSQL URL (postgresql+psycopg://...)."
        )

    raw_scheme, rest = cleaned.split("://", 1)
    scheme = raw_scheme.lower()
    if scheme not in _POSTGRES_SCHEMES:
        raise DatabaseConfigError(
            f"Unsupported database scheme '{raw_scheme or 'none'}'. "
            "Expected a PostgreSQL URL (postgresql+psycopg://...)."
        )

    if "/" in rest:
        authority, tail = rest.split("/", 1)
        path_and_more = f"/{tail}"
    else:
        authority = rest
        path_and_more = ""

    # Pre-encode credentials in the authority section before urlsplit() so
    # unencoded '@', '#', or '?' inside passwords do not break host/query parsing.
    if "@" in authority:
        userinfo, hostport = authority.rsplit("@", 1)
        if ":" in userinfo:
            raw_user, raw_pass = userinfo.split(":", 1)
            safe_user = quote(unquote(raw_user), safe="")
            safe_pass = quote(unquote(raw_pass), safe="")
            safe_authority = f"{safe_user}:{safe_pass}@{hostport}"
        else:
            safe_user = quote(unquote(userinfo), safe="")
            safe_authority = f"{safe_user}@{hostport}"
    else:
        safe_authority = authority

    parts = urlsplit(f"postgresql+psycopg://{safe_authority}{path_and_more}")

    if not parts.hostname:
        raise DatabaseConfigError("DATABASE_URL is missing a database hostname.")

    db_name = parts.path.lstrip("/")
    if not db_name:
        raise DatabaseConfigError("DATABASE_URL is missing a database name.")

    query_params = dict(parse_qsl(parts.query, keep_blank_values=True))
    is_local = parts.hostname.lower() in _LOCAL_HOSTS
    if not is_local and "sslmode" not in query_params:
        query_params["sslmode"] = "require"

    normalized_query = urlencode(query_params)
    return urlunsplit(
        ("postgresql+psycopg", parts.netloc, parts.path, normalized_query, parts.fragment)
    )


def build_engine(database_url: str | None = None) -> Engine:
    """Construct a configured SQLAlchemy 2.x Engine without opening a connection."""
    raw_url = database_url if database_url is not None else get_database_url()
    normalized_url = normalize_database_url(raw_url)
    settings = get_settings()

    pool_size = int(os.getenv("DB_POOL_SIZE", str(settings.db_pool_size)))
    max_overflow = int(os.getenv("DB_MAX_OVERFLOW", str(settings.db_max_overflow)))
    pool_timeout = int(os.getenv("DB_POOL_TIMEOUT", str(settings.db_pool_timeout)))
    pool_recycle = int(os.getenv("DB_POOL_RECYCLE", str(settings.db_pool_recycle)))
    connect_timeout = int(os.getenv("DB_CONNECT_TIMEOUT", "10"))
    echo = os.getenv("DB_ECHO", str(settings.db_echo)).strip().lower() in {"1", "true", "yes", "on"}

    logger.debug("Initializing SQLAlchemy engine for %s", mask_database_url(normalized_url))

    return create_engine(
        normalized_url,
        pool_pre_ping=True,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=pool_timeout,
        pool_recycle=pool_recycle,
        connect_args={"connect_timeout": connect_timeout},
        echo=echo,
    )


def get_engine(database_url: str | None = None) -> Engine:
    """Return the lazily initialized singleton SQLAlchemy Engine."""
    global _CACHED_ENGINE, _CACHED_URL

    raw_url = database_url if database_url is not None else get_database_url()
    normalized_url = normalize_database_url(raw_url)

    with _ENGINE_LOCK:
        if _CACHED_ENGINE is not None and _CACHED_URL == normalized_url:
            return _CACHED_ENGINE

        if _CACHED_ENGINE is not None:
            _CACHED_ENGINE.dispose()

        _CACHED_ENGINE = build_engine(normalized_url)
        _CACHED_URL = normalized_url
        return _CACHED_ENGINE


def reset_engine() -> None:
    """Dispose the cached SQLAlchemy Engine (for shutdown or isolated tests)."""
    global _CACHED_ENGINE, _CACHED_URL
    with _ENGINE_LOCK:
        if _CACHED_ENGINE is not None:
            _CACHED_ENGINE.dispose()
            _CACHED_ENGINE = None
            _CACHED_URL = None


def verify_database_connection(engine: Engine | None = None) -> dict[str, Any]:
    """Execute a lightweight ``SELECT 1`` probe to verify PostgreSQL connectivity."""
    target_engine = engine if engine is not None else get_engine()
    try:
        with target_engine.connect() as conn:
            result = conn.execute(text("SELECT 1")).scalar_one()
        return {
            "connected": result == 1,
            "dialect": target_engine.dialect.name,
            "driver": target_engine.dialect.driver,
        }
    except SQLAlchemyError as exc:
        raise DatabaseConnectionError(
            "Unable to establish connection to PostgreSQL database.",
            details={"reason": type(exc).__name__},
        ) from exc


__all__ = [
    "DatabaseConfigError",
    "DatabaseConnectionError",
    "DatabaseEmptyError",
    "build_engine",
    "get_engine",
    "mask_database_url",
    "normalize_database_url",
    "reset_engine",
    "verify_database_connection",
]
