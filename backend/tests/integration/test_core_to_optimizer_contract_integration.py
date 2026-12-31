"""Stage 5 Integration Tests: Core Recovery Engine -> OR-Tools Optimizer & Persistence Contracts."""

from __future__ import annotations

import pathlib

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from alembic import command
from backend.app.database.repositories import ProductionUnitRepository
from backend.app.database.seeds import run_scenario_seed
from backend.app.models.recovery import RecoveryOrder, RecoveryRequest, SupplierOption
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
def test_core_engine_propagates_full_context_and_warnings_to_optimizer_and_persistence(
    tmp_path, monkeypatch
):
    """Verify Core Recovery Engine populates all Stage 2-4 constraints on RecoveryRequest and persists them."""
    eng = _migrated_sqlite(tmp_path / "stage5_contract.sqlite")
    try:
        run_scenario_seed(engine=eng)
        gs = GraphService(engine=eng)
        sim = SimulationService(graph_service=gs)
        rec = RecoveryService(sim_svc=sim, graph_svc=gs, db_engine=eng)

        captured_requests: list[RecoveryRequest] = []
        from backend.app.domain.recovery.engine import RecoveryEngine

        orig_generate = RecoveryEngine.generate_options

        def _spy_generate(self_eng, req: RecoveryRequest):
            captured_requests.append(req)
            return orig_generate(self_eng, req)

        monkeypatch.setattr(RecoveryEngine, "generate_options", _spy_generate)

        plan = rec.recommend(
            RecoveryRecommendRequest(
                supplier_id="SUP-01",
                delay_duration_hours=8.0,
                current_hour=1.5,
                cost_weight=0.5,
                delay_weight=0.5,
            )
        )
        assert len(captured_requests) == 1
        req = captured_requests[0]

        # Optimizer receives accurate 120 net harnesses (ORD-01=70, ORD-02=50)
        assert [(o.order_id, o.required_quantity) for o in req.affected_orders] == [
            ("ORD-01", 70),
            ("ORD-02", 50),
        ]
        assert req.current_hour == 1.5
        assert req.stockout_hour == 8.0
        assert req.shortage_summary is not None
        assert req.shortage_summary["net_shortage"] == 120.0
        assert len(req.material_impacts or []) == 3
        assert len(req.material_intervention_windows or []) == 3
        assert len(req.order_intervention_windows or []) >= 2
        assert req.intervention_summary is not None
        # Canonical empty production_units must be surfaced explicitly as warnings, never hidden feasibility
        assert "PRODUCTION_UNIT:NOT_CONFIGURED" in req.missing_data_warnings
        assert "INTERVENTION:PART-05:INSUFFICIENT_PRODUCTION_DATA" in req.missing_data_warnings

        # Verify persistence round-trip retains full structured context after service restart
        rec_reloaded = RecoveryService(sim_svc=sim, graph_svc=gs, db_engine=eng)
        fetched = rec_reloaded.get_plan(plan.plan_id)
        assert fetched is not None
        assert fetched.simulation_summary is not None
        assert fetched.simulation_summary["shortage_summary"]["net_shortage"] == 120.0
        assert fetched.simulation_summary["production_unit_feasibility"]["status"] == "NOT_CONFIGURED"
        assert "PRODUCTION_UNIT:NOT_CONFIGURED" in fetched.simulation_summary["missing_data_warnings"]
    finally:
        eng.dispose()


@pytest.mark.integration
def test_optimizer_weights_and_hard_boundaries_on_stage2_120_shortage(tmp_path):
    """Verify Cost vs Speed weights, ARRIVAL_AFTER_STOCKOUT rejection, and single-supplier split-supply boundary."""
    eng = _migrated_sqlite(tmp_path / "stage5_weights.sqlite")
    try:
        run_scenario_seed(engine=eng)
        with Session(eng) as s:
            ProductionUnitRepository(s).create(
                unit_code="LINE-S5", name="Stage 5 Line", capacity_per_hour=20.0, is_active=True
            )
            s.commit()

        gs = GraphService(engine=eng)
        sim = SimulationService(graph_service=gs)
        rec = RecoveryService(sim_svc=sim, graph_svc=gs, db_engine=eng)

        cost_plan = rec.recommend(
            RecoveryRecommendRequest(supplier_id="SUP-01", delay_duration_hours=8.0, cost_weight=1.0, delay_weight=0.0)
        )
        speed_plan = rec.recommend(
            RecoveryRecommendRequest(supplier_id="SUP-01", delay_duration_hours=8.0, cost_weight=0.0, delay_weight=1.0)
        )

        # Cost preference selects SUP-03-STANDARD (120 * 16.5 = $1,980, 6.5h <= 8.0 stockout)
        assert cost_plan.recommended_option_id == "SUP-03-STANDARD"
        # Speed preference selects SUP-03-EXPRESS (4.0h fastest <= 8.0 stockout)
        assert speed_plan.recommended_option_id == "SUP-03-EXPRESS"
        # SUP-02-STANDARD (10.0h > 8.0h stockout) must be rejected cleanly
        assert any(
            r.supplier_id == "SUP-02"
            and r.transport_mode == "STANDARD"
            and "ARRIVAL_AFTER_STOCKOUT" in r.reason_codes
            for r in cost_plan.rejected_candidates
        )
        assert "PRODUCTION_UNIT:NOT_CONFIGURED" not in (
            cost_plan.simulation_summary.get("missing_data_warnings") or []
        )

        # Documented Mishti Sprint-4 split-sourcing boundary check:
        # With two partial suppliers (80 + 60 = 140) for 120 units (ORD-01=70, ORD-02=50),
        # Sprint 3 optimizer evaluates each single supplier independently as FEASIBLE_PARTIAL (split CP-SAT pending Mishti).
        split_plan = rec.recommend(
            RecoveryRecommendRequest(
                disruption_id="EVT-SPLIT-CHECK",
                part_id="PART-05",
                current_supplier_id="SUP-01",
                current_hour=0.0,
                stockout_hour=8.0,
                affected_orders=[
                    RecoveryOrder(order_id="ORD-01", required_quantity=70, deadline_hours=10.0, priority=5),
                    RecoveryOrder(order_id="ORD-02", required_quantity=50, deadline_hours=12.0, priority=4),
                ],
                supplier_options=[
                    SupplierOption(supplier_id="SUP-A", available_quantity=80, capacity_units=80, lead_time_hours=4.0, unit_cost=15.0),
                    SupplierOption(supplier_id="SUP-B", available_quantity=60, capacity_units=60, lead_time_hours=4.0, unit_cost=16.0),
                ],
            )
        )
        assert split_plan.status.value == "SUCCESS"
        assert all(opt.status == "FEASIBLE_PARTIAL" for opt in split_plan.options)
        assert split_plan.options[0].units_requested == 120
    finally:
        eng.dispose()
