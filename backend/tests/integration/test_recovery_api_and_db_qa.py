"""Sprint 4 QA integration & regression tests for Recovery API, CSV->Recovery sync, and DB restart."""

from __future__ import annotations

import pathlib

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from alembic import command
from backend.app.database.models import Material
from backend.app.database.seeds import run_scenario_seed
from backend.app.schemas.recovery import RecoveryRecommendRequest
from backend.app.services.graph_service import GraphService
from backend.app.services.import_service import import_service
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


@pytest.fixture(autouse=True)
def _reset_import_store():
    import_service.reset_committed_store()
    yield
    import_service.reset_committed_store()


@pytest.mark.integration
def test_recovery_get_and_compare_unknown_plan_returns_404(app_client):
    """GET /api/v1/recovery/{plan_id} and /compare return 404 for unknown plan IDs."""
    r_plan = app_client.get("/api/v1/recovery/NONEXISTENT-PLAN-999")
    r_cmp = app_client.get("/api/v1/recovery/NONEXISTENT-PLAN-999/compare")
    assert r_plan.status_code == 404
    assert r_cmp.status_code == 404


@pytest.mark.integration
def test_recovery_recommend_invalid_supplier_and_bounds_return_422(app_client):
    """POST /api/v1/recovery/recommend validates supplier existence and numeric schema bounds."""
    assert (
        app_client.post(
            "/api/v1/recovery/recommend",
            json={"supplier_id": "SUP-UNKNOWN", "delay_duration_hours": 8.0},
        ).status_code
        == 422
    )
    assert (
        app_client.post(
            "/api/v1/recovery/recommend",
            json={"supplier_id": "SUP-01", "delay_duration_hours": 0.0},
        ).status_code
        == 422
    )
    assert (
        app_client.post(
            "/api/v1/recovery/recommend",
            json={"supplier_id": "SUP-01", "top_k": 0},
        ).status_code
        == 422
    )


@pytest.mark.integration
def test_recovery_picks_up_newly_imported_alternate_supplier_live(app_client):
    """Uploading an alternate supplier CSV refreshes the graph and makes recovery feasible."""
    sup_csv = (
        b"supplier_id,name,location,recovery_lead_time_hours\n"
        b"SUP-FAST,Express Backup,Mumbai,2.5\n"
    )
    up = app_client.post(
        "/api/v1/import/upload",
        files={"file": ("suppliers.csv", sup_csv, "text/csv")},
    )
    assert up.status_code == 201
    imp_id = up.get_json()["import_id"]
    assert app_client.post("/api/v1/import/validate", json={"import_id": imp_id}).get_json()["can_execute"] is True
    assert app_client.post(f"/api/v1/import/{imp_id}/execute", json={"mode": "UPDATE"}).status_code == 200

    supplies_csv = (
        b"supplier_id,part_id,lead_time_hours,unit_cost,capacity_units\n"
        b"SUP-FAST,PART-05,3.0,19.0,200\n"
    )
    up2 = app_client.post(
        "/api/v1/import/upload",
        files={"file": ("supplies.csv", supplies_csv, "text/csv")},
    )
    assert up2.status_code == 201
    imp_id2 = up2.get_json()["import_id"]
    assert app_client.post("/api/v1/import/validate", json={"import_id": imp_id2}).get_json()["can_execute"] is True
    assert app_client.post(f"/api/v1/import/{imp_id2}/execute", json={"mode": "UPDATE"}).status_code == 200

    try:
        rec = app_client.post(
            "/api/v1/recovery/recommend",
            json={"supplier_id": "SUP-01", "delay_duration_hours": 8.0, "part_id": "PART-05"},
        )
        assert rec.status_code == 200
        body = rec.get_json()
        assert body["status"] == "SUCCESS"
        assert any(opt["supplier_id"] == "SUP-FAST" for opt in body["options"])
    finally:
        app_client.post("/api/v1/reset")


@pytest.mark.integration
def test_recovery_compare_endpoint_persists_across_service_restart(tmp_path):
    """Compare endpoint retrieves persisted DB plan trade-offs after in-memory cache is cleared."""
    eng = _migrated_sqlite(tmp_path / "rec_compare_restart.sqlite")
    try:
        run_scenario_seed(engine=eng)
        gs = GraphService(engine=eng)
        sim = SimulationService(graph_service=gs)
        rec1 = RecoveryService(sim_svc=sim, graph_svc=gs, db_engine=eng)
        created = rec1.recommend(
            RecoveryRecommendRequest(supplier_id="SUP-01", delay_duration_hours=8.0, current_hour=1.0)
        )
        assert created.status.value == "SUCCESS"

        # Fresh RecoveryService with empty in-memory _plans cache
        rec2 = RecoveryService(sim_svc=sim, graph_svc=gs, db_engine=eng)
        compared = rec2.compare_plan(created.plan_id)
        assert compared is not None
        assert compared.plan_id == created.plan_id
        assert compared.recommended_option_id == created.recommended_option_id
        assert compared.cost_range["min"] <= compared.cost_range["max"]
        assert compared.arrival_range_hours["min"] <= compared.arrival_range_hours["max"]
    finally:
        eng.dispose()


@pytest.mark.integration
def test_recovery_stale_inventory_recheck_handles_depleted_stock(tmp_path):
    """Re-running recovery after inventory depletion recalculates shortage without stale cache."""
    eng = _migrated_sqlite(tmp_path / "rec_stale_inv.sqlite")
    try:
        run_scenario_seed(engine=eng)
        gs = GraphService(engine=eng)
        sim = SimulationService(graph_service=gs)
        rec = RecoveryService(sim_svc=sim, graph_svc=gs, db_engine=eng)

        first = rec.recommend(
            RecoveryRecommendRequest(supplier_id="SUP-01", delay_duration_hours=8.0, current_hour=1.0)
        )
        assert first.simulation_summary["shortage_summary"]["net_shortage"] == 120.0

        # Reduce PART-05 initial_stock_units from 80 to 0 in DB
        with Session(eng) as s:
            mat = s.scalar(select(Material).where(Material.material_code == "PART-05"))
            assert mat is not None
            mat.initial_stock_units = 0
            mat.stock_on_hand = 0
            s.commit()

        second = rec.recommend(
            RecoveryRecommendRequest(supplier_id="SUP-01", delay_duration_hours=8.0, current_hour=1.0)
        )
        assert second.simulation_summary["shortage_summary"]["available_inventory"] == 0.0
        assert (
            second.simulation_summary["shortage_summary"]["net_shortage"]
            > first.simulation_summary["shortage_summary"]["net_shortage"]
        )
    finally:
        eng.dispose()


@pytest.mark.integration
def test_regression_sprint2_sup01_8hr_benchmark_intact_after_recovery(app_client):
    """Regression: running recovery never alters graph topology or breaks Sprint 2 SUP-01 8h oracle."""
    rec = app_client.post(
        "/api/v1/recovery/recommend",
        json={"supplier_id": "SUP-01", "delay_duration_hours": 8.0},
    )
    assert rec.status_code == 200

    bench = app_client.get("/api/v1/simulation/benchmark")
    assert bench.status_code == 200
    b = bench.get_json()
    assert b["stockout"]["part_id"] == "PART-05"
    assert b["stockout"]["stockout_hour"] == 8.0
    breached_ids = [
        o["order_id"] if isinstance(o, dict) else o
        for o in b["stockout"]["breached_orders"]
    ]
    assert sorted(breached_ids) == ["ORD-01", "ORD-02"]
    assert b["intervention"]["delta_t_hours"] == 3.0
    assert b["intervention"]["status"] == "FEASIBLE"
    assert b["execution_time_ms"] < 25.0


@pytest.mark.integration
def test_regression_no_fabrication_when_all_alternates_exceed_stockout(app_client):
    """Regression: when every alternate arrives after stockout_hour, return NO_FEASIBLE_SOLUTION."""
    rec = app_client.post(
        "/api/v1/recovery/recommend",
        json={
            "disruption_id": "REG-NO-FAB",
            "part_id": "PART-05",
            "current_supplier_id": "SUP-01",
            "current_hour": 0.0,
            "stockout_hour": 2.0,
            "affected_orders": [
                {"order_id": "ORD-01", "required_quantity": 20, "deadline_hours": 10.0, "priority": 5}
            ],
            "supplier_options": [
                {
                    "supplier_id": "SUP-SLOW",
                    "available_quantity": 100,
                    "capacity_units": 100,
                    "lead_time_hours": 8.0,
                    "unit_cost": 15.0,
                    "express_available": False,
                }
            ],
        },
    )
    assert rec.status_code == 200
    body = rec.get_json()
    assert body["status"] == "NO_FEASIBLE_SOLUTION"
    assert body["options"] == []
    assert body["recommended_option_id"] is None
    assert len(body["rejected_candidates"]) == 1
    assert "ARRIVAL_AFTER_STOCKOUT" in body["rejected_candidates"][0]["reason_codes"]


@pytest.mark.integration
def test_regression_recovery_v1_and_legacy_response_contract_parity(app_client):
    """Regression: /api/v1/recovery/recommend and /api/recovery/recommend return identical schemas."""
    payload = {"supplier_id": "SUP-01", "delay_duration_hours": 8.0}
    r_v1 = app_client.post("/api/v1/recovery/recommend", json=payload)
    r_legacy = app_client.post("/api/recovery/recommend", json=payload)
    assert r_v1.status_code == 200 and r_legacy.status_code == 200
    v1_json = r_v1.get_json()
    leg_json = r_legacy.get_json()
    assert set(v1_json.keys()) == set(leg_json.keys())
    assert v1_json["status"] == leg_json["status"]
    assert v1_json["recommended_option_id"] == leg_json["recommended_option_id"]
