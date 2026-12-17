"""Phase 4 Workstreams C, D & E tests: Exception-to-HTTP mapping, DB session lifecycle, and health readiness."""

from __future__ import annotations

import pathlib

from alembic.config import Config
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from backend.app.database import (
    DatabaseConfigError,
    DatabaseConnectionError,
    DatabaseEmptyError,
)
from backend.app.database.models import Supplier
from backend.app.database.repositories import StagedImportRepository
from backend.app.database.seeds import run_scenario_seed
from backend.app.database.session import get_db
from backend.app.main import app as main_app
from backend.app.services.graph_service import GraphService
from backend.app.services.import_service import ImportService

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


def test_centralized_db_exception_mapping_and_credential_sanitization(
    app_client, monkeypatch
):
    """Database errors on simulation/recovery/import map to sanitized 503 with X-Request-ID."""
    monkeypatch.setattr(
        "backend.app.api.v1.endpoints.disruptions.simulation_service.simulate_benchmark",
        lambda: (_ for _ in ()).throw(
            DatabaseConfigError("Missing DATABASE_URL")
        ),
    )
    res_cfg = app_client.get(
        "/api/v1/simulation/benchmark",
        headers={"X-Request-ID": "req-cfg-123"},
    )
    assert res_cfg.status_code == 503
    assert res_cfg.get_json()["error_code"] == "DATABASE_CONFIG_ERROR"
    assert res_cfg.get_json()["request_id"] == "req-cfg-123"
    assert res_cfg.headers.get("X-Request-ID") == "req-cfg-123"

    monkeypatch.setattr(
        "backend.app.api.v1.endpoints.recovery.recovery_service.recommend",
        lambda _req: (_ for _ in ()).throw(
            DatabaseConnectionError(
                "Connection failed to postgresql+psycopg://admin:supersecret@db.internal:5432/prod"
            )
        ),
    )
    res_conn = app_client.post(
        "/api/v1/recovery/recommend",
        json={"supplier_id": "SUP-01", "delay_duration_hours": 8.0},
    )
    assert res_conn.status_code == 503
    conn_body = res_conn.get_json()
    assert conn_body["error_code"] == "DATABASE_CONNECTION_ERROR"
    assert "supersecret" not in str(conn_body)
    assert "<redacted-database-url>" in conn_body["error"]

    monkeypatch.setattr(
        "backend.app.api.v1.endpoints.disruptions.simulation_service.simulate_benchmark",
        lambda: (_ for _ in ()).throw(DatabaseEmptyError("Empty DB")),
    )
    res_empty = app_client.get("/api/v1/simulation/benchmark")
    assert res_empty.status_code == 503
    assert res_empty.get_json()["error_code"] == "DATABASE_EMPTY"

    monkeypatch.setattr(
        "backend.app.api.v1.endpoints.recovery.recovery_service.recommend",
        lambda _req: (_ for _ in ()).throw(
            OperationalError("SELECT * FROM secret", {}, Exception("password=leaked"))
        ),
    )
    res_sa = app_client.post(
        "/api/v1/recovery/recommend",
        json={"supplier_id": "SUP-01", "delay_duration_hours": 8.0},
    )
    assert res_sa.status_code == 503
    sa_body = res_sa.get_json()
    assert sa_body["error_code"] == "DATABASE_ERROR"
    assert "leaked" not in str(sa_body)
    assert "SELECT" not in str(sa_body)


def test_graph_refresh_after_commit_http_mapping_and_retry_endpoint(
    app_client, tmp_path, monkeypatch
):
    """Post-commit graph refresh failure returns 503 preserving DB commit, and POST /refresh recovers."""
    eng = _migrated_sqlite(tmp_path / "p4_refresh_http.sqlite")
    try:
        run_scenario_seed(engine=eng)
        db_gs = GraphService(engine=eng)
        db_import_svc = ImportService(graph_svc=db_gs, db_engine=eng)
        monkeypatch.setattr(
            "backend.app.api.v1.endpoints.imports.import_service",
            db_import_svc,
        )

        up = app_client.post(
            "/api/import/upload",
            files={
                "file": (
                    "suppliers.csv",
                    b"supplier_id,name,location,recovery_lead_time_hours\nSUP-91,Refresh Recovery Co,Pune,4.0\n",
                    "text/csv",
                )
            },
        )
        assert up.status_code == 201
        import_id = up.get_json()["import_id"]

        orig_refresh = db_gs.refresh_from_database
        monkeypatch.setattr(
            db_gs,
            "refresh_from_database",
            lambda: (_ for _ in ()).throw(RuntimeError("Simulated post-commit graph error")),
        )

        exec_res = app_client.post(f"/api/import/{import_id}/execute", json={"mode": "UPDATE"})
        assert exec_res.status_code == 503
        err = exec_res.get_json()
        assert err["error_code"] == "GRAPH_REFRESH_FAILED"
        assert err["committed"] is True
        assert err["rolled_back"] is False
        assert err["graph_refreshed"] is False
        assert err["import_id"] == import_id
        assert err["retry_available"] is True

        with Session(eng) as s:
            assert s.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-91")) is not None
            staged = StagedImportRepository(s).get_by_import_code(import_id)
            assert staged is not None
            assert staged.status == "committed"
            assert staged.graph_refreshed is False

        # Retry endpoint refreshes graph WITHOUT rerunning execute_transactional_import
        monkeypatch.setattr(db_gs, "refresh_from_database", orig_refresh)
        monkeypatch.setattr(
            "backend.app.services.import_service.execute_transactional_import",
            lambda **_kw: (_ for _ in ()).throw(AssertionError("Import transaction must not rerun on refresh")),
        )
        retry_res = app_client.post(f"/api/import/{import_id}/refresh")
        assert retry_res.status_code == 200
        retry_body = retry_res.get_json()
        assert retry_body["committed"] is True
        assert retry_body["graph_refreshed"] is True
        assert "SUP-91" in db_gs.get_graph()
    finally:
        eng.dispose()


def test_get_db_session_lifecycle_closes_and_rolls_back_on_error(tmp_path, monkeypatch):
    """get_db() closes sessions after requests and rolls back on unhandled route errors."""
    eng = _migrated_sqlite(tmp_path / "p4_session.sqlite")
    events: list[str] = []

    class TrackingSession(Session):
        def rollback(self):
            events.append("rollback")
            super().rollback()

        def close(self):
            events.append("close")
            super().close()

    factory = sessionmaker(bind=eng, class_=TrackingSession, autoflush=False, autocommit=False)
    monkeypatch.setattr("backend.app.database.session.get_session_factory", lambda engine=None: factory)

    probe_app = FastAPI()

    @probe_app.get("/ok")
    def _ok(db: Session = Depends(get_db)):
        return {"ok": True, "active": db.is_active}

    @probe_app.get("/boom")
    def _boom(db: Session = Depends(get_db)):
        _ = db.is_active
        raise RuntimeError("route exploded")

    try:
        with TestClient(probe_app, raise_server_exceptions=False) as client:
            r1 = client.get("/ok")
            assert r1.status_code == 200
            assert "close" in events

            events.clear()
            r2 = client.get("/boom")
            assert r2.status_code == 500
            assert "rollback" in events
            assert "close" in events
    finally:
        eng.dispose()


def test_health_readiness_checks_without_full_graph_reload(tmp_path, monkeypatch):
    """/api/health/ready verifies DB + graph readiness without triggering GraphDataService reloads."""
    eng = _migrated_sqlite(tmp_path / "p4_health.sqlite")
    try:
        run_scenario_seed(engine=eng)
        db_gs = GraphService(engine=eng)

        reload_calls = 0

        def _forbid_reload():
            nonlocal reload_calls
            reload_calls += 1
            raise AssertionError("/api/health/ready must not trigger full graph reload")

        monkeypatch.setattr(db_gs, "_initialize_state", _forbid_reload)
        monkeypatch.setattr("backend.app.api.v1.endpoints.health.service_instance", db_gs)

        with TestClient(main_app) as client:
            # 1. Valid PostgreSQL/DB + initialized graph -> 200 ready
            res_ok = client.get("/api/health/ready")
            assert res_ok.status_code == 200
            assert res_ok.json()["status"] == "ready"
            assert res_ok.json()["database_connected"] is True

            # 2. Live DB but graph uninitialized -> 503 not_ready (GRAPH_NOT_READY)
            db_gs._initialized = False
            res_graph_down = client.get("/api/health/ready")
            assert res_graph_down.status_code == 503
            assert res_graph_down.json()["status"] == "not_ready"
            assert res_graph_down.json()["error_code"] == "GRAPH_NOT_READY"

            # 3. DB mode with unreachable DB -> 503 not_ready
            db_gs._initialized = True
            monkeypatch.setattr(
                "backend.app.api.v1.endpoints.health.verify_database_connection",
                lambda **_kw: (_ for _ in ()).throw(DatabaseConnectionError("DB offline")),
            )
            res_db_down = client.get("/api/health/ready")
            assert res_db_down.status_code == 503
            assert res_db_down.json()["status"] == "not_ready"
            assert res_db_down.json()["error_code"] == "DATABASE_CONNECTION_ERROR"

        assert reload_calls == 0
    finally:
        eng.dispose()
