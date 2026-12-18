"""Integration tests for PostgreSQL -> NetworkX -> GraphService -> SimulationService -> FastAPI."""

from __future__ import annotations

import pathlib

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event

from alembic import command
from backend.app.database.connection import DatabaseConnectionError
from backend.app.database.repositories import (
    BOMRepository,
    ImportAuditRepository,
    OrderRepository,
    RecoveryOptionRepository,
    SupplierMaterialRepository,
    SupplierRepository,
)
from backend.app.database.seeds import run_scenario_seed
from backend.app.database.session import session_scope
from backend.app.main import app as main_app
from backend.app.services.graph_data_service import (
    DatabaseEmptyError,
    GraphDataService,
)
from backend.app.services.graph_service import GraphService
from backend.app.services.simulation_service import SimulationService

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
ALEMBIC_INI = REPO_ROOT / "alembic.ini"


def _make_migrated_sqlite_engine(db_path: pathlib.Path):
    db_url = f"sqlite:///{db_path.as_posix()}"
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")

    engine = create_engine(db_url, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _conn_record):
        dbapi_conn.isolation_level = None
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    @event.listens_for(engine, "begin")
    def _do_begin(conn):
        conn.exec_driver_sql("BEGIN")

    return engine


@pytest.fixture
def isolated_db_engine(tmp_path):
    engine = _make_migrated_sqlite_engine(tmp_path / "runtime_graph.sqlite")
    yield engine
    engine.dispose()


@pytest.mark.integration
def test_empty_db_raises_without_silent_json_fallback(isolated_db_engine):
    """Empty DB raises DatabaseEmptyError cleanly for both GraphDataService and GraphService."""
    data_service = GraphDataService()
    with pytest.raises(DatabaseEmptyError):
        data_service.load_scenario(engine=isolated_db_engine)

    with pytest.raises(DatabaseEmptyError):
        GraphService(engine=isolated_db_engine, data_service=data_service)

    # Explicit JSON fixture initialization stays available for tests
    fixture_gs = GraphService.from_fixture()
    assert fixture_gs.data_source == "json_file"
    assert fixture_gs.last_db_error is None
    assert fixture_gs.graph.number_of_nodes() == 19
    assert fixture_gs.graph.number_of_edges() == 21


@pytest.mark.integration
def test_eager_repositories_and_graph_service_db_bootstrap(isolated_db_engine):
    """Seeded DB populates eager repositories, GraphService, and preserves Sprint 2 simulation oracle."""
    seed_report = run_scenario_seed(engine=isolated_db_engine)
    assert seed_report.inserted == 52
    assert seed_report.by_entity["recovery_options"].inserted == 3
    assert seed_report.relationship_check["valid"] is True

    with session_scope(engine=isolated_db_engine) as session:
        sm_edges = SupplierMaterialRepository(session).list_with_relations()
        active_boms = BOMRepository(session).list_active_with_items()
        orders = OrderRepository(session).list_with_details()
        rec_opts = RecoveryOptionRepository(session).list_with_relations()
        latest_job = ImportAuditRepository(session).get_latest_completed_job(
            dataset_scope="canonical_scenario_seed"
        )
        assert len(sm_edges) == 6
        assert len(active_boms) == 2
        assert len(orders) == 10
        assert len(rec_opts) == 3
        assert latest_job is not None
        assert latest_job.summary_json is not None

    gs = GraphService(engine=isolated_db_engine)
    assert gs.data_source == "postgresql"
    assert gs.last_db_error is None
    assert gs.startup_report.valid is True
    assert gs.graph.number_of_nodes() == 19
    assert gs.graph.number_of_edges() == 21
    assert "SUP-03" not in gs.graph
    rec_opts_map = gs.get_scenario_data()["recovery_options"]
    assert {opt["supplier_id"] for opt in rec_opts_map["PART-05"]} == {"SUP-02", "SUP-03"}
    assert {opt["supplier_id"] for opt in rec_opts_map["PART-01"]} == {"SUP-02"}

    # Verify SimulationService wired to DB-backed GraphService reproduces Sprint 2 oracle
    sim = SimulationService(graph_service=gs)
    res = sim.simulate_benchmark()
    assert res["status"] == "success"
    assert res["stockout"]["part_id"] == "PART-05"
    assert res["stockout"]["stockout_hour"] == 8.0
    breached_ids = {b["order_id"] for b in res["stockout"]["breached_orders"]}
    assert breached_ids == {"ORD-01", "ORD-02"}
    assert res["intervention"]["delta_t_hours"] == 3.0
    assert res["intervention"]["status"] == "FEASIBLE"
    assert res["under_25ms"] is True


@pytest.mark.integration
def test_graph_service_refresh_restart_and_failure_preservation(isolated_db_engine):
    """Refresh & restart reflect DB commits; failed DB refresh never overwrites live graph."""
    run_scenario_seed(engine=isolated_db_engine)
    gs = GraphService(engine=isolated_db_engine)
    assert gs.data_source == "postgresql"

    # Mutate in-memory state first (cascade delete + undo)
    deleted = gs.apply_delete("SUP-01")
    assert len(deleted["deleted"]) > 1
    assert gs.graph.number_of_nodes() < 19
    restored = gs.undo()
    assert restored is not None
    assert gs.graph.number_of_nodes() == 19

    # Commit a new supplier in the database
    with session_scope(engine=isolated_db_engine) as session:
        SupplierRepository(session).create(
            supplier_code="SUP-99",
            name="Resilient Alloys Ltd",
            label="Resilient Alloys (Chennai)",
            location="Chennai",
            recovery_lead_time_hours=4.0,
        )

    # Refresh updates active graph and scenario baseline cleanly
    refresh_res = gs.refresh_from_database()
    assert refresh_res["status"] == "refreshed"
    assert refresh_res["node_count"] == 20
    assert "SUP-99" in gs.graph
    assert gs.graph.nodes["SUP-99"]["location"] == "Chennai"

    # Restart simulation: a brand-new GraphService reads SUP-99 directly from DB
    restarted_gs = GraphService(engine=isolated_db_engine)
    assert restarted_gs.data_source == "postgresql"
    assert restarted_gs.graph.number_of_nodes() == 20
    assert "SUP-99" in restarted_gs.graph

    # Simulate DB connection failure during refresh -> live graph MUST remain intact
    with pytest.raises(DatabaseConnectionError):
        def _boom(*_args, **_kwargs):
            raise DatabaseConnectionError("Simulated outage")

        original_loader = gs._data_service.load_scenario
        gs._data_service.load_scenario = _boom  # type: ignore[method-assign]
        try:
            gs.refresh_from_database()
        finally:
            gs._data_service.load_scenario = original_loader  # type: ignore[method-assign]

    assert gs.graph.number_of_nodes() == 20
    assert "SUP-99" in gs.graph
    assert gs.last_db_error is not None

    # Verify reset() also reloads canonical state cleanly from DB
    gs.apply_delete("SUP-99")
    assert "SUP-99" not in gs.graph
    reset_res = gs.reset()
    assert reset_res["node_count"] == 20
    assert "SUP-99" in gs.graph


@pytest.mark.integration
def test_api_health_and_refresh_endpoint_error_handling(
    isolated_db_engine, monkeypatch
):
    """FastAPI /api/health and /api/graph/refresh report source status and protect graph on DB errors."""
    run_scenario_seed(engine=isolated_db_engine)
    from backend.app.api.v1.endpoints import graph as graph_route
    from backend.app.api.v1.endpoints import health as health_route

    test_gs = GraphService(engine=isolated_db_engine)
    monkeypatch.setattr(graph_route, "graph_service", test_gs)
    monkeypatch.setattr(health_route, "service_instance", test_gs)

    with TestClient(main_app) as client:
        health_res = client.get("/api/health")
        assert health_res.status_code == 200
        health_json = health_res.json()
        assert health_json["data_source"] == "postgresql"
        assert health_json["database_backed"] is True
        assert health_json["node_count"] == 19

        refresh_ok = client.post("/api/graph/refresh")
        assert refresh_ok.status_code == 200
        assert refresh_ok.json()["status"] == "refreshed"
        assert refresh_ok.json()["node_count"] == 19

        # Simulate empty DB -> 409 and preserve active 19 nodes
        monkeypatch.setattr(
            test_gs._data_service,
            "load_scenario",
            lambda **_kw: (_ for _ in ()).throw(DatabaseEmptyError("Empty DB")),
        )
        refresh_empty = client.post("/api/graph/refresh")
        assert refresh_empty.status_code == 409
        assert refresh_empty.json()["error_code"] == "DATABASE_EMPTY"
        assert test_gs.graph.number_of_nodes() == 19

        # Simulate DB outage -> 503 and preserve active 19 nodes
        monkeypatch.setattr(
            test_gs._data_service,
            "load_scenario",
            lambda **_kw: (_ for _ in ()).throw(DatabaseConnectionError("DB down")),
        )
        refresh_err = client.post("/api/graph/refresh")
        assert refresh_err.status_code == 503
        assert refresh_err.json()["error_code"] == "DATABASE_CONNECTION_ERROR"
        assert test_gs.graph.number_of_nodes() == 19


@pytest.mark.integration
def test_live_local_postgres_graph_and_simulation_when_configured():
    """Verify live PostgreSQL (TEST_DATABASE_URL) -> GraphService -> SimulationService end-to-end."""
    from sqlalchemy import text

    from backend.app.core.config import get_test_database_url
    from backend.app.database.connection import (
        DatabaseConfigError,
        build_engine,
    )

    try:
        test_url = get_test_database_url()
        pg_engine = build_engine(test_url)
    except DatabaseConfigError:
        pytest.skip("TEST_DATABASE_URL is not configured.")
    try:
        with pg_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        pg_engine.dispose()
        pytest.skip("Local PostgreSQL TEST_DATABASE_URL server is not reachable.")

    try:
        cfg = Config(str(ALEMBIC_INI))
        cfg.set_main_option("sqlalchemy.url", test_url)
        cfg.set_main_option("target", "test")
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")

        seed_report = run_scenario_seed(engine=pg_engine)
        assert seed_report.inserted == 52
        assert seed_report.by_entity["recovery_options"].inserted == 3
        assert seed_report.relationship_check["valid"] is True

        pg_gs = GraphService(engine=pg_engine)
        assert pg_gs.data_source == "postgresql"
        assert pg_gs.startup_report.valid is True
        assert pg_gs.graph.number_of_nodes() == 19
        assert pg_gs.graph.number_of_edges() == 21
        assert "SUP-03" not in pg_gs.graph
        pg_rec_opts = pg_gs.get_scenario_data()["recovery_options"]
        assert {o["supplier_id"] for o in pg_rec_opts["PART-05"]} == {"SUP-02", "SUP-03"}

        pg_sim = SimulationService(graph_service=pg_gs)
        bench = pg_sim.simulate_benchmark()
        assert bench["stockout"]["part_id"] == "PART-05"
        assert bench["stockout"]["stockout_hour"] == 8.0
        assert {b["order_id"] for b in bench["stockout"]["breached_orders"]} == {
            "ORD-01",
            "ORD-02",
        }
        assert bench["intervention"]["delta_t_hours"] == 3.0
        assert bench["intervention"]["status"] == "FEASIBLE"
    finally:
        pg_engine.dispose()


@pytest.mark.integration
def test_warehouse_crud_api_persists_across_sessions(isolated_db_engine):
    """Verify /api/warehouses CRUD commits to DB and retrieves cleanly across requests."""
    from backend.app.database.session import get_db, get_session_factory

    factory = get_session_factory(engine=isolated_db_engine)

    def _override_get_db():
        db = factory()
        try:
            yield db
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    main_app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(main_app) as client:
            create_res = client.post(
                "/api/warehouses",
                json={
                    "warehouse_code": "WH-TEST-CRUD-01",
                    "name": "Regional Hub Pune",
                    "location": "Pune",
                    "is_active": True,
                },
            )
            assert create_res.status_code == 201
            created = create_res.json()
            assert created["warehouse_code"] == "WH-TEST-CRUD-01"
            assert created["name"] == "Regional Hub Pune"

            dup_res = client.post(
                "/api/warehouses",
                json={"warehouse_code": "WH-TEST-CRUD-01", "name": "Duplicate"},
            )
            assert dup_res.status_code == 409

            get_res = client.get("/api/warehouses/WH-TEST-CRUD-01")
            assert get_res.status_code == 200
            assert get_res.json()["id"] == created["id"]

            list_res = client.get("/api/warehouses")
            assert list_res.status_code == 200
            assert any(w["warehouse_code"] == "WH-TEST-CRUD-01" for w in list_res.json())

            upd_res = client.put(
                "/api/warehouses/WH-TEST-CRUD-01",
                json={"location": "Mumbai"},
            )
            assert upd_res.status_code == 200
            assert upd_res.json()["location"] == "Mumbai"

            del_res = client.delete("/api/warehouses/WH-TEST-CRUD-01")
            assert del_res.status_code == 204
            assert client.get("/api/warehouses/WH-TEST-CRUD-01").status_code == 404
    finally:
        main_app.dependency_overrides.pop(get_db, None)
