"""Phase 4 Workstream A & B tests: FastAPI lifespan, startup gating, shutdown, and GraphService singleton."""

from __future__ import annotations

import importlib
import pathlib
import subprocess
import sys

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event

from alembic import command
from backend.app.database import (
    DatabaseConfigError,
    DatabaseConnectionError,
    DatabaseEmptyError,
)
from backend.app.database.seeds import run_scenario_seed
from backend.app.main import create_app
from backend.app.services.graph_service import GraphService

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
ALEMBIC_INI = REPO_ROOT / "alembic.ini"


def _migrated_sqlite(db_path: pathlib.Path):
    url = f"sqlite:///{db_path.as_posix()}"
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    eng = create_engine(url)

    @event.listens_for(eng, "connect")
    def _fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    return eng


def test_importing_backend_modules_does_not_open_database_connection():
    """Importing backend.app.main in a fresh Python process triggers zero DB connections."""
    code = (
        "import os; "
        "os.environ['DATABASE_URL'] = 'postgresql+psycopg://baduser:badpass@127.0.0.1:59999/nodb'; "
        "import backend.app.main as m; "
        "assert m.service_instance._initialized is False; "
        "assert m.service_instance.use_database is True; "
        "print('LAZY_IMPORT_OK')"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    assert "LAZY_IMPORT_OK" in proc.stdout


def test_lifespan_starts_with_valid_database_and_initializes_once(tmp_path, monkeypatch):
    """Startup verifies connectivity and initializes GraphService once without duplicate resets."""
    eng = _migrated_sqlite(tmp_path / "p4_startup.sqlite")
    try:
        run_scenario_seed(engine=eng)
        gs = GraphService(engine=eng, lazy_init=True)
        init_calls = 0
        orig_init = gs._initialize_state

        def _counting_init():
            nonlocal init_calls
            init_calls += 1
            return orig_init()

        monkeypatch.setattr(gs, "_initialize_state", _counting_init)
        test_app = create_app(graph_service=gs)

        with TestClient(test_app) as client:
            assert test_app.state.ready is True
            assert test_app.state.owns_db_engine is False
            health = client.get("/health")
            assert health.status_code == 200
            assert health.json()["data_source"] == "postgresql"
            assert health.json()["node_count"] == 19

        # Second lifespan cycle must not redundantly re-initialize an already-ready DB graph
        with TestClient(test_app) as client:
            assert client.get("/health").status_code == 200
        assert init_calls == 1
    finally:
        # Injected test engine must still be usable after lifespan shutdown (never disposed)
        with eng.connect() as conn:
            assert conn.exec_driver_sql("SELECT 1").scalar_one() == 1
        eng.dispose()


def test_lifespan_fails_clearly_with_missing_database_url(monkeypatch):
    """Startup fails with DatabaseConfigError when use_database=True and DATABASE_URL is empty."""
    monkeypatch.setenv("DATABASE_URL", "")
    gs = GraphService(use_database=True, lazy_init=True)
    test_app = create_app(graph_service=gs)

    with pytest.raises(DatabaseConfigError):
        with TestClient(test_app):
            pass
    assert gs._initialized is False
    assert test_app.state.ready is False


def test_lifespan_fails_clearly_when_postgresql_unreachable(monkeypatch):
    """Startup fails with DatabaseConnectionError without JSON fallback when DB cannot connect."""
    gs = GraphService(use_database=True, lazy_init=True)
    test_app = create_app(graph_service=gs)

    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost:5432/testdb")
    monkeypatch.setattr(
        "backend.app.database.connection.verify_database_connection",
        lambda **_kw: (_ for _ in ()).throw(
            DatabaseConnectionError("PostgreSQL unreachable")
        ),
    )

    with pytest.raises(DatabaseConnectionError):
        with TestClient(test_app):
            pass
    assert gs._initialized is False
    assert test_app.state.ready is False


def test_lifespan_distinguishes_empty_database(tmp_path):
    """Startup raises DatabaseEmptyError distinctly and never falls back to JSON when DB is empty."""
    eng = _migrated_sqlite(tmp_path / "p4_empty.sqlite")
    try:
        gs = GraphService(engine=eng, lazy_init=True)
        test_app = create_app(graph_service=gs)

        with pytest.raises(DatabaseEmptyError):
            with TestClient(test_app):
                pass
        assert gs._initialized is False
        assert test_app.state.ready is False
    finally:
        eng.dispose()


def test_app_owned_engine_disposed_on_shutdown(monkeypatch):
    """When app owns its engine (no external test engine), shutdown calls reset_engine() cleanly."""
    disposed_calls = 0

    def _mock_reset():
        nonlocal disposed_calls
        disposed_calls += 1

    gs = GraphService(use_database=True, lazy_init=True)
    monkeypatch.setattr(gs, "initialize_from_startup", lambda: {
        "data_source": "postgresql",
        "database_backed": True,
        "node_count": 19,
        "edge_count": 21,
    })
    monkeypatch.setattr("backend.app.main.reset_engine", _mock_reset)

    test_app = create_app(graph_service=gs)
    with TestClient(test_app):
        assert test_app.state.owns_db_engine is True
    assert disposed_calls == 1


def test_package_reload_does_not_reset_database_backed_singleton(tmp_path, monkeypatch):
    """Reloading backend.app must NOT call reset() on a database-backed singleton."""
    import backend.app as app_pkg

    eng = _migrated_sqlite(tmp_path / "p4_reload.sqlite")
    orig_gs = app_pkg.service_instance
    try:
        run_scenario_seed(engine=eng)
        db_gs = GraphService(engine=eng)
        reset_calls = 0

        def _count_reset():
            nonlocal reset_calls
            reset_calls += 1
            return {}

        monkeypatch.setattr(db_gs, "reset", _count_reset)
        monkeypatch.setattr("backend.app.services.graph_service.service_instance", db_gs)

        reloaded = importlib.reload(app_pkg)
        assert reset_calls == 0
        assert reloaded.service_instance is db_gs
    finally:
        monkeypatch.setattr("backend.app.services.graph_service.service_instance", orig_gs)
        importlib.reload(app_pkg)
        eng.dispose()
