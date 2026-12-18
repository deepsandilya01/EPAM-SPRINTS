"""Phase 3 Workstream B tests: RecoveryService PostgreSQL persistence & candidate sourcing."""

from __future__ import annotations

import pathlib

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session

from alembic import command
from backend.app.data import loader
from backend.app.database import DatabaseConfigError
from backend.app.database.models import (
    Material,
    RecoveryPlan,
    RecoveryPlanOption,
    Supplier,
    SupplierMaterial,
)
from backend.app.database.models import (
    RecoveryOption as ORMRecoveryOption,
)
from backend.app.database.repositories import RecoveryPlanRepository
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


def test_recovery_plan_persists_and_survives_service_reinitialization(tmp_path, monkeypatch):
    """RecoveryService persists plans + options in DB and restores them on a fresh instance."""
    eng = _migrated_sqlite(tmp_path / "ws_b_persist.sqlite")
    try:
        run_scenario_seed(engine=eng)
        gs = GraphService(engine=eng)
        sim = SimulationService(graph_service=gs)
        rec1 = RecoveryService(sim_svc=sim, graph_svc=gs, db_engine=eng)

        monkeypatch.setattr(
            loader,
            "load_scenario_dataset",
            lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("Recovery must not read JSON")),
        )

        # Shortcut request resolves orders, SUP-02/SUP-03 recovery_options, and express freight from DB
        req = RecoveryRecommendRequest(
            supplier_id="SUP-01",
            delay_duration_hours=8.0,
            cost_weight=0.5,
            delay_weight=0.5,
        )
        plan = rec1.recommend(req)
        assert plan.status.value == "SUCCESS"
        assert plan.total_feasible_options >= 2
        assert any(o.supplier_id == "SUP-03" for o in plan.options)
        assert any(o.transport_mode == "EXPRESS" for o in plan.options)

        # Confirm SUP-03 remains represented as a recovery option without fabricating a Supplier row
        with Session(eng) as s:
            sup03 = s.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-03"))
            assert sup03 is None
            stored_plan = RecoveryPlanRepository(s).get_by_plan_code(plan.plan_id)
            assert stored_plan is not None
            assert len(stored_plan.options) == len(plan.options) + len(plan.rejected_candidates)

        # Fresh RecoveryService instance with zero in-memory cache must load persisted plan + compare
        rec2 = RecoveryService(sim_svc=sim, graph_svc=gs, db_engine=eng)
        fetched = rec2.get_plan(plan.plan_id)
        assert fetched is not None
        assert fetched.plan_id == plan.plan_id
        assert fetched.recommended_option_id == plan.recommended_option_id
        assert [o.option_id for o in fetched.options] == [o.option_id for o in plan.options]

        compared = rec2.compare_plan(plan.plan_id)
        assert compared is not None
        assert compared.plan_id == plan.plan_id
        assert compared.cost_range["min"] == min(o.total_cost for o in plan.options)
        assert compared.cost_range["max"] == max(o.total_cost for o in plan.options)
    finally:
        eng.dispose()


def test_recovery_persists_rejected_and_insufficient_data_without_fabrication(tmp_path):
    """Feasible + rejected options persist in deterministic order; missing SM metrics are not fabricated."""
    eng = _migrated_sqlite(tmp_path / "ws_b_rejected.sqlite")
    try:
        run_scenario_seed(engine=eng)
        # Add an incomplete alternate SupplierMaterial link (missing unit_cost / lead_time / capacity)
        # plus deactivate existing PART-05 recovery_options so we verify missing fields are never fabricated.
        with Session(eng) as s:
            mat = s.scalar(select(Material).where(Material.material_code == "PART-05"))
            assert mat is not None
            for ro in s.scalars(select(ORMRecoveryOption).where(ORMRecoveryOption.material_id == mat.id)).all():
                ro.is_active = False
            inc_sup = Supplier(supplier_code="SUP-INC", name="Incomplete Vendor", label="SUP-INC")
            s.add(inc_sup)
            s.flush()
            s.add(
                SupplierMaterial(
                    supplier_id=inc_sup.id,
                    material_id=mat.id,
                    lead_time_hours=None,
                    unit_cost=None,
                    capacity_units=None,
                )
            )
            s.commit()

        gs = GraphService(engine=eng)
        sim = SimulationService(graph_service=gs)
        rec = RecoveryService(sim_svc=sim, graph_svc=gs, db_engine=eng)

        insuff_plan = rec.recommend(
            RecoveryRecommendRequest(supplier_id="SUP-01", delay_duration_hours=8.0)
        )
        assert insuff_plan.status.value == "INSUFFICIENT_DATA"
        assert insuff_plan.options == []

        # Now verify rejected candidates persist and survive reinitialization
        rej_req = RecoveryRecommendRequest(
            disruption_id="EVT-REJ-DB",
            part_id="PART-05",
            current_supplier_id="SUP-01",
            current_hour=0.0,
            stockout_hour=8.0,
            affected_orders=[
                {"order_id": "ORD-01", "required_quantity": 20, "deadline_hours": 10.0, "priority": 5}
            ],
            supplier_options=[
                {
                    "supplier_id": "SUP-02",
                    "available_quantity": 0,
                    "capacity_units": 0,
                    "lead_time_hours": 4.0,
                    "unit_cost": 12.0,
                },
                {
                    "supplier_id": "SUP-03",
                    "available_quantity": 30,
                    "capacity_units": 30,
                    "lead_time_hours": 3.0,
                    "unit_cost": 14.0,
                },
            ],
        )
        rej_plan = rec.recommend(rej_req)
        assert rej_plan.status.value == "SUCCESS"
        assert len(rej_plan.rejected_candidates) >= 1

        rec_reloaded = RecoveryService(sim_svc=sim, graph_svc=gs, db_engine=eng)
        fetched = rec_reloaded.get_plan(rej_plan.plan_id)
        assert fetched is not None
        assert len(fetched.rejected_candidates) == len(rej_plan.rejected_candidates)
        assert fetched.rejected_candidates[0].supplier_id == rej_plan.rejected_candidates[0].supplier_id
        assert fetched.rejected_candidates[0].reason_codes == rej_plan.rejected_candidates[0].reason_codes
    finally:
        eng.dispose()


def test_recovery_persistence_failure_rolls_back_and_raises(tmp_path, monkeypatch):
    """A database failure during plan persistence rolls back atomically and does not silently fall back."""
    eng = _migrated_sqlite(tmp_path / "ws_b_rollback.sqlite")
    try:
        run_scenario_seed(engine=eng)
        gs = GraphService(engine=eng)
        sim = SimulationService(graph_service=gs)
        rec = RecoveryService(sim_svc=sim, graph_svc=gs, db_engine=eng)

        orig_flush = Session.flush

        def _fail_on_option_flush(self_session, *args, **kwargs):
            if any(isinstance(obj, RecoveryPlanOption) for obj in self_session.new):
                raise RuntimeError("Simulated RecoveryPlanOption persistence failure")
            return orig_flush(self_session, *args, **kwargs)

        monkeypatch.setattr(Session, "flush", _fail_on_option_flush)

        with pytest.raises(RuntimeError, match="Simulated RecoveryPlanOption persistence failure"):
            rec.recommend(RecoveryRecommendRequest(supplier_id="SUP-01", delay_duration_hours=8.0))

        with Session(eng) as s:
            assert s.scalar(select(func.count()).select_from(RecoveryPlan)) == 0
            assert s.scalar(select(func.count()).select_from(RecoveryPlanOption)) == 0
    finally:
        eng.dispose()


def test_recovery_raises_db_config_error_in_db_mode_without_url(monkeypatch):
    """In non-fixture DB mode without DATABASE_URL, RecoveryService must fail explicitly."""
    monkeypatch.setenv("DATABASE_URL", "")
    gs = GraphService(use_database=True, lazy_init=True)
    rec = RecoveryService(graph_svc=gs)
    with pytest.raises(DatabaseConfigError):
        rec.get_plan("REC-MISSING")
