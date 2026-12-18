"""Phase 3 Workstream C tests: ImportService PostgreSQL staging, validation, commit, rollback & recovery."""

from __future__ import annotations

import pathlib

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from alembic import command
from backend.app.data import loader
from backend.app.database import DatabaseConfigError
from backend.app.database.models import Order, StagedImport, Supplier
from backend.app.database.repositories import StagedImportRepository
from backend.app.database.seeds import run_scenario_seed
from backend.app.schemas.importing import ImportExecuteRequest, ImportJobStatus, ImportMode
from backend.app.services.graph_service import GraphService
from backend.app.services.import_service import (
    GraphRefreshAfterCommitError,
    ImportService,
)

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


def test_staged_import_survives_reinitialization_and_validates_against_db(tmp_path, monkeypatch):
    """Staging, validation, preview, cancellation, and history survive ImportService reinitialization."""
    eng = _migrated_sqlite(tmp_path / "ws_c_stage.sqlite")
    try:
        run_scenario_seed(engine=eng)
        gs = GraphService(engine=eng)
        svc1 = ImportService(graph_svc=gs, db_engine=eng)

        monkeypatch.setattr(
            loader,
            "load_scenario_dataset",
            lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("Import must not read JSON")),
        )

        # Orders CSV validates FK against live DB products (PROD-01) and stages in staged_imports
        csv_bytes = (
            b"order_id,product_id,quantity,customer,delivery_deadline_hours\n"
            b"ORD-99,PROD-01,20,New Auto Co,16.0\n"
        )
        uploaded = svc1.upload_file("orders.csv", csv_bytes, entity_type="orders")
        assert uploaded.status == ImportJobStatus.STAGED

        # Fresh ImportService retrieves staged record from DB, validates against DB, and executes
        svc2 = ImportService(graph_svc=gs, db_engine=eng)
        validated = svc2.validate_import(uploaded.import_id)
        assert validated.is_valid is True
        assert validated.can_execute is True

        preview = svc2.get_preview(uploaded.import_id)
        assert preview.entities[0].inserts == 1

        executed = svc2.execute_import(
            uploaded.import_id, ImportExecuteRequest(mode=ImportMode.UPDATE)
        )
        assert executed.committed is True
        assert executed.graph_refreshed is True
        assert "ORD-99" in gs.get_graph()

        with Session(eng) as s:
            db_ord = s.scalar(select(Order).where(Order.order_code == "ORD-99"))
            assert db_ord is not None
            staged_row = StagedImportRepository(s).get_by_import_code(uploaded.import_id)
            assert staged_row is not None
            assert staged_row.status == "committed"
            assert staged_row.graph_refreshed is True

        # Cancellation persists via StagedImportRepository without touching committed state
        staged2 = svc2.upload_file("suppliers.csv", b"supplier_id,name\nSUP-55,To Cancel\n")
        cancelled = ImportService(graph_svc=gs, db_engine=eng).cancel_import(staged2.import_id)
        assert isinstance(cancelled, StagedImport)
        assert cancelled.status == "failed"
    finally:
        eng.dispose()


def test_db_validation_catches_missing_foreign_key_and_invalid_import_leaves_db_clean(tmp_path):
    """Validation rejects FK violations against DB state and never modifies canonical tables."""
    eng = _migrated_sqlite(tmp_path / "ws_c_fk.sqlite")
    try:
        run_scenario_seed(engine=eng)
        gs = GraphService(engine=eng)
        svc = ImportService(graph_svc=gs, db_engine=eng)

        bad_csv = (
            b"order_id,product_id,quantity,customer,delivery_deadline_hours\n"
            b"ORD-BAD,PROD-NO-SUCH,5,Bad Cust,12.0\n"
        )
        up = svc.upload_file("orders.csv", bad_csv)
        val = svc.validate_import(up.import_id)
        assert val.is_valid is False
        assert any(e.code == "FOREIGN_KEY_VIOLATION" for e in val.errors)

        with pytest.raises(ValueError, match="blocking error"):
            svc.execute_import(up.import_id, ImportExecuteRequest(mode=ImportMode.UPDATE))

        with Session(eng) as s:
            assert s.scalar(select(Order).where(Order.order_code == "ORD-BAD")) is None
    finally:
        eng.dispose()


def test_post_commit_graph_refresh_failure_preserves_db_commit_and_previous_graph(
    tmp_path, monkeypatch
):
    """If GraphService refresh fails after DB commit, DB data stays committed and retry recovers."""
    eng = _migrated_sqlite(tmp_path / "ws_c_refresh_fail.sqlite")
    try:
        run_scenario_seed(engine=eng)
        gs = GraphService(engine=eng)
        prev_nodes = set(gs.get_graph().nodes())
        svc = ImportService(graph_svc=gs, db_engine=eng)

        up = svc.upload_file(
            "suppliers.csv",
            b"supplier_id,name,location,recovery_lead_time_hours\nSUP-88,Resilient Vendor,Surat,3.0\n",
        )
        svc.validate_import(up.import_id)

        orig_refresh = gs.refresh_from_database

        def _boom_refresh():
            raise RuntimeError("Transient graph rebuild failure")

        monkeypatch.setattr(gs, "refresh_from_database", _boom_refresh)
        with pytest.raises(GraphRefreshAfterCommitError, match="committed data preserved"):
            svc.execute_import(up.import_id, ImportExecuteRequest(mode=ImportMode.UPDATE))

        # Committed DB record MUST remain persisted; previous active graph preserved
        with Session(eng) as s:
            assert s.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-88")) is not None
            staged = StagedImportRepository(s).get_by_import_code(up.import_id)
            assert staged is not None
            assert staged.status == "committed"
            assert staged.graph_refreshed is False
        assert set(gs.get_graph().nodes()) == prev_nodes

        # Retry recovers graph cleanly without re-committing
        monkeypatch.setattr(gs, "refresh_from_database", orig_refresh)
        retried = svc.retry_graph_refresh(up.import_id)
        assert retried.committed is True
        assert retried.graph_refreshed is True
        assert "SUP-88" in gs.get_graph()

        with Session(eng) as s:
            staged = StagedImportRepository(s).get_by_import_code(up.import_id)
            assert staged is not None
            assert staged.graph_refreshed is True
    finally:
        eng.dispose()


def test_import_raises_db_config_error_in_db_mode_without_url(monkeypatch):
    """In non-fixture DB mode without DATABASE_URL, ImportService fails explicitly."""
    monkeypatch.setenv("DATABASE_URL", "")
    gs = GraphService(use_database=True, lazy_init=True)
    svc = ImportService(graph_svc=gs)
    with pytest.raises(DatabaseConfigError):
        svc.upload_file("suppliers.csv", b"supplier_id,name\nSUP-1,Test\n")
