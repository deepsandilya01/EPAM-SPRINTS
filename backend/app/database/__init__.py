"""RE:Flow Sprint 3 Phase 1 — PostgreSQL / SQLAlchemy 2.x Database Foundation."""

from __future__ import annotations

from backend.app.database.base import NAMING_CONVENTION, Base
from backend.app.database.connection import (
    DatabaseConfigError,
    DatabaseConnectionError,
    build_engine,
    get_engine,
    mask_database_url,
    normalize_database_url,
    reset_engine,
    verify_database_connection,
)
from backend.app.database.session import (
    get_db,
    get_session_factory,
    session_scope,
)

__all__ = [
    "Base",
    "NAMING_CONVENTION",
    "DatabaseConfigError",
    "DatabaseConnectionError",
    "build_engine",
    "get_engine",
    "get_session_factory",
    "get_db",
    "session_scope",
    "mask_database_url",
    "normalize_database_url",
    "reset_engine",
    "verify_database_connection",
]
