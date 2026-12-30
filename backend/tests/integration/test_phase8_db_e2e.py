"""Phase 8: Database integration, E2E handoff, concurrency, and reliability tests."""

from __future__ import annotations

import os
import pathlib
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from unittest.mock import patch

import networkx as nx
import pytest
from alembic.config import Config
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from backend.app.database import get_db, reset_engine
from backend.app.database.import_persistence import (
    ImportDatasetPayload,
    ImportFindingInput,
    execute_transactional_import,
)
from backend.app.database.models import (
    BOM,
    Customer,
    ImportJob,
    Inventory,
    Material,
    Order,
    OrderLine,
    ProductionUnit,
    Supplier,
    Warehouse,
)
from backend.app.database.repositories import (
    BOMRepository,
    ImportAuditRepository,
    MaterialRepository,
    OrderRepository,
    ProductRepository,
    SupplierMaterialRepository,
    SupplierRepository,
)
from backend.app.database.seeds import run_scenario_seed
from backend.app.domain.graph.builder import build_graph
from backend.app.main import app as main_app
from backend.app.services.simulation_service import SimulationService

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
ALEMBIC_INI = REPO_ROOT / "alembic.ini"


def _make_isolated_sqlite_engine(db_path: pathlib.Path):
    """Create a transactional local SQLite engine migrated via Alembic to head (0002)."""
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
def phase8_engine(tmp_path):
    engine = _make_isolated_sqlite_engine(tmp_path / "phase8_e2e.sqlite")
    yield engine
    engine.dispose()


def _project_committed_db_to_graph_payload(session: Session) -> dict:
    """Read committed relational entities via Soumya's repositories for Aadee's graph refresh."""
    sup_repo = SupplierRepository(session)
    mat_repo = MaterialRepository(session)
    sm_repo = SupplierMaterialRepository(session)
    prod_repo = ProductRepository(session)
    bom_repo = BOMRepository(session)
    ord_repo = OrderRepository(session)

    suppliers = [
        {
            "id": s.supplier_code,
            "kind": "supplier",
            "name": s.name,
            "label": s.label,
            "location": s.location,
            "note": s.note,
            "recovery_lead_time_hours": s.recovery_lead_time_hours,
        }
        for s in sup_repo.list_paginated(limit=500)
    ]
    parts = [
        {
            "id": m.material_code,
            "kind": "part",
            "name": m.name,
            "label": m.label,
            "stock_on_hand": m.stock_on_hand,
            "daily_consumption": m.daily_consumption,
            "days_of_supply": m.days_of_supply,
            "initial_stock_units": m.initial_stock_units,
            "hourly_consumption_units": m.hourly_consumption_units,
        }
        for m in mat_repo.list_paginated(limit=500)
    ]
    products = [
        {
            "id": p.product_code,
            "kind": "product",
            "name": p.name,
            "label": p.label,
            "parts_needed": p.parts_needed or "",
        }
        for p in prod_repo.list_paginated(limit=500)
    ]
    orders = []
    fulfills_edges = []
    for o in ord_repo.list_paginated(limit=500):
        loaded_order = ord_repo.get_with_lines(o.order_code)
        assert loaded_order is not None
        first_line = loaded_order.lines[0] if loaded_order.lines else None
        product_code = first_line.product.product_code if first_line else ""
        qty = sum(line.quantity for line in loaded_order.lines)
        orders.append(
            {
                "id": loaded_order.order_code,
                "kind": "order",
                "label": loaded_order.label or loaded_order.order_code,
                "customer": loaded_order.customer.name,
                "product_id": product_code,
                "quantity": qty,
                "deadline": loaded_order.deadline_date.isoformat()
                if loaded_order.deadline_date
                else "",
                "delivery_deadline_hours": loaded_order.delivery_deadline_hours,
            }
        )
        for line in loaded_order.lines:
            fulfills_edges.append(
                {
                    "relation": "FULFILLS",
                    "source": line.product.product_code,
                    "target": loaded_order.order_code,
                }
            )

    supplies_edges = [
        {
            "relation": "SUPPLIES",
            "source": sm.supplier.supplier_code,
            "target": sm.material.material_code,
            "lead_time_hours": sm.lead_time_hours,
            "max_capacity_units_per_day": sm.max_capacity_units_per_day,
        }
        for sm in sm_repo.list_paginated(limit=500)
    ]
    used_in_edges = []
    for p in prod_repo.list_paginated(limit=500):
        active_bom = bom_repo.get_active_for_product(p.id)
        if active_bom is not None:
            for item in active_bom.items:
                used_in_edges.append(
                    {
                        "relation": "USED_IN",
                        "source": item.material.material_code,
                        "target": p.product_code,
                        "quantity_per_unit": item.quantity_per_unit,
                    }
                )

    return {
        "nodes": {
            "suppliers": suppliers,
            "parts": parts,
            "products": products,
            "orders": orders,
        },
        "edges": {
            "supplies": supplies_edges,
            "used_in": used_in_edges,
            "fulfills": fulfills_edges,
        },
        "simulation": {"simulation_horizon_hours": 72},
    }


def _build_divyanshu_normalized_full_payload() -> ImportDatasetPayload:
    """Representative normalized 12-entity payload matching Divyanshu/Aadee contracts."""
    return ImportDatasetPayload(
        suppliers=[
            {
                "supplier_code": "SUP-01",
                "name": "Apex Components",
                "location": "Pune",
                "recovery_lead_time_hours": "5.0",
            },
            {
                "supplier_code": "SUP-02",
                "name": "Bharat Precision Parts",
                "location": "Indore",
                "recovery_lead_time_hours": 6.0,
            },
        ],
        materials=[
            {
                "material_code": "PART-05",
                "name": "Wiring Harness",
                "unit": "pcs",
                "stock_on_hand": 10,
                "daily_consumption": 30,
                "days_of_supply": 0.33,
                "initial_stock_units": 10.0,
                "hourly_consumption_units": 1.25,
            },
            {
                "material_code": "PART-01",
                "name": "Control Board",
                "unit": "pcs",
                "stock_on_hand": 120,
                "daily_consumption": 20,
                "days_of_supply": 6.0,
                "initial_stock_units": 120.0,
                "hourly_consumption_units": 0.8333,
            },
        ],
        supplier_materials=[
            {
                "supplier_code": "SUP-01",
                "material_code": "PART-05",
                "lead_time_hours": 18,
                "max_capacity_units_per_day": 200,
                "unit_cost": Decimal("14.7500"),
                "min_order_qty": 10,
                "is_primary": True,
            },
            {
                "supplier_code": "SUP-02",
                "material_code": "PART-05",
                "lead_time_hours": 36,
                "max_capacity_units_per_day": 120,
                "unit_cost": "18.5000",
                "min_order_qty": 20,
                "is_primary": False,
            },
        ],
        products=[
            {
                "product_code": "PROD-01",
                "name": "Smart Controller Unit",
                "parts_needed": "PART-01 x1, PART-05 x2",
            }
        ],
        boms=[
            {
                "bom_code": "BOM-PROD-01-V1",
                "product_code": "PROD-01",
                "version": "v1",
                "is_active": True,
            }
        ],
        bom_items=[
            {"bom_code": "BOM-PROD-01-V1", "material_code": "PART-01", "quantity_per_unit": 1},
            {"bom_code": "BOM-PROD-01-V1", "material_code": "PART-05", "quantity_per_unit": 2},
        ],
        warehouses=[
            {"warehouse_code": "WH-PUNE", "name": "Pune Plant Warehouse", "location": "Pune"}
        ],
        inventory=[
            {
                "warehouse_code": "WH-PUNE",
                "material_code": "PART-05",
                "physical_qty": 10.0,
                "reserved_qty": 0.0,
                "damaged_qty": 0.0,
            },
            {
                "warehouse_code": "WH-PUNE",
                "product_code": "PROD-01",
                "physical_qty": 4.0,
                "reserved_qty": 1.0,
                "damaged_qty": 0.0,
            },
        ],
        customers=[{"name": "Meridian Retail"}, {"name": "Zenith Electronics"}],
        orders=[
            {
                "order_code": "ORD-01",
                "customer_name": "Meridian Retail",
                "deadline_date": "2026-11-05",
                "delivery_deadline_hours": 10.0,
                "priority": 1,
            },
            {
                "order_code": "ORD-02",
                "customer_name": "Zenith Electronics",
                "deadline_date": date(2026, 11, 7),
                "delivery_deadline_hours": 12.0,
                "priority": 2,
            },
        ],
        order_lines=[
            {
                "order_line_code": "ORD-01-L01",
                "order_code": "ORD-01",
                "product_code": "PROD-01",
                "line_number": 1,
                "quantity": 40,
                "priority": 1,
                "deadline_date": "2026-11-05",
                "delivery_deadline_hours": 10.0,
            },
            {
                "order_line_code": "ORD-02-L01",
                "order_code": "ORD-02",
                "product_code": "PROD-01",
                "line_number": 1,
                "quantity": 25,
            },
        ],
        production_units=[
            {
                "unit_code": "LINE-A1",
                "name": "Controller Assembly Line 1",
                "location": "Pune",
                "capacity_per_hour": 15.0,
            }
        ],
        warnings=[
            ImportFindingInput(
                entity_type="inventory",
                error_code="LOW_STOCK_WARNING",
                message="PART-05 physical stock equals 0.33 days of supply",
                severity="warning",
                row_number=2,
                business_key="WH-PUNE:PART-05",
                field_name="physical_qty",
            )
        ],
    )


def test_e2e_import_commit_gates_graph_refresh_and_feeds_simulation(phase8_engine):
    """Graph refresh triggers ONLY after commit; committed DB hydrates NetworkX for simulation."""
    # Seed canonical baseline first and hydrate baseline graph
    seed_report = run_scenario_seed(engine=phase8_engine)
    assert seed_report.inserted == 52

    with Session(phase8_engine) as s:
        active_graph: nx.DiGraph = build_graph(_project_committed_db_to_graph_payload(s))
    assert active_graph.number_of_nodes() == 19
    assert active_graph.number_of_edges() == 21

    refresh_calls = 0

    def _run_import_with_graph_hook(**kwargs):
        nonlocal refresh_calls, active_graph
        result = execute_transactional_import(**kwargs)
        if result.committed and result.graph_refresh_required:
            refresh_calls += 1
            with Session(phase8_engine) as verify_s:
                active_graph = build_graph(_project_committed_db_to_graph_payload(verify_s))
        return result

    # 1. Failed Replace (explicit conflicting order_line_code on occupied line_number)
    #    must roll back and NEVER call graph refresh!
    bad_payload = _build_divyanshu_normalized_full_payload()
    bad_payload.order_lines.append(
        {
            "order_line_code": "ORD-01-CONFLICT",
            "order_code": "ORD-01",
            "product_code": "PROD-01",
            "line_number": 1,  # Conflicts with ORD-01-L01
            "quantity": 5,
        }
    )
    failed_res = _run_import_with_graph_hook(
        payload=bad_payload,
        dataset_scope="full_dataset",
        import_mode="replace",
        confirm_replace=True,
        source_filename="bad_full.xlsx",
        file_format="xlsx",
        engine=phase8_engine,
    )
    assert failed_res.committed is False
    assert failed_res.graph_refresh_required is False
    assert failed_res.status == "rolled_back"
    assert refresh_calls == 0
    assert active_graph.number_of_nodes() == 19  # Unchanged!

    # 2. Recovery after failure: clean full Replace succeeds, refreshes graph,
    #    and refreshed graph runs Sprint 2 simulation cleanly.
    good_payload = _build_divyanshu_normalized_full_payload()
    ok_res = _run_import_with_graph_hook(
        payload=good_payload,
        dataset_scope="full_dataset",
        import_mode="replace",
        confirm_replace=True,
        source_filename="clean_full.xlsx",
        file_format="xlsx",
        engine=phase8_engine,
    )
    assert ok_res.committed is True
    assert ok_res.graph_refresh_required is True
    assert ok_res.status == "completed"
    assert ok_res.warning_count == 1
    assert refresh_calls == 1

    with Session(phase8_engine) as s:
        assert s.scalar(select(func.count()).select_from(Warehouse)) == 1
        assert s.scalar(select(func.count()).select_from(Inventory)) == 2
        assert s.scalar(select(func.count()).select_from(ProductionUnit)) == 1
        assert s.scalar(select(func.count()).select_from(Customer)) == 2
        assert s.scalar(select(func.count()).select_from(BOM)) == 1
        jobs = ImportAuditRepository(s).list_jobs()
        assert [j.status for j in jobs[:2]] == ["completed", "rolled_back"]
        sim_scenario = _project_committed_db_to_graph_payload(s)

    sim_service = SimulationService(graph=active_graph, scenario=sim_scenario)
    sim_out = sim_service.simulate_from_params(
        supplier_id="SUP-01", delay_duration_hours=8.0
    )
    assert sim_out["critical_part"]["part_id"] == "PART-05"
    assert sim_out["stockout"]["stockout_hour"] == 8.0
    assert {b["order_id"] for b in sim_out["stockout"]["breached_orders"]} == {"ORD-01", "ORD-02"}
    assert sim_out["intervention"]["delta_t_hours"] == 3.0
    assert sim_out["intervention"]["status"] == "FEASIBLE"


def test_concurrent_update_imports_are_serialized_without_duplicates(phase8_engine):
    """Concurrent threads executing transactional imports serialize cleanly with zero duplicates."""
    run_scenario_seed(engine=phase8_engine)

    def _worker(idx: int):
        payload = ImportDatasetPayload(
            suppliers=[
                {
                    "supplier_code": f"SUP-CONC-{idx}",
                    "name": f"Concurrent Vendor {idx}",
                    "location": "Hyderabad",
                    "recovery_lead_time_hours": 4.0,
                },
                {
                    "supplier_code": "SUP-SHARED",
                    "name": "Shared Supplier",
                    "location": "Pune",
                },
            ]
        )
        return execute_transactional_import(
            payload=payload,
            dataset_scope="suppliers",
            import_mode="update",
            source_filename=f"worker_{idx}.csv",
            file_format="csv",
            engine=phase8_engine,
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_worker, range(4)))

    assert all(r.committed is True and r.graph_refresh_required is True for r in results)
    assert sum(r.inserted_count for r in results) == 5  # 4 unique + 1 shared

    with Session(phase8_engine) as s:
        # 2 seeded + 4 worker-specific + 1 shared = 7 exact suppliers (no duplicates)
        assert s.scalar(select(func.count()).select_from(Supplier)) == 7


def test_fastapi_get_db_dependency_and_sprint2_endpoints_integration(phase8_engine):
    """Verify FastAPI get_db dependency works cleanly alongside Sprint 2 routes & /api/health/db."""
    run_scenario_seed(engine=phase8_engine)
    factory = sessionmaker(
        bind=phase8_engine,
        class_=Session,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    test_app = FastAPI()

    @test_app.get("/db-orders/{order_code}")
    def _read_order(order_code: str, db: Session = Depends(get_db)):
        order = OrderRepository(db).get_with_lines(order_code)
        assert order is not None
        return {
            "order_code": order.order_code,
            "customer": order.customer.name,
            "lines": [
                {
                    "order_line_code": line.order_line_code,
                    "product_code": line.product.product_code,
                    "quantity": line.quantity,
                    "effective_deadline_hours": line.effective_delivery_deadline_hours,
                }
                for line in order.lines
            ],
        }

    with patch("backend.app.database.session.get_session_factory", return_value=factory):
        with TestClient(test_app) as client:
            res = client.get("/db-orders/ORD-01")
            assert res.status_code == 200
            body = res.json()
            assert body["customer"] == "Meridian Retail"
            assert body["lines"][0]["order_line_code"] == "ORD-01-L01"
            assert body["lines"][0]["effective_deadline_hours"] == 10.0

    # Verify main FastAPI app health, Sprint 2 benchmark endpoint, and shutdown engine disposal
    reset_engine()
    with TestClient(main_app) as main_client:
        h = main_client.get("/api/health")
        assert h.status_code == 200
        assert h.json()["node_count"] == 19

        bench = main_client.get("/api/disruptions/benchmark")
        assert bench.status_code == 200
        bdata = bench.json()
        assert bdata["critical_part"]["part_id"] == "PART-05"
        assert bdata["stockout"]["stockout_hour"] == 8.0
        assert bdata["intervention"]["delta_t_hours"] == 3.0
        assert bdata["intervention"]["status"] == "FEASIBLE"


def test_local_postgresql_full_lifecycle_when_configured():
    """Execute migration, seeding, repository CRUD, and transactional import against local PostgreSQL if configured."""
    test_pg_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not test_pg_url:
        pytest.skip(
            "Local PostgreSQL E2E test pending: TEST_DATABASE_URL is not set "
            "(remote Supabase is never modified)."
        )
    if "supabase" in test_pg_url.lower():
        pytest.fail("TEST_DATABASE_URL must never point to remote Supabase.")

    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", test_pg_url)
    command.upgrade(cfg, "head")

    pg_engine = create_engine(test_pg_url)
    try:
        seed_res = run_scenario_seed(engine=pg_engine)
        assert seed_res.relationship_check["valid"] is True
        ok_res = execute_transactional_import(
            payload=ImportDatasetPayload(
                warehouses=[{"warehouse_code": "WH-PG-01", "name": "PG Test WH"}]
            ),
            dataset_scope="warehouses",
            import_mode="update",
            engine=pg_engine,
        )
        assert ok_res.committed is True
        with Session(pg_engine) as s:
            assert s.scalar(select(func.count()).select_from(Order)) == 10
            assert s.scalar(select(func.count()).select_from(OrderLine)) == 10
            assert s.scalar(select(func.count()).select_from(Material)) == 5
            import_job_count = s.scalar(select(func.count()).select_from(ImportJob))
            assert import_job_count is not None and import_job_count >= 1
            _ = uuid.UUID(ok_res.import_job_id)
    finally:
        pg_engine.dispose()
