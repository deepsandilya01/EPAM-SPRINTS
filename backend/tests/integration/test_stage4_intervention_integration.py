"""Stage 4 Integration Tests: API current_hour propagation, provenance fix, and DB/PostgreSQL E2E."""

from __future__ import annotations

import pathlib

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from alembic import command
from backend.app.core.config import get_test_database_url
from backend.app.data.loader import load_scenario_dataset
from backend.app.database.connection import build_engine, verify_database_connection
from backend.app.database.models import Material, ProductionUnit, RecoveryPlan
from backend.app.database.repositories import (
    InventoryRepository,
    ProductionUnitRepository,
    WarehouseRepository,
)
from backend.app.database.seeds import run_scenario_seed
from backend.app.domain.graph.builder import build_graph
from backend.app.domain.simulation.engine import run_disruption_simulation
from backend.app.domain.simulation.events import create_disruption_event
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
def test_api_propagates_current_hour_and_rejects_negative(app_client):
    """Test 5: FastAPI POST /api/v1/simulation/disrupt forwards current_hour and rejects < 0."""
    bad = app_client.post(
        "/api/v1/simulation/disrupt",
        json={"supplier_id": "SUP-01", "delay_duration_hours": 8.0, "current_hour": -1.0},
    )
    assert bad.status_code == 422

    ok = app_client.post(
        "/api/v1/simulation/disrupt",
        json={
            "supplier_id": "SUP-01",
            "delay_duration_hours": 8.0,
            "current_hour": 2.0,
            "production_duration_hours": 2.0,
        },
    )
    assert ok.status_code == 200
    body = ok.get_json()
    assert body["current_hour"] == 2.0
    assert body["intervention"]["current_hour"] == 2.0
    assert body["intervention"]["delta_t_hours"] == 1.0  # 8.0 - 2.0 - 5.0
    assert body["intervention_summary"]["current_hour"] == 2.0
    ord01 = next(o for o in body["order_intervention_windows"] if o["order_id"] == "ORD-01")
    # 10.0 - (4.0 + 2.0) = 4.0 latest; 4.0 - 2.0 = 2.0 remaining -> AT_RISK
    assert ord01["latest_intervention_hour"] == 4.0
    assert ord01["remaining_intervention_window_hours"] == 2.0
    assert ord01["feasibility_status"] == "AT_RISK"


@pytest.mark.integration
def test_inventory_source_provenance_distinct_across_db_warehouse_db_material_fixture_and_missing(tmp_path):
    """Tests 25-28: Distinct provenance labels for DB warehouse, DB Material fallback, scenario fixture, and missing."""
    eng = _migrated_sqlite(tmp_path / "stage4_prov.sqlite")
    try:
        run_scenario_seed(engine=eng)

        # 1. PostgreSQL / SQLite DB without warehouse inventory -> postgresql_material_fallback
        gs_db = GraphService(engine=eng)
        sim_db = SimulationService(graph_service=gs_db)
        res_mat = sim_db.simulate_benchmark()
        by_part_db = {m["part_id"]: m for m in res_mat["material_impacts"]}
        assert by_part_db["PART-05"]["inventory_source"] == "postgresql_material_fallback"
        assert by_part_db["PART-01"]["inventory_source"] == "postgresql_material_fallback"

        # 2. DB with active warehouse inventory -> postgresql_inventory (for stocked warehouse item)
        with Session(eng) as s:
            mat = s.scalar(select(Material).where(Material.material_code == "PART-05"))
            wh = WarehouseRepository(s).create(warehouse_code="WH-PROV", name="Provenance WH", is_active=True)
            InventoryRepository(s).upsert_balance(
                warehouse_id=wh.id, material_id=mat.id, physical_qty=12.0, reserved_qty=2.0, damaged_qty=0.0
            )
            s.commit()

        gs_db.refresh_from_database()
        sim_db.reset_to_baseline()
        res_wh = sim_db.simulate_benchmark()
        by_part_wh = {m["part_id"]: m for m in res_wh["material_impacts"]}
        assert by_part_wh["PART-05"]["inventory_source"] == "postgresql_inventory"
        assert by_part_wh["PART-01"]["inventory_source"] == "postgresql_material_fallback"

        # 3. JSON Fixture mode -> scenario_fixture
        scenario_fx = load_scenario_dataset()
        res_fx = run_disruption_simulation(
            create_disruption_event("SUP-01", delay_duration_hours=8.0),
            build_graph(scenario_fx),
            scenario_fx,
        )
        assert res_fx["material_impacts"][0]["inventory_source"] == "scenario_fixture"

        # 4. Missing inventory metadata -> inventory_source == "none", status == "MISSING_INVENTORY"
        scenario_missing = load_scenario_dataset()
        for p in scenario_missing["nodes"]["parts"]:
            if p["part_id"] == "PART-05":
                p.pop("initial_stock_units", None)
                p.pop("stock_on_hand", None)
        res_missing = run_disruption_simulation(
            create_disruption_event("SUP-01", delay_duration_hours=8.0),
            build_graph(scenario_missing),
            scenario_missing,
        )
        p5_miss = next(m for m in res_missing["material_impacts"] if m["part_id"] == "PART-05")
        assert p5_miss["inventory_source"] == "none"
        assert p5_miss["status"] == "MISSING_INVENTORY"
    finally:
        eng.dispose()


@pytest.mark.integration
def test_recovery_service_preserves_120_shortage_and_receives_stage4_intervention_windows(tmp_path):
    """Tests 29-33: RecoveryService receives current_hour, Stage 4 windows, and retains 120 PART-05 shortage."""
    eng = _migrated_sqlite(tmp_path / "stage4_rec.sqlite")
    try:
        run_scenario_seed(engine=eng)
        with Session(eng) as s:
            ProductionUnitRepository(s).create(
                unit_code="LINE-REC4", name="Stage 4 Assembly", capacity_per_hour=20.0, is_active=True
            )
            s.commit()

        gs = GraphService(engine=eng)
        sim = SimulationService(graph_service=gs)
        rec = RecoveryService(sim_svc=sim, graph_svc=gs, db_engine=eng)

        plan = rec.recommend(
            RecoveryRecommendRequest(supplier_id="SUP-01", delay_duration_hours=8.0, current_hour=1.0)
        )
        assert plan.status.value == "SUCCESS"
        assert plan.simulation_summary is not None
        assert plan.simulation_summary["current_hour"] == 1.0
        assert plan.simulation_summary["shortage_summary"]["net_shortage"] == 120.0
        assert all(opt.units_requested == 120 for opt in plan.options)
        assert plan.simulation_summary["intervention_summary"]["current_hour"] == 1.0
        assert len(plan.simulation_summary["material_intervention_windows"]) == 3
        ord01 = next(
            o for o in plan.simulation_summary["order_intervention_windows"] if o["order_id"] == "ORD-01"
        )
        # ORD-01 qty 40 / 20 = 2.0h prod + 4.0h SUP-03 express = 6.0h -> latest=4.0 -> remaining=4.0-1.0=3.0 (FEASIBLE)
        assert ord01["production_duration_hours"] == 2.0
        assert ord01["latest_intervention_hour"] == 4.0
        assert ord01["remaining_intervention_window_hours"] == 3.0
        assert ord01["feasibility_status"] == "FEASIBLE"
    finally:
        eng.dispose()


@pytest.mark.integration
def test_postgresql_test_db_stage4_end_to_end():
    """Verify Stage 4 intervention windows, current_hour, and DB provenance on isolated PostgreSQL TEST_DATABASE_URL."""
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
        with Session(eng) as s:
            ProductionUnitRepository(s).create(
                unit_code="LINE-PG-S4", name="PG Stage 4 Line", capacity_per_hour=20.0, is_active=True
            )
            s.commit()

        gs = GraphService(engine=eng)
        sim = SimulationService(graph_service=gs)
        app = create_app(graph_service=gs)
        from backend.app.api.v1.endpoints import disruptions as disruptions_ep

        orig_sim = disruptions_ep.simulation_service
        disruptions_ep.simulation_service = sim
        try:
            with TestClient(app) as client:
                r = client.post(
                    "/api/v1/simulation/disrupt",
                    json={"supplier_id": "SUP-01", "delay_duration_hours": 8.0, "current_hour": 3.0},
                )
                assert r.status_code == 200
                data = r.json()
                assert data["current_hour"] == 3.0
                ord01 = next(o for o in data["order_intervention_windows"] if o["order_id"] == "ORD-01")
                # latest=4.0, current=3.0 -> remaining=1.0 -> AT_RISK
                assert ord01["remaining_intervention_window_hours"] == 1.0
                assert ord01["feasibility_status"] == "AT_RISK"
                assert data["intervention_summary"]["earliest_intervention_deadline_hour"] == 4.0
        finally:
            disruptions_ep.simulation_service = orig_sim
            with Session(eng) as s:
                pu = s.scalar(select(ProductionUnit).where(ProductionUnit.unit_code == "LINE-PG-S4"))
                if pu is not None:
                    s.delete(pu)
                # Ensure no leftover recovery plans
                for pl in s.scalars(select(RecoveryPlan)).all():
                    s.delete(pl)
                s.commit()
    finally:
        eng.dispose()
