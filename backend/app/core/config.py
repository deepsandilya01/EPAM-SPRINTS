from __future__ import annotations

import os
import pathlib
from dataclasses import dataclass, field

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
REPO_ROOT = BASE_DIR.parent.parent

if load_dotenv is not None:
    _existing_db_url = os.getenv("DATABASE_URL", "").strip().lower()
    load_dotenv(REPO_ROOT / ".env", override=_existing_db_url.startswith("mysql"))


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    """Type-safe application configuration settings."""

    app_name: str = "RE:Flow — Supply Chain Graph"
    version: str = "1.0.0"
    environment: str = field(
        default_factory=lambda: os.getenv("ENVIRONMENT", os.getenv("FLASK_ENV", "development"))
    )
    host: str = field(default_factory=lambda: os.getenv("HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(os.getenv("PORT", "5050")))
    debug: bool = field(default_factory=lambda: os.getenv("FLASK_DEBUG", "0") == "1")

    # Canonical dataset path
    dataset_path: pathlib.Path = field(
        default_factory=lambda: BASE_DIR / "data" / "datasets" / "scenario_dataset.json"
    )

    # SLA Performance Thresholds
    max_traversal_latency_ms: float = 10.0

    # Database configuration (PostgreSQL / Supabase via SQLAlchemy 2.x + Psycopg 3)
    database_url: str = field(default_factory=lambda: os.getenv("DATABASE_URL", ""))
    db_pool_size: int = field(default_factory=lambda: int(os.getenv("DB_POOL_SIZE", "5")))
    db_max_overflow: int = field(default_factory=lambda: int(os.getenv("DB_MAX_OVERFLOW", "10")))
    db_pool_timeout: int = field(default_factory=lambda: int(os.getenv("DB_POOL_TIMEOUT", "30")))
    db_pool_recycle: int = field(default_factory=lambda: int(os.getenv("DB_POOL_RECYCLE", "1800")))
    db_echo: bool = field(default_factory=lambda: _env_bool("DB_ECHO", False))


# Global singleton settings instance
settings = Settings()


def get_settings() -> Settings:
    """Retrieve global settings object."""
    return settings


def get_database_url() -> str:
    """Read DATABASE_URL from the active environment (supports .env and runtime overrides)."""
    if load_dotenv is not None and "DATABASE_URL" not in os.environ:
        load_dotenv(REPO_ROOT / ".env", override=False)
    return os.getenv("DATABASE_URL", "").strip()


def get_test_database_url() -> str:
    """Read TEST_DATABASE_URL from the active environment (supports .env and runtime overrides)."""
    if load_dotenv is not None and "TEST_DATABASE_URL" not in os.environ:
        load_dotenv(REPO_ROOT / ".env", override=False)
    return os.getenv("TEST_DATABASE_URL", "").strip()


def get_supabase_database_url() -> str:
    """Read SUPABASE_DATABASE_URL from the active environment (supports .env and runtime overrides)."""
    if load_dotenv is not None and "SUPABASE_DATABASE_URL" not in os.environ:
        load_dotenv(REPO_ROOT / ".env", override=False)
    return os.getenv("SUPABASE_DATABASE_URL", "").strip()
