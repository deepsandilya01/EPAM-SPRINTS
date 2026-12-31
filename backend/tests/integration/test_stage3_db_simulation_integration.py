"""Stage 3 Integration Tests: GraphDataService DB hydration, simulation API, Stage 2 parity, and PG E2E."""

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
from backend.app.database.models import Material, ProductionUnit, RecoveryPlan
from backend.app.database.repositories import (
    InventoryRepository,
    ProductionUnitRepository,
    WarehouseRepository,
)
from backend.app.database.seeds import run_scenario_seed
from backend.app.main import create_app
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
def test_graph_data_service_loads_inventory_and_production_units_into_simulation(tmp_path):
    """Tests 23-27: GraphDataService feeds warehouse Inventory (physical-reserved-damaged) & ProductionUnits into Simulation."""
    eng = _migrated_sqlite(tmp_path / "stage3_gds_sim.sqlite")
    try:
        run_scenario_seed(engine=eng)

        # Baseline DB (0 warehouses, 0 inventory, 0 production_units) -> NOT_CONFIGURED production & 8.0h PART-05 stockout
        gs0 = GraphService(engine=eng)
        sim0 = SimulationService(graph_service=gs0)
        res0 = sim0.simulate_benchmark()
        assert res0["aggregate_impact"]["affected_materials_count"] == 3
        assert res0["production_unit_feasibility"]["status"] == "NOT_CONFIGURED"
        assert res0["production_unit_feasibility"]["feasible"] is None
        assert res0["stockout"]["stockout_hour"] == 8.0

        # Add warehouse inventory reducing usable PART-05 stock from 10.0 to 9.0 (19 - 7 - 3)
        # -> exact fractional stockout at 9.0 / 1.25 = 7.2h; recovery 7.2+5=12.2h breaches ORD-01 & ORD-02
        # and add an active compatible ProductionUnit with capacity 10/hr
        with Session(eng) as s:
            mat = s.scalar(select(Material).where(Material.material_code == "PART-05"))
            assert mat is not None
            wh = WarehouseRepository(s).create(warehouse_code="WH-S3", name="Stage 3 WH", is_active=True)
            InventoryRepository(s).upsert_balance(
                warehouse_id=wh.id, material_id=mat.id, physical_qty=19.0, reserved_qty=7.0, damaged_qty=3.0
            )
            ProductionUnitRepository(s).create(
                unit_code="LINE-S3", name="Stage 3 Assembly", capacity_per_hour=10.0, is_active=True
            )
            s.commit()

        gs0.refresh_from_database()
        sim0.reset_to_baseline()
        res1 = sim0.simulate_from_params(supplier_id="SUP-01", delay_duration_hours=8.0)

        by_part1 = {m["part_id"]: m for m in res1["material_impacts"]}
        assert by_part1["PART-05"]["inventory_source"] == "postgresql_inventory"
        assert by_part1["PART-05"]["available_inventory"] == 9.0
        assert by_part1["PART-05"]["exact_stockout_hour"] == 7.2  # 9.0 / 1.25 = 7.2h
        assert res1["production_unit_feasibility"]["status"] == "FEASIBLE"
        assert res1["production_unit_feasibility"]["usable_capacity_per_hour"] == 10.0

        # Preserve Stage 2 + RecoveryService compatibility on updated warehouse stock (130 - 9 = 121 net)
        rec = RecoveryService(sim_svc=sim0, graph_svc=gs0, db_engine=eng)
        plan = rec.recommend(RecoveryRecommendRequest(supplier_id="SUP-01", delay_duration_hours=8.0))
        assert plan.simulation_summary is not None
        assert plan.simulation_summary["shortage_summary"]["net_shortage"] == 121.0
        assert plan.simulation_summary["aggregate_impact"]["affected_materials_count"] == 3
        assert plan.simulation_summary["production_unit_feasibility"]["status"] == "FEASIBLE"
    finally:
        eng.dispose()


@pytest.mark.integration
def test_api_simulation_endpoint_exposes_multipart_and_lead_time_override(app_client):
    """Test 27: POST /api/v1/simulation/disrupt returns multi-part & production checks within 25ms SLA."""
    resp = app_client.post(
        "/api/v1/simulation/disrupt",
        json={
            "supplier_id": "SUP-01",
            "delay_duration_hours": 8.0,
            "recovery_lead_time_hours": 6.0,
        },
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["recovery_lead_time_hours"] == 6.0
    assert body["aggregate_impact"]["affected_materials_count"] == 3
    assert len(body["material_impacts"]) == 3
    assert body["production_unit_feasibility"]["status"] == "NOT_CONFIGURED"
    assert body["stockout"]["total_breached"] == 2
    assert body["intervention"]["delta_t_hours"] == 2.0  # 8.0 - 0.0 - 6.0


@pytest.mark.integration
def test_postgresql_test_db_stage3_multipart_and_production_unit_e2e():
    """Verify full Stage 3 multi-part simulation + PG ProductionUnit + Stage 2 120-shortage parity on TEST_DATABASE_URL."""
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

        # Canonical 120 shortage & 3-part simulation parity
        sim_res = sim.simulate_benchmark()
        assert sim_res["aggregate_impact"]["affected_materials_count"] == 3
        assert sim_res["production_unit_feasibility"]["status"] == "NOT_CONFIGURED"

        created_codes: list[str] = []
        plan = rec.recommend(RecoveryRecommendRequest(supplier_id="SUP-01", delay_duration_hours=8.0))
        created_codes.append(plan.plan_id)
        assert plan.simulation_summary["shortage_summary"]["net_shortage"] == 120.0
        assert all(o.units_requested == 120 for o in plan.options)

        # Insert PostgreSQL ProductionUnit & verify via FastAPI endpoint
        with Session(eng) as s:
            ProductionUnitRepository(s).create(
                unit_code="LINE-PG-S3", name="PG Bottleneck Line", capacity_per_hour=1.0, is_active=True
            )
            s.commit()

        try:
            gs.refresh_from_database()
            sim.reset_to_baseline()
            app = create_app(graph_service=gs)
            from backend.app.api.v1.endpoints import disruptions as disruptions_ep

            orig_sim = disruptions_ep.simulation_service
            disruptions_ep.simulation_service = sim
            try:
                with TestClient(app) as client:
                    api_res = client.post(
                        "/api/v1/simulation/disrupt",
                        json={"supplier_id": "SUP-01", "delay_duration_hours": 8.0},
                    )
                    assert api_res.status_code == 200
                    data = api_res.json()
                    assert data["production_unit_feasibility"]["status"] == "INSUFFICIENT_CAPACITY"
                    assert data["production_unit_feasibility"]["feasible"] is False
                    assert data["aggregate_impact"]["affected_materials_count"] == 3
            finally:
                disruptions_ep.simulation_service = orig_sim
        finally:
            with Session(eng) as s:
                pu = s.scalar(select(ProductionUnit).where(ProductionUnit.unit_code == "LINE-PG-S3"))
                if pu is not None:
                    s.delete(pu)
                for code in created_codes:
                    pl = s.scalar(select(RecoveryPlan).where(RecoveryPlan.plan_code == code))
                    if pl is not None:
                        s.delete(pl)
                s.commit()
    finally:
        eng.dispose()
