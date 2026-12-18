"""Phase 7 Full-Stack Backend <-> PostgreSQL E2E & Migration Readiness Suite.

Covers against real isolated PostgreSQL (TEST_DATABASE_URL at revision 0003):
- Workstream A: FastAPI startup/lifespan with valid, missing/invalid, unreachable, and empty DBs,
  readiness & DB health reporting, and clean engine disposal on shutdown.
- Workstream B: Full PostgreSQL -> Repositories -> GraphDataService -> NetworkX -> FastAPI lifecycle
  including warehouses, suppliers, materials, BOMs, orders, recovery_options, and refresh.
- Workstream C: Canonical 8-hour SUP-01 benchmark + dynamic simulation E2E + unknown supplier 422.
- Workstream D: Recovery recommend -> persist -> retrieve across service reinit -> compare ->
  SUP-03 alternate sourcing -> express freight -> null-safe optional fields.
- Workstream E: Import upload -> stage -> validate -> preview -> execute -> graph refresh ->
  history -> error reporting -> cancellation -> committed-but-refresh-pending (503) & retry.
- Workstream G & 10: Referential integrity, zero JSON runtime fallback, and Alembic 0002<->0003
  readiness verification on isolated test PostgreSQL without modifying local dev or Supabase.
"""

from __future__ import annotations

import os
import pathlib
import subprocess
import sys

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from alembic import command
from backend.app.core.config import get_test_database_url
from backend.app.database.connection import DatabaseConfigError, build_engine, reset_engine
from backend.app.database.models import (
    BOM,
    BOMItem,
    Customer,
    Inventory,
    Material,
    Order,
    OrderLine,
    Product,
    ProductionUnit,
    RecoveryOption,
    RecoveryPlan,
    RecoveryPlanOption,
    StagedImport,
    Supplier,
    SupplierMaterial,
    Warehouse,
)
from backend.app.database.repositories import StagedImportRepository
from backend.app.database.seeds import run_scenario_seed
from backend.app.main import create_app
from backend.app.schemas.recovery import RecoveryRecommendRequest
from backend.app.services.graph_service import GraphService
from backend.app.services.import_service import ImportService
from backend.app.services.recovery_service import RecoveryService
from backend.app.services.simulation_service import SimulationService

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
ALEMBIC_INI = REPO_ROOT / "alembic.ini"


def _require_pg_test_url() -> str:
    try:
        test_url = get_test_database_url()
    except DatabaseConfigError:
        pytest.skip("TEST_DATABASE_URL is not configured.")
    if not test_url:
        pytest.skip("TEST_DATABASE_URL is empty.")

    eng = build_engine(test_url)
    try:
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        pytest.skip("Isolated PostgreSQL TEST_DATABASE_URL server is unreachable.")
    finally:
        reset_engine()
        eng.dispose()
    return test_url


def _reset_and_seed_pg(test_url: str) -> None:
    """Ensure isolated TEST_DATABASE_URL is at 0003 (head), cleanly emptied and re-seeded."""
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", test_url)
    cfg.set_main_option("target", "test")
    command.upgrade(cfg, "head")
    eng = build_engine(test_url)
    try:
        with eng.begin() as conn:
            conn.execute(
                text(
                    "TRUNCATE TABLE recovery_plan_options, recovery_plans, recovery_options, "
                    "import_errors, import_jobs, staged_imports, order_lines, orders, customers, "
                    "inventory, production_units, warehouses, bom_items, boms, products, "
                    "supplier_materials, materials, suppliers RESTART IDENTITY CASCADE"
                )
            )
        seed_report = run_scenario_seed(engine=eng)
        assert seed_report.relationship_check["valid"] is True
    finally:
        reset_engine()
        eng.dispose()


@pytest.mark.integration
def test_phase7_workstream_a_startup_failure_modes_and_shutdown_clean_process():
    """Verify real FastAPI lifespan startup & health in isolated Python processes."""
    test_url = _require_pg_test_url()
    _reset_and_seed_pg(test_url)

    # 1. Valid seeded PostgreSQL startup + /health + /api/v1/health/db + /api/v1/health/ready
    env_ok = os.environ.copy()
    env_ok["DATABASE_URL"] = test_url
    proc_ok = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "from fastapi.testclient import TestClient\n"
                "from backend.app.main import app\n"
                "from backend.app.database import connection\n"
                "with TestClient(app) as client:\n"
                "    h = client.get('/health')\n"
                "    db = client.get('/api/v1/health/db')\n"
                "    ready = client.get('/api/v1/health/ready')\n"
                "    assert h.status_code == 200, h.text\n"
                "    assert db.status_code == 200, db.text\n"
                "    assert ready.status_code == 200, ready.text\n"
                "    hb, dbb, rb = h.json(), db.json(), ready.json()\n"
                "    assert hb['database_backed'] is True\n"
                "    assert hb['node_count'] == 19 and hb['edge_count'] == 21\n"
                "    assert dbb['connected'] is True\n"
                "    assert rb['status'] == 'ready' and rb['node_count'] == 19\n"
                "assert connection._CACHED_ENGINE is None\n"
                "print('STARTUP_VALID_OK')\n"
            ),
        ],
        cwd=str(REPO_ROOT),
        env=env_ok,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc_ok.returncode == 0, proc_ok.stderr
    assert "STARTUP_VALID_OK" in proc_ok.stdout

    # 2. Invalid DATABASE_URL fails startup clearly without secret leakage or JSON fallback
    env_bad_cfg = os.environ.copy()
    env_bad_cfg["DATABASE_URL"] = "invalid://admin:SecretPass99!@localhost:5432/reflow"
    proc_bad_cfg = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "from fastapi.testclient import TestClient\n"
                "from backend.app.main import app\n"
                "from backend.app.database.connection import DatabaseConfigError\n"
                "try:\n"
                "    with TestClient(app):\n"
                "        raise AssertionError('Expected startup failure')\n"
                "except DatabaseConfigError as exc:\n"
                "    assert 'SecretPass99!' not in exc.message\n"
                "    print('BAD_CONFIG_FAIL_OK')\n"
            ),
        ],
        cwd=str(REPO_ROOT),
        env=env_bad_cfg,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc_bad_cfg.returncode == 0, proc_bad_cfg.stderr
    assert "BAD_CONFIG_FAIL_OK" in proc_bad_cfg.stdout

    # 3. Unreachable PostgreSQL fails with DatabaseConnectionError without JSON fallback
    env_unreach = os.environ.copy()
    env_unreach["DATABASE_URL"] = "postgresql+psycopg://u:SecretPass99!@127.0.0.1:1/none"
    env_unreach["DB_CONNECT_TIMEOUT"] = "1"
    proc_unreach = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "from fastapi.testclient import TestClient\n"
                "from backend.app.main import app\n"
                "from backend.app.database.connection import DatabaseConnectionError\n"
                "try:\n"
                "    with TestClient(app):\n"
                "        raise AssertionError('Expected connection failure')\n"
                "except DatabaseConnectionError as exc:\n"
                "    assert 'SecretPass99!' not in str(exc)\n"
                "    print('UNREACHABLE_FAIL_OK')\n"
            ),
        ],
        cwd=str(REPO_ROOT),
        env=env_unreach,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc_unreach.returncode == 0, proc_unreach.stderr
    assert "UNREACHABLE_FAIL_OK" in proc_unreach.stdout

    # 4. Empty migrated PostgreSQL fails with DatabaseEmptyError without JSON fallback
    eng_empty = build_engine(test_url)
    try:
        with eng_empty.begin() as conn:
            conn.execute(
                text(
                    "TRUNCATE TABLE recovery_plan_options, recovery_plans, recovery_options, "
                    "import_errors, import_jobs, staged_imports, order_lines, orders, customers, "
                    "inventory, production_units, warehouses, bom_items, boms, products, "
                    "supplier_materials, materials, suppliers RESTART IDENTITY CASCADE"
                )
            )
    finally:
        eng_empty.dispose()
    try:
        proc_empty = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "from fastapi.testclient import TestClient\n"
                    "from backend.app.main import app\n"
                    "from backend.app.database.connection import DatabaseEmptyError\n"
                    "try:\n"
                    "    with TestClient(app):\n"
                    "        raise AssertionError('Expected empty DB failure')\n"
                    "except DatabaseEmptyError:\n"
                    "    print('EMPTY_DB_FAIL_OK')\n"
                ),
            ],
            cwd=str(REPO_ROOT),
            env=env_ok,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert proc_empty.returncode == 0, proc_empty.stderr
        assert "EMPTY_DB_FAIL_OK" in proc_empty.stdout
    finally:
        _reset_and_seed_pg(test_url)


@pytest.mark.integration
def test_phase7_workstreams_b_to_e_and_migration_readiness_on_postgresql(monkeypatch):
    """Verify full DB->API lifecycle, canonical & dynamic simulation, recovery persistence,
    import refresh recovery, data integrity, and Alembic 0002<->0003 readiness."""
    test_url = _require_pg_test_url()
    _reset_and_seed_pg(test_url)

    # Verify Alembic 0002 <-> 0003 downgrade & re-upgrade readiness on isolated test DB
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", test_url)
    cfg.set_main_option("target", "test")
    command.downgrade(cfg, "0002")
    command.upgrade(cfg, "0003")
    eng = build_engine(test_url)

    try:
        # Seed twice to verify strict idempotency on PostgreSQL 0003
        first_seed = run_scenario_seed(engine=eng)
        second_seed = run_scenario_seed(engine=eng)
        assert first_seed.relationship_check["valid"] is True
        assert second_seed.inserted == 0

        # Ensure runtime never falls back to JSON
        monkeypatch.setattr(
            "backend.app.data.loader.load_scenario_dataset",
            lambda *_a, **_kw: (_ for _ in ()).throw(
                AssertionError("Runtime E2E must never read JSON datasets!")
            ),
        )

        # Verify PostgreSQL schema row counts across core & 0003 tables
        with Session(eng) as s:
            assert s.scalar(select(func.count(Supplier.id))) >= 2
            assert s.scalar(select(func.count(Material.id))) >= 5
            assert s.scalar(select(func.count(SupplierMaterial.id))) >= 5
            assert s.scalar(select(func.count(Product.id))) >= 2
            assert s.scalar(select(func.count(BOM.id))) >= 2
            assert s.scalar(select(func.count(BOMItem.id))) >= 4
            assert s.scalar(select(func.count(Customer.id))) >= 1
            assert s.scalar(select(func.count(Order.id))) >= 6
            assert s.scalar(select(func.count(OrderLine.id))) >= 6
            assert s.scalar(select(func.count(RecoveryOption.id))) >= 3
            # Approved canonical scenario JSON defines 0 warehouses/inventory/production_units (no fabricated defaults)
            assert s.scalar(select(func.count(Warehouse.id))) == 0
            assert s.scalar(select(func.count(Inventory.id))) == 0
            assert s.scalar(select(func.count(ProductionUnit.id))) == 0

        pg_gs = GraphService(engine=eng)
        pg_sim = SimulationService(graph_service=pg_gs)
        pg_rec = RecoveryService(graph_svc=pg_gs, sim_svc=pg_sim, db_engine=eng)
        pg_imp = ImportService(graph_svc=pg_gs, db_engine=eng)

        monkeypatch.setattr("backend.app.api.v1.endpoints.graph.graph_service", pg_gs)
        monkeypatch.setattr("backend.app.api.v1.endpoints.health.service_instance", pg_gs)
        monkeypatch.setattr("backend.app.api.v1.endpoints.disruptions.simulation_service", pg_sim)
        monkeypatch.setattr("backend.app.api.v1.endpoints.recovery.recovery_service", pg_rec)
        monkeypatch.setattr("backend.app.api.v1.endpoints.imports.import_service", pg_imp)
        monkeypatch.setenv("DATABASE_URL", test_url)
        reset_engine()

        isolated_app = create_app(graph_service=pg_gs)
        with TestClient(isolated_app) as client:
            # --- Workstream B: Graph + Warehouses ---
            h_res = client.get("/api/v1/health")
            assert h_res.status_code == 200
            assert h_res.json()["data_source"] == "postgresql"
            g_res = client.get("/api/v1/graph")
            assert g_res.status_code == 200
            g_body = g_res.json()
            assert len(g_body["nodes"]) == 19
            assert len(g_body["edges"]) == 21
            node_ids = {n["id"] for n in g_body["nodes"]}
            assert {"SUP-01", "SUP-02", "PART-05", "PROD-01", "ORD-01", "ORD-02"} <= node_ids
            assert "SUP-03" not in node_ids  # SUP-03 lives in recovery_options, not graph suppliers

            wh_res = client.get("/api/v1/warehouses")
            assert wh_res.status_code == 200
            assert wh_res.json() == []
            wh_create = client.post(
                "/api/v1/warehouses",
                json={
                    "warehouse_code": "WH-P7",
                    "name": "Phase 7 Test Depot",
                    "location": "Pune, MH",
                    "is_active": True,
                },
            )
            assert wh_create.status_code == 201
            assert any(w["warehouse_code"] == "WH-P7" for w in client.get("/api/v1/warehouses").json())

            # --- Workstream C: Canonical 8h Benchmark & Custom Simulation ---
            bench_res = client.get("/api/v1/simulation/benchmark")
            assert bench_res.status_code == 200
            bench = bench_res.json()
            assert bench["event"]["supplier_id"] == "SUP-01"
            assert bench["event"]["delay_duration_hours"] == 8.0
            assert bench["stockout"]["part_id"] == "PART-05"
            assert bench["stockout"]["stockout_hour"] == 8.0
            assert {b["order_id"] for b in bench["stockout"]["breached_orders"]} == {"ORD-01", "ORD-02"}
            assert bench["intervention"]["delta_t_hours"] == 3.0
            assert bench["intervention"]["status"] == "FEASIBLE"
            assert bench["execution_time_ms"] >= 0.0
            warm_bench_res = client.get("/api/v1/simulation/benchmark")
            assert warm_bench_res.status_code == 200
            assert warm_bench_res.json()["execution_time_ms"] < 25.0

            custom_res = client.post(
                "/api/v1/simulation/disrupt",
                json={
                    "supplier_id": "SUP-02",
                    "disruption_type": "SUPPLIER_DELAY",
                    "delay_duration_hours": 6.0,
                    "description": "Phase 7 custom dynamic simulation",
                },
            )
            assert custom_res.status_code == 200
            assert custom_res.json()["event"]["supplier_id"] == "SUP-02"

            bad_sim = client.post(
                "/api/v1/simulation/disrupt",
                json={"supplier_id": "SUP-999", "delay_duration_hours": 8.0},
            )
            assert bad_sim.status_code == 422

            # --- Workstream D: Recovery Persist -> Reload After Service Reinit -> Compare ---
            rec_res = client.post(
                "/api/v1/recovery/recommend",
                json={
                    "disruption_id": bench["event"]["event_id"],
                    "supplier_id": "SUP-01",
                    "delay_duration_hours": 8.0,
                    "part_id": "PART-05",
                    "current_supplier_id": "SUP-01",
                    "current_hour": 0.0,
                    "stockout_hour": 8.0,
                    "cost_weight": 0.5,
                    "delay_weight": 0.5,
                    "top_k": 10,
                },
            )
            assert rec_res.status_code == 200
            plan = rec_res.json()
            plan_id = plan["plan_id"]
            assert plan_id.startswith("REC-")
            assert any(o.get("supplier_id") == "SUP-03" for o in plan["options"])
            assert any("EXPRESS_FREIGHT" in o.get("levers", []) for o in plan["options"])

            # Simulate service restart using a brand-new RecoveryService backed by the same DB
            fresh_rec = RecoveryService(graph_svc=pg_gs, sim_svc=pg_sim, db_engine=eng)
            monkeypatch.setattr("backend.app.api.v1.endpoints.recovery.recovery_service", fresh_rec)

            fetched = client.get(f"/api/v1/recovery/{plan_id}")
            assert fetched.status_code == 200
            assert fetched.json()["plan_id"] == plan_id
            assert len(fetched.json()["options"]) == len(plan["options"])

            compared = client.get(f"/api/v1/recovery/{plan_id}/compare")
            assert compared.status_code == 200
            assert compared.json()["plan_id"] == plan_id
            assert len(compared.json()["options"]) >= 1

            # Verify DB persistence directly in PostgreSQL
            with Session(eng) as s:
                assert s.scalar(
                    select(func.count(RecoveryPlan.id)).where(RecoveryPlan.plan_code == plan_id)
                ) == 1
                assert s.scalar(select(func.count(RecoveryPlanOption.id))) >= len(plan["options"])

            # Missing optional request fields handled cleanly without fabricated crash
            minimal_opt_plan = fresh_rec.recommend(
                RecoveryRecommendRequest(supplier_id="SUP-01", delay_duration_hours=8.0)
            )
            assert minimal_opt_plan.plan_id.startswith("REC-")

            # --- Workstream E: Full Import E2E + Refresh-Pending Retry + Error/Cancel ---
            bad_upload = client.post(
                "/api/v1/import/upload",
                files={
                    "file": (
                        "bad_orders.csv",
                        b"order_id,product_id,quantity,customer,delivery_deadline_hours\nORD-BAD,PROD-404,10,X,5\n",
                        "text/csv",
                    )
                },
            )
            assert bad_upload.status_code == 201
            bad_id = bad_upload.json()["import_id"]
            val_bad = client.post("/api/v1/import/validate", json={"import_id": bad_id})
            assert val_bad.status_code == 200
            assert val_bad.json()["is_valid"] is False
            err_bad = client.get(f"/api/v1/import/{bad_id}/errors")
            assert err_bad.status_code == 200
            assert err_bad.json()["blocking_error_count"] >= 1
            cancelled = pg_imp.cancel_import(bad_id)
            assert cancelled.status == "failed"
            assert "cancelled" in (cancelled.message or "").lower()

            # Valid CSV upload -> validate -> preview -> execute with simulated post-commit graph refresh failure
            good_upload = client.post(
                "/api/v1/import/upload",
                files={
                    "file": (
                        "suppliers_p7.csv",
                        b"supplier_id,name,location,recovery_lead_time_hours\nSUP-77,Phase 7 Live Supplier,Mumbai,3.5\n",
                        "text/csv",
                    )
                },
            )
            assert good_upload.status_code == 201
            imp_id = good_upload.json()["import_id"]
            assert client.post("/api/v1/import/validate", json={"import_id": imp_id}).json()["is_valid"] is True
            assert client.get(f"/api/v1/import/{imp_id}/preview").json()["entities"][0]["inserts"] == 1

            orig_refresh = pg_gs.refresh_from_database
            monkeypatch.setattr(
                pg_gs,
                "refresh_from_database",
                lambda: (_ for _ in ()).throw(RuntimeError("Simulated PG graph refresh failure")),
            )
            exec_fail = client.post(f"/api/v1/import/{imp_id}/execute", json={"mode": "UPDATE"})
            assert exec_fail.status_code == 503
            err_body = exec_fail.json()
            assert err_body["error_code"] == "GRAPH_REFRESH_FAILED"
            assert err_body["committed"] is True
            assert err_body["rolled_back"] is False
            assert err_body["graph_refreshed"] is False
            assert err_body["retry_available"] is True
            assert err_body["import_id"] == imp_id

            # Confirm committed DB record is preserved in PostgreSQL
            with Session(eng) as s:
                assert s.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-77")) is not None
                staged_row = StagedImportRepository(s).get_by_import_code(imp_id)
                assert staged_row is not None
                assert staged_row.status == "committed"
                assert staged_row.graph_refreshed is False
                assert s.scalar(select(func.count(StagedImport.id))) >= 1

            # Restore refresh and retry WITHOUT re-executing the DB import transaction
            monkeypatch.setattr(pg_gs, "refresh_from_database", orig_refresh)
            monkeypatch.setattr(
                "backend.app.services.import_service.execute_transactional_import",
                lambda **_kw: (_ for _ in ()).throw(
                    AssertionError("execute_transactional_import must not rerun during refresh retry!")
                ),
            )
            retry_res = client.post(f"/api/v1/import/{imp_id}/refresh")
            assert retry_res.status_code == 200
            retry_body = retry_res.json()
            assert retry_body["committed"] is True
            assert retry_body["graph_refreshed"] is True

            # Verify graph & history updated
            g_after = client.get("/api/v1/graph").json()
            assert "SUP-77" in {n["id"] for n in g_after["nodes"]}
            hist = client.get("/api/v1/import/history").json()
            assert any(item["import_id"] == imp_id for item in hist["items"])
    finally:
        reset_engine()
        eng.dispose()
        # Leave isolated TEST_DATABASE_URL clean and canonically seeded at 0003
        _reset_and_seed_pg(test_url)
