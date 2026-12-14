"""Regression tests for production hardening, DB restart persistence, and API safeguards."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event

from backend.app.database.base import Base
from backend.app.database.connection import build_engine
from backend.app.database.import_persistence import ImportExecutionResult
from backend.app.domain.importing.parser import MAX_UPLOAD_BYTES
from backend.app.main import app
from backend.app.schemas.importing import ImportExecuteRequest, ImportJobStatus, ImportMode
from backend.app.services.graph_service import GraphService
from backend.app.services.import_service import ImportService


def _create_sqlite_file_engine(tmp_path):
    db_file = tmp_path / "reflow_restart_test.db"
    engine = create_engine(f"sqlite:///{db_file}")

    @event.listens_for(engine, "connect")
    def _set_fk(dbapi_conn, _record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    return engine


def test_import_rollback_prevents_in_memory_commit_and_graph_refresh(tmp_path):
    """If DB transaction fails (committed=False), ImportService must roll back and NOT refresh graph."""
    engine = _create_sqlite_file_engine(tmp_path)
    try:
        graph_svc = GraphService(use_database=False)
        initial_nodes = graph_svc.get_graph().number_of_nodes()
        svc = ImportService(graph_svc=graph_svc, db_engine=engine)

        csv_bytes = (
            b"supplier_id,name,location,recovery_lead_time_hours\n"
            b"SUP-99,Global Backup Corp,Chennai,4.5\n"
        )
        staged = svc.upload_file("suppliers.csv", csv_bytes, entity_type="suppliers")
        validated = svc.validate_import(staged.import_id)
        assert validated.can_execute is True

        failed_result = ImportExecutionResult(
            import_job_id="00000000-0000-0000-0000-000000000099",
            dataset_scope="full_dataset",
            import_mode="update",
            status="failed",
            committed=False,
            graph_refresh_required=False,
            total_rows=1,
            inserted_count=0,
            updated_count=0,
            skipped_count=0,
            failed_count=1,
            warning_count=0,
            deleted_count=0,
            error_message="Simulated DB constraint rollback",
        )

        with patch(
            "backend.app.services.import_service.execute_transactional_import",
            return_value=failed_result,
        ):
            with pytest.raises(RuntimeError, match="Simulated DB constraint rollback"):
                svc.execute_import(
                    staged.import_id,
                    ImportExecuteRequest(mode=ImportMode.UPDATE),
                )

        assert graph_svc.get_graph().number_of_nodes() == initial_nodes
        assert "SUP-99" not in graph_svc.get_graph()
        assert svc._staged[staged.import_id].status == ImportJobStatus.ROLLED_BACK
    finally:
        engine.dispose()


def test_committed_import_and_history_survive_service_restart(tmp_path):
    """Committed relational state and import history persist across GraphService / ImportService restarts."""
    engine = _create_sqlite_file_engine(tmp_path)
    try:
        graph_svc_1 = GraphService(use_database=False)
        svc_1 = ImportService(graph_svc=graph_svc_1, db_engine=engine)

        csv_bytes = (
            b"supplier_id,name,location,recovery_lead_time_hours\n"
            b"SUP-77,Restart Resilient Supplier,Pune,3.0\n"
        )
        staged = svc_1.upload_file("suppliers.csv", csv_bytes, entity_type="suppliers")
        validated = svc_1.validate_import(staged.import_id)
        assert validated.can_execute is True

        exec_res = svc_1.execute_import(
            staged.import_id,
            ImportExecuteRequest(mode=ImportMode.UPDATE),
        )
        assert exec_res.committed is True
        assert "SUP-77" in graph_svc_1.get_graph()

        # Verify current session history has no duplicate row for DB + staged entry
        same_session_history = svc_1.get_history()
        assert same_session_history.total == 1

        # Simulate container/process restart with fresh service instances pointing at same DB
        graph_svc_2 = GraphService(use_database=True, engine=engine)
        assert graph_svc_2.get_source_status()["database_backed"] is True
        assert "SUP-77" in graph_svc_2.get_graph()

        svc_2 = ImportService(graph_svc=graph_svc_2, db_engine=engine)
        restarted_history = svc_2.get_history()
        assert restarted_history.total >= 1
        assert any(
            item.filename == "suppliers.csv" and item.status == ImportJobStatus.COMMITTED
            for item in restarted_history.items
        )
    finally:
        engine.dispose()


def test_upload_enforces_streaming_size_limit_and_sanitizes_filename():
    """Oversized uploads fail with HTTP 413 and path traversal components are stripped."""
    with TestClient(app) as client:
        oversized = b"a" * (MAX_UPLOAD_BYTES + 128)
        res_large = client.post(
            "/api/v1/import/upload",
            files={"file": ("suppliers.csv", oversized, "text/csv")},
        )
        assert res_large.status_code == 413

        valid_csv = b"supplier_id,name,location\nSUP-11,Safe Name,Delhi\n"
        res_path = client.post(
            "/api/v1/import/upload",
            files={"file": ("../../etc/suppliers.csv", valid_csv, "text/csv")},
        )
        assert res_path.status_code == 201
        assert res_path.json()["filename"] == "suppliers.csv"


def test_health_readiness_storage_visibility_and_cors_methods(monkeypatch):
    """Health endpoints report explicit data_source/database_backed and CORS allows PUT."""
    with TestClient(app) as client:
        root_res = client.get("/health")
        assert root_res.status_code == 200
        assert "data_source" in root_res.json()
        assert "database_backed" in root_res.json()

        monkeypatch.setenv("DATABASE_URL", "")
        ready_res = client.get("/api/v1/health/ready")
        assert ready_res.status_code == 200
        ready_data = ready_res.json()
        assert ready_data["status"] == "ready"
        assert ready_data["database_configured"] is False

        monkeypatch.setenv(
            "DATABASE_URL",
            "postgresql+psycopg://user:secret_pass@localhost:5432/reflow_db",
        )
        with patch(
            "backend.app.api.v1.endpoints.health.verify_database_connection",
            return_value={"connected": True, "dialect": "postgresql", "driver": "psycopg"},
        ):
            db_ready = client.get("/api/v1/health/ready")
            assert db_ready.status_code == 200
            assert db_ready.json()["database_connected"] is True

        preflight = client.options(
            "/api/v1/warehouses/WH-01",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "PUT",
            },
        )
        assert preflight.status_code == 200
        assert "PUT" in preflight.headers.get("access-control-allow-methods", "")


def test_build_engine_configures_connect_timeout():
    """Engine builder sets psycopg connect_timeout without connecting eagerly."""
    engine = build_engine("postgresql+psycopg://user:pw@localhost:5432/reflow_db")
    try:
        assert engine.pool._timeout == 30
    finally:
        engine.dispose()


def test_import_execute_error_does_not_leak_internal_exceptions(monkeypatch):
    """HTTP 500 from POST /api/v1/import/{id}/execute must sanitize RuntimeError details."""
    from backend.app.services.import_service import import_service as global_import_service

    def _boom(*_args, **_kwargs):
        raise RuntimeError("sensitive internal connection string postgresql://user:pass@host/db")

    monkeypatch.setattr(global_import_service, "execute_import", _boom)

    with TestClient(app) as client:
        res = client.post(
            "/api/v1/import/IMP-TEST-500/execute",
            json={"mode": "UPDATE"},
        )
        assert res.status_code == 500
        body = res.json()
        assert body.get("error") == "Import execution failed and was rolled back."
        assert "postgresql://" not in str(body)


def test_import_rollback_history_sanitizes_internal_exception_message(monkeypatch):
    """Import history must not expose raw internal exception text or credentials on rollback."""
    monkeypatch.setenv("DATABASE_URL", "")
    graph_svc = GraphService(use_database=False)
    svc = ImportService(graph_svc=graph_svc)
    staged = svc.upload_file(
        "suppliers.csv",
        b"supplier_id,name,location,recovery_lead_time_hours\nSUP-98,Test Safe,Pune,4.0\n",
    )
    svc.validate_import(staged.import_id)

    def _boom(*_args, **_kwargs):
        raise RuntimeError("secret_credential_leak_postgresql://user:pass@db:5432/prod")

    svc._refresh_graph_after_commit = _boom  # type: ignore[method-assign]
    with pytest.raises(RuntimeError):
        svc.execute_import(staged.import_id, ImportExecuteRequest(mode=ImportMode.UPDATE))

    history = svc.get_history()
    item = next(i for i in history.items if i.import_id == staged.import_id)
    assert item.status == ImportJobStatus.ROLLED_BACK
    assert "secret_credential_leak" not in item.message
    assert "postgresql://" not in item.message
    assert "RuntimeError" in item.message
