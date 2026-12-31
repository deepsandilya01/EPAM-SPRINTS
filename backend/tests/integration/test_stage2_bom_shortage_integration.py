"""Stage 2 Integration Tests: DB vs Scenario consistency, InventoryRepository, and 120-harness fix."""

from __future__ import annotations

import pathlib

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from alembic import command
from backend.app.core.config import get_test_database_url
from backend.app.database.connection import build_engine, verify_database_connection
from backend.app.database.models import Material, RecoveryPlan
from backend.app.database.repositories import InventoryRepository, WarehouseRepository
from backend.app.database.seeds import run_scenario_seed
from backend.app.schemas.recovery import RecoveryRecommendRequest
from backend.app.services.graph_service import GraphService
from backend.app.services.recovery_service import RecoveryService
from backend.app.services.simulation_service import SimulationService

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


@pytest.mark.integration
def test_canonical_120_harness_parity_between_db_and_scenario_fixture(tmp_path):
    """Test 1 & Test 11: DB-backed and scenario-backed RecoveryService yield identical 120-harness plan."""
    eng = _migrated_sqlite(tmp_path / "stage2_parity.sqlite")
    try:
        run_scenario_seed(engine=eng)

        # DB-backed pipeline
        db_gs = GraphService(engine=eng)
        db_sim = SimulationService(graph_service=db_gs)
        db_rec = RecoveryService(sim_svc=db_sim, graph_svc=db_gs, db_engine=eng)
        db_plan = db_rec.recommend(
            RecoveryRecommendRequest(supplier_id="SUP-01", delay_duration_hours=8.0)
        )

        # Fixture-backed pipeline
        fx_gs = GraphService(use_database=False)
        fx_gs.configure_fixture_mode()
        fx_gs.initialize_from_startup()
        fx_sim = SimulationService(graph_service=fx_gs)
        fx_rec = RecoveryService(sim_svc=fx_sim, graph_svc=fx_gs)
        fx_plan = fx_rec.recommend(
            RecoveryRecommendRequest(supplier_id="SUP-01", delay_duration_hours=8.0)
        )

        for label, plan in (("db", db_plan), ("fixture", fx_plan)):
            assert plan.status.value == "SUCCESS", label
            assert plan.part_id == "PART-05", label
            assert plan.simulation_summary is not None, label
            shortage = plan.simulation_summary["shortage_summary"]
            assert shortage["gross_demand"] == 130.0, label
            assert shortage["available_inventory"] == 10.0, label
            assert shortage["net_shortage"] == 120.0, label
            assert shortage["status"] == "SHORTAGE", label

            assert len(plan.options) == 3, label
            assert all(opt.units_requested == 120 for opt in plan.options), label
            sup02_exp = next(o for o in plan.options if o.option_id == "SUP-02-EXPRESS")
            assert sup02_exp.units_fulfilled == 120, label
            assert sup02_exp.total_cost == 2580.0, label
            assert sup02_exp.status == "FEASIBLE", label
            assert set(sup02_exp.fulfilled_order_ids) == {"ORD-01", "ORD-02"}, label

        assert db_plan.simulation_summary["shortage_summary"]["inventory_source"] == "postgresql_material_fallback"
        assert fx_plan.simulation_summary["shortage_summary"]["inventory_source"] == "scenario_fixture"
    finally:
        eng.dispose()


@pytest.mark.integration
def test_db_inventory_repository_overrides_material_fallback_and_excludes_reserved_damaged(tmp_path):
    """Tests 3, 4, 5 & 9 on DB: Active warehouse Inventory overrides Material fallback & excludes reserved/damaged/zero."""
    eng = _migrated_sqlite(tmp_path / "stage2_wh.sqlite")
    try:
        run_scenario_seed(engine=eng)
        with Session(eng) as s:
            mat = s.scalar(select(Material).where(Material.material_code == "PART-05"))
            assert mat is not None
            wh_repo = WarehouseRepository(s)
            inv_repo = InventoryRepository(s)
            wh1 = wh_repo.create(warehouse_code="WH-01", name="Pune Hub", is_active=True)
            wh2 = wh_repo.create(warehouse_code="WH-02", name="Mumbai Annex", is_active=True)
            wh_inactive = wh_repo.create(warehouse_code="WH-OLD", name="Decommissioned", is_active=False)

            # WH-01 usable = 12 - 4 - 2 = 6; WH-02 usable = 15 - 1 - 0 = 14 -> total usable = 20
            # WH-OLD has 500 physical but is_active=False so excluded cleanly
            inv_repo.upsert_balance(
                warehouse_id=wh1.id, material_id=mat.id, physical_qty=12.0, reserved_qty=4.0, damaged_qty=2.0
            )
            inv_repo.upsert_balance(
                warehouse_id=wh2.id, material_id=mat.id, physical_qty=15.0, reserved_qty=1.0, damaged_qty=0.0
            )
            inv_repo.upsert_balance(
                warehouse_id=wh_inactive.id, material_id=mat.id, physical_qty=500.0, reserved_qty=0.0, damaged_qty=0.0
            )
            s.commit()

            fetched_rows = inv_repo.list_by_material_code("PART-05", active_warehouses_only=True)
            assert [r.warehouse.warehouse_code for r in fetched_rows] == ["WH-01", "WH-02"]

        gs = GraphService(engine=eng)
        sim = SimulationService(graph_service=gs)
        rec = RecoveryService(sim_svc=sim, graph_svc=gs, db_engine=eng)
        # delay=14.0 -> resupply=19.0 > 16.0 (20.0 / 1.25), so PART-05 stocks out & breaches ORD-01, ORD-02
        plan = rec.recommend(RecoveryRecommendRequest(supplier_id="SUP-01", delay_duration_hours=14.0))

        shortage = plan.simulation_summary["shortage_summary"]
        assert shortage["inventory_source"] == "postgresql_inventory"
        assert shortage["physical_inventory"] == 27.0
        assert shortage["reserved_inventory"] == 5.0
        assert shortage["damaged_inventory"] == 2.0
        assert shortage["available_inventory"] == 20.0
        assert shortage["gross_demand"] == 130.0
        assert shortage["net_shortage"] == 110.0
        assert all(opt.units_requested == 110 for opt in plan.options)

        # Now set both active warehouses to 0 usable stock (all reserved/damaged) -> must NOT fall back to Material 10
        with Session(eng) as s:
            mat = s.scalar(select(Material).where(Material.material_code == "PART-05"))
            wh_repo = WarehouseRepository(s)
            inv_repo = InventoryRepository(s)
            wh1 = wh_repo.get_by_code("WH-01")
            wh2 = wh_repo.get_by_code("WH-02")
            assert mat is not None and wh1 is not None and wh2 is not None
            inv_repo.upsert_balance(warehouse_id=wh1.id, material_id=mat.id, physical_qty=10.0, reserved_qty=10.0, damaged_qty=0.0)
            inv_repo.upsert_balance(warehouse_id=wh2.id, material_id=mat.id, physical_qty=5.0, reserved_qty=2.0, damaged_qty=3.0)
            s.commit()

        gs.refresh_from_database()
        sim.reset_to_baseline()
        zero_orders, zero_direct = rec._extract_orders_with_shortage(
            ["ORD-01", "ORD-02"], part_id="PART-05"
        )
        assert zero_direct is not None
        assert zero_direct.inventory_source == "postgresql_inventory"
        assert zero_direct.available_inventory == 0.0
        assert zero_direct.gross_demand == 130.0
        assert zero_direct.net_shortage == 130.0
        assert sum(o.required_quantity for o in zero_orders) == 130

        plan_zero = rec.recommend(RecoveryRecommendRequest(supplier_id="SUP-01", delay_duration_hours=8.0))
        shortage_zero = plan_zero.simulation_summary["shortage_summary"]
        assert shortage_zero["inventory_source"] == "postgresql_inventory"
        assert shortage_zero["available_inventory"] == 0.0
        assert shortage_zero["net_shortage"] == shortage_zero["gross_demand"]
    finally:
        eng.dispose()


@pytest.mark.integration
def test_full_stock_coverage_produces_zero_shortage_without_emergency_order(tmp_path):
    """Test 9b: When active DB inventory >= gross BOM demand, net_shortage == 0 and no procurement is requested."""
    eng = _migrated_sqlite(tmp_path / "stage2_covered.sqlite")
    try:
        run_scenario_seed(engine=eng)
        with Session(eng) as s:
            mat = s.scalar(select(Material).where(Material.material_code == "PART-05"))
            assert mat is not None
            wh = WarehouseRepository(s).create(warehouse_code="WH-BUF", name="Buffer WH", is_active=True)
            InventoryRepository(s).upsert_balance(
                warehouse_id=wh.id, material_id=mat.id, physical_qty=460.0, reserved_qty=10.0, damaged_qty=0.0
            )
            s.commit()

        gs = GraphService(engine=eng)
        sim = SimulationService(graph_service=gs)
        rec = RecoveryService(sim_svc=sim, graph_svc=gs, db_engine=eng)
        rec_orders, direct_shortage = rec._extract_orders_with_shortage(
            ["ORD-01", "ORD-02"], part_id="PART-05"
        )
        assert rec_orders == []
        assert direct_shortage is not None
        assert direct_shortage.gross_demand == 130.0
        assert direct_shortage.available_inventory == 450.0
        assert direct_shortage.net_shortage == 0.0
        assert direct_shortage.status == "NO_SHORTAGE"

        plan = rec.recommend(
            RecoveryRecommendRequest(
                supplier_id="SUP-01",
                delay_duration_hours=8.0,
                part_id="PART-05",
            )
        )
        shortage = plan.simulation_summary["shortage_summary"]
        assert shortage["available_inventory"] == 450.0
        assert shortage["net_shortage"] == 0.0
        assert shortage["status"] == "NO_SHORTAGE"
        assert plan.status.value == "SUCCESS"
        assert plan.options == []
    finally:
        eng.dispose()


@pytest.mark.integration
def test_postgresql_test_db_bom_shortage_and_warehouse_inventory():
    """Verify BOM-scaled 120-harness calculation & warehouse inventory against isolated PostgreSQL TEST_DATABASE_URL."""
    test_url = get_test_database_url()
    if not test_url:
        pytest.skip("TEST_DATABASE_URL is not configured.")
    assert ".supabase." not in test_url.lower(), "TEST_DATABASE_URL must never point to Supabase."

    eng = build_engine(test_url)
    try:
        try:
            verify_database_connection(eng)
        except Exception:
            pytest.skip("Isolated PostgreSQL TEST_DATABASE_URL is unreachable.")

        run_scenario_seed(engine=eng)
        gs = GraphService(engine=eng)
        sim = SimulationService(graph_service=gs)
        rec = RecoveryService(sim_svc=sim, graph_svc=gs, db_engine=eng)

        created_plan_codes: list[str] = []
        plan = rec.recommend(RecoveryRecommendRequest(supplier_id="SUP-01", delay_duration_hours=8.0))
        created_plan_codes.append(plan.plan_id)
        shortage = plan.simulation_summary["shortage_summary"]
        assert shortage["gross_demand"] == 130.0
        assert shortage["available_inventory"] == 10.0
        assert shortage["net_shortage"] == 120.0
        assert all(opt.units_requested == 120 for opt in plan.options)

        # Temporarily insert a warehouse inventory record, test PG query path, then remove test warehouse/inv/plan rows
        with Session(eng) as s:
            mat = s.scalar(select(Material).where(Material.material_code == "PART-05"))
            assert mat is not None
            wh = WarehouseRepository(s).create(warehouse_code="WH-PG-S2", name="PG Stage2 Depot", is_active=True)
            InventoryRepository(s).upsert_balance(
                warehouse_id=wh.id, material_id=mat.id, physical_qty=40.0, reserved_qty=15.0, damaged_qty=5.0
            )
            s.commit()

        try:
            pg_plan = rec.recommend(RecoveryRecommendRequest(supplier_id="SUP-01", delay_duration_hours=14.0))
            created_plan_codes.append(pg_plan.plan_id)
            pg_shortage = pg_plan.simulation_summary["shortage_summary"]
            assert pg_shortage["inventory_source"] == "postgresql_inventory"
            assert pg_shortage["available_inventory"] == 20.0
            assert pg_shortage["net_shortage"] == 110.0
            assert all(opt.units_requested == 110 for opt in pg_plan.options)
        finally:
            with Session(eng) as s:
                wh = WarehouseRepository(s).get_by_code("WH-PG-S2")
                if wh is not None:
                    for inv_row in InventoryRepository(s).list_by_warehouse(wh.id):
                        s.delete(inv_row)
                    s.flush()
                    s.delete(wh)
                for code in created_plan_codes:
                    p = s.scalar(select(RecoveryPlan).where(RecoveryPlan.plan_code == code))
                    if p is not None:
                        s.delete(p)
                s.commit()
    finally:
        eng.dispose()
