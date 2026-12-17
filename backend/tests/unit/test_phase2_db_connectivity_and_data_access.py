"""Phase 2 tests: Database connectivity, error classification, strict loader, and PostgreSQL graph loading."""

from __future__ import annotations

import pathlib
from unittest.mock import MagicMock

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, event
from sqlalchemy.exc import OperationalError

from alembic import command
from backend.app.data import loader
from backend.app.database import (
    DatabaseConfigError,
    DatabaseConnectionError,
    DatabaseEmptyError,
)
from backend.app.database.seeds import run_scenario_seed
from backend.app.database.session import session_scope
from backend.app.services.graph_data_service import GraphDataService
from backend.app.services.graph_service import GraphService

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
ALEMBIC_INI = REPO_ROOT / "alembic.ini"


def _migrated_sqlite_engine(db_path: pathlib.Path):
    db_url = f"sqlite:///{db_path.as_posix()}"
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")
    engine = create_engine(db_url)

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _conn_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


def test_loader_does_not_silently_fallback_to_sample_fixture(monkeypatch, tmp_path):
    """loader.get_data_file_path and load_scenario_dataset fail explicitly unless fixture fallback is requested."""
    missing_canonical = tmp_path / "missing_scenario_dataset.json"
    monkeypatch.setattr(loader, "CANONICAL_DATASET_PATH", missing_canonical)

    # Default behavior must NOT fall back to sample_scenario.json
    resolved = loader.get_data_file_path()
    assert resolved == missing_canonical
    with pytest.raises(FileNotFoundError):
        loader.load_scenario_dataset()

    # Missing explicit custom_path must fail explicitly rather than switching files
    missing_custom = tmp_path / "does_not_exist.json"
    with pytest.raises(FileNotFoundError):
        loader.load_scenario_dataset(missing_custom)

    # Explicit opt-in allows fixture fallback or named fixture loading
    assert loader.get_data_file_path(allow_fixture_fallback=True) == loader.SAMPLE_FIXTURE_PATH
    sample_data = loader.load_fixture_dataset("sample_scenario.json")
    assert "nodes" in sample_data and "simulation" in sample_data


def test_production_graph_service_raises_config_error_without_database_url(monkeypatch):
    """Default production GraphService() fails cleanly with DatabaseConfigError when DATABASE_URL is unset."""
    monkeypatch.setenv("DATABASE_URL", "")
    with pytest.raises(DatabaseConfigError):
        GraphService()


def test_production_graph_service_raises_empty_error_on_empty_database(tmp_path):
    """Production GraphService(engine=...) raises DatabaseEmptyError when PostgreSQL has 0 domain rows."""
    empty_engine = _migrated_sqlite_engine(tmp_path / "phase2_empty.sqlite")
    try:
        with pytest.raises(DatabaseEmptyError):
            GraphService(engine=empty_engine)
    finally:
        empty_engine.dispose()


def test_production_graph_service_raises_connection_error_with_cause_and_no_secret_leak(monkeypatch):
    """Unreachable PostgreSQL raises DatabaseConnectionError preserving cause and hiding credentials."""
    failing_engine = MagicMock()
    failing_engine.connect.side_effect = OperationalError(
        "SELECT 1", {}, Exception("password=super_secret_pw host=db.internal")
    )
    failing_engine.dispose = MagicMock()

    with pytest.raises(DatabaseConnectionError) as exc_info:
        GraphService(engine=failing_engine)

    assert exc_info.value.__cause__ is not None
    assert "super_secret_pw" not in exc_info.value.message
    assert "super_secret_pw" not in str(exc_info.value.details)


def test_graph_data_service_loads_recovery_options_from_table_without_json(tmp_path, monkeypatch):
    """GraphDataService retrieves recovery_options (including SUP-03) strictly from PostgreSQL table."""
    engine = _migrated_sqlite_engine(tmp_path / "phase2_rec.sqlite")
    try:
        run_scenario_seed(engine=engine, record_audit_job=False)

        # Fail loudly if anything tries to read scenario_dataset.json during DB graph loading
        monkeypatch.setattr(
            loader,
            "load_scenario_dataset",
            lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("JSON fallback must not execute")),
        )

        with session_scope(engine=engine) as session:
            scenario = GraphDataService().load_scenario_from_session(session)

        # Canonical supplier nodes stay strictly SUP-01 & SUP-02; SUP-03 lives in recovery_options only
        supplier_ids = {s["id"] for s in scenario["nodes"]["suppliers"]}
        assert supplier_ids == {"SUP-01", "SUP-02"}
        assert "SUP-03" not in supplier_ids

        part05_opts = {opt["supplier_id"]: opt for opt in scenario["recovery_options"]["PART-05"]}
        assert set(part05_opts.keys()) == {"SUP-02", "SUP-03"}
        assert part05_opts["SUP-03"]["lead_time_hours"] == 6.5
        assert part05_opts["SUP-03"]["express_available"] is True
        assert part05_opts["SUP-03"]["express_unit_cost"] == 24.0
        assert {opt["supplier_id"] for opt in scenario["recovery_options"]["PART-01"]} == {"SUP-02"}

        gs = GraphService(engine=engine)
        assert gs.data_source == "postgresql"
        assert gs.graph.number_of_nodes() == 19
        assert gs.graph.number_of_edges() == 21
        assert "SUP-03" not in gs.graph
    finally:
        engine.dispose()


def test_failed_refresh_and_reset_preserve_active_graph(tmp_path, monkeypatch):
    """A failed DB refresh or reset raises explicitly and never corrupts the active graph."""
    engine = _migrated_sqlite_engine(tmp_path / "phase2_refresh.sqlite")
    try:
        run_scenario_seed(engine=engine)
        gs = GraphService(engine=engine)
        assert gs.graph.number_of_nodes() == 19
        assert gs.graph.number_of_edges() == 21

        monkeypatch.setattr(
            gs._data_service,
            "load_scenario",
            lambda **_kw: (_ for _ in ()).throw(DatabaseConnectionError("DB unreachable")),
        )

        with pytest.raises(DatabaseConnectionError):
            gs.refresh_from_database()
        assert gs.graph.number_of_nodes() == 19
        assert gs.graph.number_of_edges() == 21

        with pytest.raises(DatabaseConnectionError):
            gs.reset()
        assert gs.graph.number_of_nodes() == 19
        assert gs.graph.number_of_edges() == 21
    finally:
        engine.dispose()
