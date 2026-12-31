"""Stage 5 End-to-End Tests: Disruption -> Simulation -> Shortage -> Intervention -> Recovery & Failure Paths."""

from __future__ import annotations

import pathlib

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from alembic import command
from backend.app.core.config import get_test_database_url
from backend.app.database.connection import build_engine, verify_database_connection
from backend.app.database.models import Material, Order, ProductionUnit, RecoveryPlan
from backend.app.database.repositories import (
    InventoryRepository,
    ProductionUnitRepository,
    WarehouseRepository,
)
from backend.app.database.seeds import run_scenario_seed
from backend.app.main import create_app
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
def test_e2e_disruption_to_recovery_plan_no_auto_execution_and_stale_recheck(tmp_path):
    """Verify full E2E flow: Disruption -> 120 Shortage -> Intervention -> Optimizer -> Persistence -> Stale Inventory Recheck."""
    eng = _migrated_sqlite(tmp_path / "stage5_e2e.sqlite")
    try:
        run_scenario_seed(engine=eng)
        with Session(eng) as s:
            ProductionUnitRepository(s).create(
                unit_code="LINE-E2E", name="E2E Line", capacity_per_hour=20.0, is_active=True
            )
            s.commit()

        gs = GraphService(engine=eng)
        sim = SimulationService(graph_service=gs)
        rec = RecoveryService(sim_svc=sim, graph_svc=gs, db_engine=eng)
        app = create_app(graph_service=gs)

        from backend.app.api.v1.endpoints import disruptions as d_ep
        from backend.app.api.v1.endpoints import recovery as r_ep

        orig_d, orig_r = d_ep.simulation_service, r_ep.recovery_service
        d_ep.simulation_service = sim
        r_ep.recovery_service = rec
        try:
            with TestClient(app) as client:
                # Step 1: Simulation
                sim_res = client.post(
                    "/api/v1/simulation/disrupt",
                    json={"supplier_id": "SUP-01", "delay_duration_hours": 8.0, "current_hour": 1.0},
                )
                assert sim_res.status_code == 200
                sim_body = sim_res.json()
                assert sim_body["aggregate_impact"]["affected_materials_count"] == 3
                assert sim_body["production_unit_feasibility"]["status"] == "FEASIBLE"
                ord01_win = next(
                    o for o in sim_body["order_intervention_windows"] if o["order_id"] == "ORD-01"
                )
                assert ord01_win["feasibility_status"] == "FEASIBLE"

                # Step 2: Recovery Recommendation (Optimizer + Persistence)
                rec_res = client.post(
                    "/api/v1/recovery/recommend",
                    json={"supplier_id": "SUP-01", "delay_duration_hours": 8.0, "current_hour": 1.0},
                )
                assert rec_res.status_code == 200
                plan = rec_res.json()
                plan_id = plan["plan_id"]
                assert plan["status"] == "SUCCESS"
                assert plan["simulation_summary"]["shortage_summary"]["net_shortage"] == 120.0
                sup02_exp = next(o for o in plan["options"] if o["option_id"] == "SUP-02-EXPRESS")
                assert sup02_exp["units_fulfilled"] == 120
                assert sup02_exp["total_cost"] == 2580.0

                # Step 3: Compare & Reload plan
                assert client.get(f"/api/v1/recovery/{plan_id}").status_code == 200
                assert client.get(f"/api/v1/recovery/{plan_id}/compare").status_code == 200

                # Verify NO automatic execution mutated orders or material stock on recommendation
                with Session(eng) as s:
                    p5 = s.scalar(select(Material).where(Material.material_code == "PART-05"))
                    ord01 = s.scalar(select(Order).where(Order.order_code == "ORD-01"))
                    assert p5.initial_stock_units == 10.0
                    assert ord01.status == "PENDING"

                # Step 4: Simulate stale inventory deterioration (10.0 -> 9.0) before human approval ->
                # shortage increases (120 -> 121) and previously 100%-feasible SUP-02-EXPRESS (cap=120) drops to PARTIAL!
                with Session(eng) as s:
                    p5 = s.scalar(select(Material).where(Material.material_code == "PART-05"))
                    wh = WarehouseRepository(s).create(warehouse_code="WH-STALE", name="Stale Check", is_active=True)
                    InventoryRepository(s).upsert_balance(
                        warehouse_id=wh.id, material_id=p5.id, physical_qty=10.0, reserved_qty=1.0, damaged_qty=0.0
                    )  # usable drops from 10.0 to 9.0 (stockout 7.2h -> 12.2h breaches ORD-01 & ORD-02)
                    s.commit()

                gs.refresh_from_database()
                sim.reset_to_baseline()
                recheck_res = client.post(
                    "/api/v1/recovery/recommend",
                    json={"supplier_id": "SUP-01", "delay_duration_hours": 8.0, "current_hour": 1.0},
                )
                assert recheck_res.status_code == 200
                recheck_body = recheck_res.json()
                assert recheck_body["simulation_summary"]["shortage_summary"]["available_inventory"] == 9.0
                assert recheck_body["simulation_summary"]["shortage_summary"]["net_shortage"] == 121.0
                sup02_recheck = next(
                    o for o in recheck_body["options"] if o["option_id"] == "SUP-02-EXPRESS"
                )
                assert sup02_recheck["status"] == "FEASIBLE_PARTIAL"
                assert sup02_recheck["units_fulfilled"] < 121
        finally:
            d_ep.simulation_service = orig_d
            r_ep.recovery_service = orig_r
    finally:
        eng.dispose()


@pytest.mark.integration
def test_e2e_failure_paths_no_feasible_option_insufficient_data_and_missing_prod():
    """Verify failure paths: NO_FEASIBLE_SOLUTION, INSUFFICIENT_DATA, and invalid request bounds."""
    test_url = get_test_database_url()
    if not test_url:
        pytest.skip("TEST_DATABASE_URL is not configured.")
    assert ".supabase." not in test_url.lower()

    eng = build_engine(test_url)
    try:
        try:
            verify_database_connection(eng)
        except Exception:
            pytest.skip("Isolated PostgreSQL TEST_DATABASE_URL unreachable.")

        run_scenario_seed(engine=eng)
        gs = GraphService(engine=eng)
        sim = SimulationService(graph_service=gs)
        rec = RecoveryService(sim_svc=sim, graph_svc=gs, db_engine=eng)
        app = create_app(graph_service=gs)

        from backend.app.api.v1.endpoints import disruptions as d_ep
        from backend.app.api.v1.endpoints import recovery as r_ep

        orig_d, orig_r = d_ep.simulation_service, r_ep.recovery_service
        d_ep.simulation_service = sim
        r_ep.recovery_service = rec
        try:
            with TestClient(app) as client:
                # 1. Missing production_units on PG DB -> explicit NOT_CONFIGURED / warning (not silent FEASIBLE)
                r_warn = client.post(
                    "/api/v1/recovery/recommend",
                    json={"supplier_id": "SUP-01", "delay_duration_hours": 8.0},
                )
                assert r_warn.status_code == 200
                assert "PRODUCTION_UNIT:NOT_CONFIGURED" in (
                    r_warn.json()["simulation_summary"].get("missing_data_warnings") or []
                )

                # 2. Optimizer infeasible path -> NO_FEASIBLE_SOLUTION
                r_infeas = client.post(
                    "/api/v1/recovery/recommend",
                    json={
                        "disruption_id": "EVT-INFEAS-E2E",
                        "part_id": "PART-05",
                        "current_supplier_id": "SUP-01",
                        "current_hour": 0.0,
                        "stockout_hour": 4.0,
                        "affected_orders": [
                            {"order_id": "ORD-01", "required_quantity": 70, "deadline_hours": 5.0, "priority": 5}
                        ],
                        "supplier_options": [
                            {
                                "supplier_id": "SUP-02",
                                "available_quantity": 10,
                                "capacity_units": 10,
                                "lead_time_hours": 10.0,
                                "unit_cost": 14.0,
                            }
                        ],
                    },
                )
                assert r_infeas.status_code == 200
                assert r_infeas.json()["status"] == "NO_FEASIBLE_SOLUTION"
                assert r_infeas.json()["options"] == []
                assert len(r_infeas.json()["rejected_candidates"]) >= 1

                # 3. Missing options/orders -> INSUFFICIENT_DATA
                r_empty = client.post("/api/v1/recovery/recommend", json={"part_id": "PART-05"})
                assert r_empty.status_code == 200
                assert r_empty.json()["status"] == "INSUFFICIENT_DATA"

                # 4. Negative current_hour rejected at API boundary
                assert (
                    client.post(
                        "/api/v1/simulation/disrupt",
                        json={"supplier_id": "SUP-01", "delay_duration_hours": 8.0, "current_hour": -2.0},
                    ).status_code
                    == 422
                )
        finally:
            d_ep.simulation_service = orig_d
            r_ep.recovery_service = orig_r
            with Session(eng) as s:
                for pl in s.scalars(select(RecoveryPlan)).all():
                    s.delete(pl)
                for pu in s.scalars(select(ProductionUnit)).all():
                    s.delete(pu)
                s.commit()
    finally:
        eng.dispose()
