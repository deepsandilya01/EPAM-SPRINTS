"""Unit and integration tests for PostgreSQL database foundation and Alembic config."""

from __future__ import annotations

import pathlib
from unittest.mock import MagicMock, patch

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from backend.app.core.config import get_database_url, get_settings
from backend.app.database import (
    NAMING_CONVENTION,
    Base,
    DatabaseConfigError,
    DatabaseConnectionError,
    build_engine,
    get_db,
    get_engine,
    get_session_factory,
    mask_database_url,
    normalize_database_url,
    reset_engine,
    session_scope,
    verify_database_connection,
)
from backend.app.main import app

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]


@pytest.fixture(autouse=True)
def _clean_cached_engine():
    """Ensure cached SQLAlchemy engine is disposed before and after each test."""
    reset_engine()
    yield
    reset_engine()


def test_database_url_normalization_and_ssl_enforcement():
    """Supabase/remote PostgreSQL schemes normalize to postgresql+psycopg with sslmode=require."""
    raw_postgres = "postgres://user:secret@db.example.supabase.co:5432/postgres"
    normalized = normalize_database_url(raw_postgres)
    assert normalized == "postgresql+psycopg://user:secret@db.example.supabase.co:5432/postgres?sslmode=require"

    raw_psycopg2 = "postgresql+psycopg2://user:secret@db.example.supabase.co:6543/postgres?sslmode=verify-full"
    assert (
        normalize_database_url(raw_psycopg2)
        == "postgresql+psycopg://user:secret@db.example.supabase.co:6543/postgres?sslmode=verify-full"
    )

    local_url = "postgresql://user:secret@localhost:5432/reflow"
    assert normalize_database_url(local_url) == "postgresql+psycopg://user:secret@localhost:5432/reflow"

    # Unencoded '@' or '#' in password must be percent-encoded safely without double-encoding
    special_pw_url = "postgresql+psycopg://postgres.proj:my@pass#12@aws-1-ap-southeast-1.pooler.supabase.com:5432/postgres"
    assert (
        normalize_database_url(special_pw_url)
        == "postgresql+psycopg://postgres.proj:my%40pass%2312@aws-1-ap-southeast-1.pooler.supabase.com:5432/postgres?sslmode=require"
    )
    already_encoded_url = "postgresql+psycopg://postgres.proj:my%40pass%2312@aws-1-ap-southeast-1.pooler.supabase.com:5432/postgres?sslmode=require"
    assert normalize_database_url(already_encoded_url) == normalize_database_url(special_pw_url)


def test_mask_database_url_never_exposes_password():
    """Password masking removes credentials from loggable connection strings."""
    masked = mask_database_url("postgresql+psycopg://admin:SuperSecretPass123@host.supabase.co:5432/postgres")
    assert "SuperSecretPass123" not in masked
    assert "***" in masked
    assert mask_database_url("") == "<unset>"


def test_missing_or_invalid_database_url_raises_config_error(monkeypatch):
    """Missing, blank, or non-PostgreSQL DATABASE_URL raises DatabaseConfigError."""
    monkeypatch.setenv("DATABASE_URL", "")
    assert get_database_url() == ""

    with pytest.raises(DatabaseConfigError, match="not configured"):
        get_engine()

    with pytest.raises(DatabaseConfigError, match="Unsupported database scheme"):
        normalize_database_url("mysql://user:pass@localhost:3306/db")

    with pytest.raises(DatabaseConfigError, match="missing a database hostname"):
        normalize_database_url("postgresql+psycopg:///only_db")

    with pytest.raises(DatabaseConfigError, match="missing a database name"):
        normalize_database_url("postgresql+psycopg://user:pass@localhost:5432/")


def test_configuration_loading_from_environment(monkeypatch):
    """Database configuration values load cleanly from environment variables."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pass@localhost:5432/reflow_db")
    assert get_database_url() == "postgresql+psycopg://user:pass@localhost:5432/reflow_db"
    settings = get_settings()
    assert settings.db_pool_size >= 1
    assert settings.db_max_overflow >= 0


def test_lazy_engine_initialization_and_pre_ping(monkeypatch):
    """Engine initializes lazily with pool_pre_ping=True and caches by normalized URL."""
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/reflow_test")
    engine_1 = build_engine()
    assert engine_1.pool._pre_ping is True
    assert engine_1.dialect.name == "postgresql"
    assert engine_1.dialect.driver == "psycopg"
    engine_1.dispose()

    cached_1 = get_engine()
    cached_2 = get_engine()
    assert cached_1 is cached_2


def test_session_factory_and_get_db_cleanup_and_rollback(monkeypatch):
    """get_db yields a working Session, rolls back on exception, and always closes."""
    sqlite_engine = create_engine("sqlite:///:memory:")
    factory = get_session_factory(engine=sqlite_engine)
    assert factory.kw["autoflush"] is False
    assert factory.kw["expire_on_commit"] is False

    # Normal lifecycle: yield session, execute query, close on generator completion
    with patch("backend.app.database.session.get_session_factory", return_value=factory):
        gen = get_db()
        session = next(gen)
        assert session.execute(text("SELECT 1")).scalar_one() == 1
        with pytest.raises(StopIteration):
            next(gen)

    # Exception lifecycle: rollback and close are called
    mock_session = MagicMock()
    mock_factory = MagicMock(return_value=mock_session)
    with patch("backend.app.database.session.get_session_factory", return_value=mock_factory):
        gen = get_db()
        yielded = next(gen)
        assert yielded is mock_session
        with pytest.raises(RuntimeError, match="boom"):
            gen.throw(RuntimeError("boom"))
        mock_session.rollback.assert_called_once()
        mock_session.close.assert_called_once()

    # session_scope commits on clean exit and rolls back on exception
    with session_scope(engine=sqlite_engine) as s:
        assert s.execute(text("SELECT 1")).scalar_one() == 1

    sqlite_engine.dispose()


def test_verify_database_connection_success_and_failure():
    """verify_database_connection returns connected=True on SELECT 1 and sanitizes failures."""
    sqlite_engine = create_engine("sqlite:///:memory:")
    status = verify_database_connection(engine=sqlite_engine)
    assert status["connected"] is True
    assert status["dialect"] == "sqlite"
    sqlite_engine.dispose()

    failing_engine = MagicMock()
    failing_engine.connect.side_effect = OperationalError(
        "SELECT 1", {}, Exception("connection failed for secret_password_xyz")
    )
    with pytest.raises(DatabaseConnectionError) as exc_info:
        verify_database_connection(engine=failing_engine)
    assert "secret_password_xyz" not in exc_info.value.message
    assert exc_info.value.code == "DATABASE_CONNECTION_ERROR"


def test_alembic_config_and_base_metadata_discovery():
    """Alembic configuration exists, Base metadata uses naming convention, and revision 0001 is present."""
    assert Base.metadata.naming_convention == NAMING_CONVENTION

    alembic_ini = REPO_ROOT / "alembic.ini"
    assert alembic_ini.exists(), "alembic.ini must exist at repository root"

    cfg = Config(str(alembic_ini))
    # Verify credentials are never hardcoded in alembic.ini
    assert not (cfg.get_main_option("sqlalchemy.url") or "").strip()

    scripts = ScriptDirectory.from_config(cfg)
    revisions = {rev.revision for rev in scripts.walk_revisions()}
    assert {"0001", "0002", "0003"}.issubset(revisions)
    heads = scripts.get_heads()
    assert heads == ["0003"]


def test_fastapi_existing_health_and_db_health_endpoints(monkeypatch):
    """Existing /health and /api/health stay functional; /api/health/db reports 503 or 200 safely."""
    with TestClient(app) as client:
        root_res = client.get("/health")
        assert root_res.status_code == 200
        assert root_res.json()["status"] == "healthy"

        api_res = client.get("/api/health")
        assert api_res.status_code == 200
        api_data = api_res.json()
        assert api_data["status"] == "healthy"
        assert api_data["node_count"] == 19
        assert api_data["edge_count"] == 21

        # Missing DATABASE_URL -> controlled 503 response
        monkeypatch.setenv("DATABASE_URL", "")
        db_missing_res = client.get("/api/health/db")
        assert db_missing_res.status_code == 503
        missing_data = db_missing_res.json()
        assert missing_data["status"] == "unhealthy"
        assert missing_data["connected"] is False
        assert missing_data["error_code"] == "DATABASE_CONFIG_ERROR"

        # Successful verification -> 200 healthy response
        with patch(
            "backend.app.api.v1.endpoints.health.verify_database_connection",
            return_value={"connected": True, "dialect": "postgresql", "driver": "psycopg"},
        ):
            db_ok_res = client.get("/api/health/db")
            assert db_ok_res.status_code == 200
            assert db_ok_res.json() == {
                "status": "healthy",
                "database": "postgresql",
                "driver": "psycopg",
                "connected": True,
            }


def test_environment_database_url_precedence_over_dotenv_including_mysql_rejection():
    """Explicit environment DATABASE_URL takes precedence over .env (no silent MySQL override)."""
    import os
    import subprocess
    import sys

    # 1. Valid PostgreSQL env override takes precedence over .env
    env_pg = os.environ.copy()
    env_pg["DATABASE_URL"] = "postgresql+psycopg://u:SecretPass99!@localhost:5432/custom_env_db"
    res_pg = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "from backend.app.core.config import get_database_url; "
                "assert get_database_url().endswith('/custom_env_db'); "
                "print('PG_OVERRIDE_OK')"
            ),
        ],
        cwd=str(REPO_ROOT),
        env=env_pg,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert res_pg.returncode == 0, res_pg.stderr
    assert "PG_OVERRIDE_OK" in res_pg.stdout

    # 2. Explicit mysql:// env var is NOT overwritten by .env and raises DatabaseConfigError cleanly
    env_mysql = os.environ.copy()
    env_mysql["DATABASE_URL"] = "mysql://u:SecretPass99!@localhost:3306/legacy_db"
    res_mysql = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "from backend.app.core.config import get_database_url\n"
                "from backend.app.database.connection import DatabaseConfigError, normalize_database_url\n"
                "url = get_database_url()\n"
                "assert url.startswith('mysql://')\n"
                "try:\n"
                "    normalize_database_url(url)\n"
                "    raise AssertionError('Expected DatabaseConfigError')\n"
                "except DatabaseConfigError as exc:\n"
                "    assert 'SecretPass99!' not in exc.message\n"
                "    print('MYSQL_REJECTED_OK')\n"
            ),
        ],
        cwd=str(REPO_ROOT),
        env=env_mysql,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert res_mysql.returncode == 0, res_mysql.stderr
    assert "MYSQL_REJECTED_OK" in res_mysql.stdout

    # 3. Empty env DATABASE_URL remains empty and rejects cleanly without falling back silently
    env_empty = os.environ.copy()
    env_empty["DATABASE_URL"] = ""
    res_empty = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "from backend.app.core.config import get_database_url\n"
                "from backend.app.database.connection import DatabaseConfigError, normalize_database_url\n"
                "assert get_database_url() == ''\n"
                "try:\n"
                "    normalize_database_url(get_database_url())\n"
                "    raise AssertionError('Expected DatabaseConfigError')\n"
                "except DatabaseConfigError:\n"
                "    print('EMPTY_REJECTED_OK')\n"
            ),
        ],
        cwd=str(REPO_ROOT),
        env=env_empty,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert res_empty.returncode == 0, res_empty.stderr
    assert "EMPTY_REJECTED_OK" in res_empty.stdout
