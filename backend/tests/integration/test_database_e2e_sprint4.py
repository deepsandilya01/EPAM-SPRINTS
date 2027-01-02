"""Sprint 4 QA E2E & regression tests against isolated local PostgreSQL (TEST_DATABASE_URL)."""

from __future__ import annotations

import pathlib

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from alembic import command
from backend.app.core.config import get_test_database_url
from backend.app.database.connection import build_engine, verify_database_connection
from backend.app.database.import_persistence import (
    ImportDatasetPayload,
    execute_transactional_import,
)
from backend.app.database.models import ImportJob, StagedImport, Supplier
from backend.app.database.seeds import run_scenario_seed
from backend.app.main import create_app
from backend.app.services.graph_service import GraphService
from backend.app.services.import_service import ImportService

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
ALEMBIC_INI = REPO_ROOT / "alembic.ini"


def _get_isolated_pg_engine():
    test_url = get_test_database_url()
    if not test_url:
        pytest.skip("TEST_DATABASE_URL is not configured.")
    assert ".supabase." not in test_url.lower(), "TEST_DATABASE_URL must never point to Supabase."

    eng = build_engine(test_url)
    try:
        verify_database_connection(eng)
    except Exception:
        eng.dispose()
        pytest.skip("Isolated local PostgreSQL TEST_DATABASE_URL is unreachable.")

    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", test_url)
    cfg.set_main_option("target", "test")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    return eng


@pytest.mark.integration
def test_postgres_alembic_upgrade_0003_and_idempotent_seeder():
    """Run Alembic 0001->0003 and verify running run_scenario_seed() twice is idempotent."""
    eng = _get_isolated_pg_engine()
    try:
        first = run_scenario_seed(engine=eng)
        second = run_scenario_seed(engine=eng)
        assert first.relationship_check["valid"] is True
        assert second.relationship_check["valid"] is True
        assert second.by_entity["suppliers"].inserted == 0
        assert second.by_entity["suppliers"].skipped == 2
        assert second.by_entity["orders"].skipped == 10
    finally:
        eng.dispose()


@pytest.mark.integration
def test_import_replace_mode_rolls_back_atomically_on_fk_error():
    """Failed REPLACE import rolls back 100% of DB writes and leaves active graph untouched."""
    eng = _get_isolated_pg_engine()
    try:
        run_scenario_seed(engine=eng)
        gs = GraphService(engine=eng)
        gs.initialize_from_startup()
        before_nodes = gs.get_graph().number_of_nodes()

        bad_payload = ImportDatasetPayload(
            suppliers=[{"supplier_code": "SUP-NEW", "name": "Temp Supplier", "location": "Pune"}],
            orders=[
                {
                    "order_code": "ORD-BAD-FK",
                    "product_code": "PROD-DOES-NOT-EXIST",
                    "customer": "Broken Customer",
                    "quantity": 10,
                    "delivery_deadline_hours": 12.0,
                }
            ],
        )
        res = execute_transactional_import(
            payload=bad_payload,
            dataset_scope="full_dataset",
            import_mode="replace",
            confirm_replace=True,
            engine=eng,
        )
        assert res.committed is False
        assert res.status == "rolled_back"
        assert res.graph_refresh_required is False

        with Session(eng) as s:
            sup_codes = set(s.scalars(select(Supplier.supplier_code)).all())
            assert sup_codes == {"SUP-01", "SUP-02"}
            failed_jobs = s.scalar(
                select(func.count(ImportJob.id)).where(ImportJob.status == "rolled_back")
            )
            assert (failed_jobs or 0) >= 1

        assert gs.get_graph().number_of_nodes() == before_nodes
    finally:
        eng.dispose()


@pytest.mark.integration
def test_import_update_mode_upsert_and_audit_history_persists():
    """UPDATE import updates existing supplier and inserts new one with persistent audit job."""
    eng = _get_isolated_pg_engine()
    try:
        run_scenario_seed(engine=eng)
        payload = ImportDatasetPayload(
            suppliers=[
                {
                    "supplier_code": "SUP-01",
                    "name": "Apex Components Updated",
                    "location": "Pune",
                    "recovery_lead_time_hours": 3.5,
                },
                {
                    "supplier_code": "SUP-04",
                    "name": "Backup Vendor",
                    "location": "Chennai",
                    "recovery_lead_time_hours": 4.0,
                },
            ]
        )
        res = execute_transactional_import(
            payload=payload,
            dataset_scope="suppliers",
            import_mode="update",
            source_filename="suppliers_update.csv",
            file_format="csv",
            engine=eng,
        )
        assert res.committed is True
        assert res.updated_count == 1
        assert res.inserted_count == 1

        with Session(eng) as s:
            sup1 = s.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-01"))
            sup4 = s.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-04"))
            assert sup1 is not None and sup1.recovery_lead_time_hours == 3.5
            assert sup4 is not None and sup4.name == "Backup Vendor"
    finally:
        eng.dispose()


@pytest.mark.integration
def test_staged_imports_table_persists_across_service_restart():
    """Staged CSV upload survives creating a brand-new ImportService instance backed by PostgreSQL."""
    eng = _get_isolated_pg_engine()
    try:
        run_scenario_seed(engine=eng)
        gs = GraphService(engine=eng)
        gs.initialize_from_startup()
        svc1 = ImportService(graph_svc=gs, db_engine=eng)

        up = svc1.upload_file(
            filename="suppliers.csv",
            raw_bytes=b"supplier_id,name,location,recovery_lead_time_hours\nSUP-STAGE,Staged Vendor,Delhi,3.0\n",
        )
        svc1.validate_import(up.import_id)

        # Simulate app restart with fresh ImportService pointing to same PostgreSQL
        svc2 = ImportService(graph_svc=gs, db_engine=eng)
        preview = svc2.get_preview(up.import_id)
        assert preview.import_id == up.import_id
        assert preview.total_incoming_rows == 1

        with Session(eng) as s:
            staged = s.scalar(
                select(StagedImport).where(StagedImport.import_code == up.import_id)
            )
            assert staged is not None
            assert staged.status == "validated_valid"
    finally:
        eng.dispose()


@pytest.mark.integration
def test_warehouse_crud_persistence_and_409_404_in_postgres():
    """Verify /api/v1/warehouses create, duplicate 409, update, delete, and 404 against PostgreSQL."""
    eng = _get_isolated_pg_engine()
    try:
        run_scenario_seed(engine=eng)
        gs = GraphService(engine=eng)
        app = create_app(graph_service=gs)

        from backend.app.database.session import get_db

        def _override_db():
            with Session(eng) as s:
                yield s

        prev = app.dependency_overrides.get(get_db)
        app.dependency_overrides[get_db] = _override_db
        try:
            with TestClient(app) as client:
                c = client.post(
                    "/api/v1/warehouses",
                    json={"warehouse_code": "WH-QA-PG", "name": "QA Warehouse", "location": "Noida"},
                )
                assert c.status_code == 201
                dup = client.post(
                    "/api/v1/warehouses",
                    json={"warehouse_code": "WH-QA-PG", "name": "Dup", "location": "Noida"},
                )
                assert dup.status_code == 409
                upd = client.put(
                    "/api/v1/warehouses/WH-QA-PG",
                    json={"name": "QA Warehouse Updated", "location": "Noida", "is_active": True},
                )
                assert upd.status_code == 200
                assert upd.json()["name"] == "QA Warehouse Updated"
                assert client.delete("/api/v1/warehouses/WH-QA-PG").status_code == 204
                assert client.get("/api/v1/warehouses/WH-QA-PG").status_code == 404
        finally:
            if prev is None:
                app.dependency_overrides.pop(get_db, None)
            else:
                app.dependency_overrides[get_db] = prev
    finally:
        eng.dispose()


@pytest.mark.integration
def test_graph_refresh_failure_after_commit_preserves_db_and_retries(monkeypatch):
    """If graph refresh raises after DB commit, DB data stays committed and retry_graph_refresh succeeds."""
    eng = _get_isolated_pg_engine()
    try:
        run_scenario_seed(engine=eng)
        gs = GraphService(engine=eng)
        gs.initialize_from_startup()
        svc = ImportService(graph_svc=gs, db_engine=eng)
        app = create_app(graph_service=gs)

        from backend.app.api.v1.endpoints import imports as imports_ep

        orig_svc = imports_ep.import_service
        imports_ep.import_service = svc
        try:
            with TestClient(app) as client:
                up = client.post(
                    "/api/v1/import/upload",
                    files={
                        "file": (
                            "suppliers.csv",
                            b"supplier_id,name,location,recovery_lead_time_hours\nSUP-RFR,Refresh Test,Pune,4.0\n",
                            "text/csv",
                        )
                    },
                )
                import_id = up.json()["import_id"]
                assert client.post("/api/v1/import/validate", json={"import_id": import_id}).status_code == 200

                def _boom():
                    raise RuntimeError("simulated graph rebuild failure")

                monkeypatch.setattr(gs, "refresh_from_database", _boom)
                from backend.app.schemas.importing import ImportExecuteRequest, ImportMode

                with pytest.raises(Exception):
                    svc.execute_import(import_id, ImportExecuteRequest(mode=ImportMode.UPDATE))

                # DB commit survived despite graph refresh failure
                with Session(eng) as s:
                    assert s.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-RFR")) is not None

                # Restore refresh and retry via endpoint
                monkeypatch.undo()
                retry = client.post(f"/api/v1/import/{import_id}/refresh")
                assert retry.status_code == 200
                assert retry.json()["graph_refreshed"] is True
        finally:
            imports_ep.import_service = orig_svc
    finally:
        eng.dispose()


@pytest.mark.integration
def test_regression_failed_or_corrupt_import_leaves_db_and_graph_unchanged():
    """Regression: corrupt file or broken FK never mutates PostgreSQL row counts or active graph."""
    eng = _get_isolated_pg_engine()
    try:
        run_scenario_seed(engine=eng)
        gs = GraphService(engine=eng)
        gs.initialize_from_startup()
        svc = ImportService(graph_svc=gs, db_engine=eng)

        with pytest.raises(ValueError):
            svc.upload_file(filename="bad.txt", raw_bytes=b"not allowed")

        up = svc.upload_file(
            filename="orders.csv",
            raw_bytes=b"order_id,product_id,customer,quantity,delivery_deadline_hours\nORD-BAD,NO-PROD,Cust,10,12\n",
        )
        val = svc.validate_import(up.import_id)
        assert val.is_valid is False

        with Session(eng) as s:
            assert s.execute(text("SELECT count(*) FROM suppliers")).scalar() == 2
            assert s.execute(text("SELECT count(*) FROM orders")).scalar() == 10
        assert gs.get_graph().number_of_nodes() == 19
    finally:
        eng.dispose()


@pytest.mark.integration
def test_regression_pg_test_db_recovers_after_empty_check_and_seed():
    """Regression: empty DB fails startup cleanly without silent JSON fallback, then succeeds once seeded."""
    eng = _get_isolated_pg_engine()
    try:
        from backend.app.database.connection import DatabaseEmptyError

        with pytest.raises(DatabaseEmptyError):
            GraphService(engine=eng)

        run_scenario_seed(engine=eng)
        gs = GraphService(engine=eng)
        status = gs.initialize_from_startup()
        assert status["data_source"] == "postgresql"
        assert status["node_count"] == 19
        assert status["edge_count"] == 21
    finally:
        eng.dispose()
