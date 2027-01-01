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
ENV_FILES = (REPO_ROOT / ".env", BASE_DIR.parent / ".env")


def _load_env_files() -> None:
    """Load root common .env first, then backend/.env fallback without overriding OS env."""
    if load_dotenv is None:
        return
    for env_path in ENV_FILES:
        if env_path.is_file():
            load_dotenv(env_path, override=False)


_load_env_files()


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    """Type-safe application configuration settings."""

    app_name: str = "RE:Flow — Supply Chain Graph"
    version: str = "2.0.0"
    environment: str = field(
        default_factory=lambda: os.getenv("ENVIRONMENT", os.getenv("FLASK_ENV", "development"))
    )
    host: str = field(default_factory=lambda: os.getenv("HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(os.getenv("PORT", "5001")))
    debug: bool = field(
        default_factory=lambda: os.getenv("DEBUG", os.getenv("FLASK_DEBUG", "0")).lower()
        in {"1", "true", "yes"}
    )

    dataset_path: pathlib.Path = field(
        default_factory=lambda: BASE_DIR / "data" / "datasets" / "scenario_dataset.json"
    )
    max_traversal_latency_ms: float = 10.0

    database_url: str = field(default_factory=lambda: os.getenv("DATABASE_URL", ""))
    db_pool_size: int = field(default_factory=lambda: int(os.getenv("DB_POOL_SIZE", "5")))
    db_max_overflow: int = field(default_factory=lambda: int(os.getenv("DB_MAX_OVERFLOW", "10")))
    db_pool_timeout: int = field(default_factory=lambda: int(os.getenv("DB_POOL_TIMEOUT", "30")))
    db_pool_recycle: int = field(default_factory=lambda: int(os.getenv("DB_POOL_RECYCLE", "1800")))
    db_echo: bool = field(default_factory=lambda: _env_bool("DB_ECHO", False))

    supabase_url: str = field(default_factory=lambda: os.getenv("SUPABASE_URL", "").strip())
    auth_enabled: bool = field(default_factory=lambda: _env_bool("AUTH_ENABLED", False))


settings = Settings()


def get_settings() -> Settings:
    """Retrieve global settings object."""
    return settings


def _get_env_with_dotenv(name: str, default: str = "") -> str:
    """Read an environment variable, consulting .env files if unset in os.environ."""
    if name not in os.environ:
        _load_env_files()
    return os.getenv(name, default).strip()


def get_database_url() -> str:
    """Read DATABASE_URL from the active environment (supports .env and runtime overrides)."""
    return _get_env_with_dotenv("DATABASE_URL")


def get_test_database_url() -> str:
    """Read TEST_DATABASE_URL from the active environment (supports .env and runtime overrides)."""
    return _get_env_with_dotenv("TEST_DATABASE_URL")


def get_supabase_database_url() -> str:
    """Read SUPABASE_DATABASE_URL from the active environment (supports .env and runtime overrides)."""
    return _get_env_with_dotenv("SUPABASE_DATABASE_URL")


def get_supabase_url() -> str:
    """Read SUPABASE_URL from the active environment (supports .env and runtime overrides)."""
    return _get_env_with_dotenv("SUPABASE_URL")


def is_auth_enabled() -> bool:
    """Read AUTH_ENABLED from the active environment (defaults to False)."""
    if "AUTH_ENABLED" not in os.environ:
        _load_env_files()
    return _env_bool("AUTH_ENABLED", False)
