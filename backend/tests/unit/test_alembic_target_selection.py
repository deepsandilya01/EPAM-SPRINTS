"""Unit tests for Phase 2 safe Alembic target selection and safeguards."""

from __future__ import annotations

import pathlib
from types import SimpleNamespace

import pytest
from alembic.config import Config

from alembic import command
from backend.app.core.config import (
    get_database_url,
    get_supabase_database_url,
    get_test_database_url,
)
from backend.app.database.connection import DatabaseConfigError

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
ALEMBIC_INI = REPO_ROOT / "alembic.ini"


def test_env_database_url_helpers_read_separate_targets(monkeypatch):
    """Local, test, and Supabase URLs remain strictly separated."""
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pw@localhost:5432/reflow_db")
    monkeypatch.setenv("TEST_DATABASE_URL", "postgresql://user:pw@localhost:5432/reflow_test_db")
    monkeypatch.setenv(
        "SUPABASE_DATABASE_URL",
        "postgresql://postgres.ref:pw@aws-0-ap-northeast-2.pooler.supabase.com:5432/postgres",
    )
    assert get_database_url().endswith("/reflow_db")
    assert get_test_database_url().endswith("/reflow_test_db")
    assert "pooler.supabase.com" in get_supabase_database_url()


def test_alembic_target_selection_and_safeguards(monkeypatch, capsys):
    """Verify explicit target selection and mutual safeguards between local/test/supabase."""
    monkeypatch.setenv("DATABASE_URL", "postgresql://reflow_user:pw@localhost:5432/reflow_db")
    monkeypatch.setenv(
        "TEST_DATABASE_URL", "postgresql://reflow_user:pw@localhost:5432/reflow_test_db"
    )
    monkeypatch.setenv(
        "SUPABASE_DATABASE_URL",
        "postgresql://postgres.proj:my@pass@aws-0-ap-northeast-2.pooler.supabase.com:5432/postgres",
    )

    # Default (local) succeeds against local DB without touching Supabase
    monkeypatch.delenv("ALEMBIC_TARGET", raising=False)
    cfg = Config(str(ALEMBIC_INI))
    command.upgrade(cfg, "head", sql=True)
    assert "CREATE TABLE suppliers" in capsys.readouterr().out

    # Local target blocks accidental Supabase URL in DATABASE_URL
    with monkeypatch.context() as m:
        m.setenv(
            "DATABASE_URL",
            "postgresql://postgres.proj:pw@aws-0-ap-northeast-2.pooler.supabase.com:5432/postgres",
        )
        with pytest.raises(DatabaseConfigError, match="Use ALEMBIC_TARGET=supabase"):
            command.upgrade(Config(str(ALEMBIC_INI)), "head", sql=True)

    # Explicit test target resolves TEST_DATABASE_URL and blocks Supabase
    monkeypatch.setenv("ALEMBIC_TARGET", "test")
    command.upgrade(Config(str(ALEMBIC_INI)), "head", sql=True)
    capsys.readouterr()

    with monkeypatch.context() as m:
        m.setenv(
            "TEST_DATABASE_URL",
            "postgresql://postgres.proj:pw@aws-0-ap-northeast-2.pooler.supabase.com:5432/postgres",
        )
        with pytest.raises(DatabaseConfigError, match="TEST_DATABASE_URL must never point to Supabase"):
            command.upgrade(Config(str(ALEMBIC_INI)), "head", sql=True)

    # Explicit supabase target resolves SUPABASE_DATABASE_URL and blocks localhost
    monkeypatch.setenv("ALEMBIC_TARGET", "supabase")
    command.upgrade(Config(str(ALEMBIC_INI)), "head", sql=True)
    capsys.readouterr()

    with monkeypatch.context() as m:
        m.setenv("SUPABASE_DATABASE_URL", "postgresql://user:pw@localhost:5432/reflow_db")
        with pytest.raises(DatabaseConfigError, match="non-Supabase host"):
            command.upgrade(Config(str(ALEMBIC_INI)), "head", sql=True)

    # Invalid target fails loudly
    monkeypatch.setenv("ALEMBIC_TARGET", "staging")
    with pytest.raises(DatabaseConfigError, match="Unsupported ALEMBIC_TARGET"):
        command.upgrade(Config(str(ALEMBIC_INI)), "head", sql=True)


def test_alembic_blocks_downgrade_on_supabase(monkeypatch):
    """Destructive alembic downgrade must be rejected when target is supabase."""
    monkeypatch.setenv("ALEMBIC_TARGET", "supabase")
    monkeypatch.setenv(
        "SUPABASE_DATABASE_URL",
        "postgresql://postgres.proj:pw@aws-0-ap-northeast-2.pooler.supabase.com:5432/postgres",
    )
    cfg = Config(str(ALEMBIC_INI))

    def downgrade():
        pass

    cfg.cmd_opts = SimpleNamespace(cmd=(downgrade,))
    with pytest.raises(DatabaseConfigError, match="downgrade operations are blocked"):
        command.downgrade(cfg, "0002:0001", sql=True)
