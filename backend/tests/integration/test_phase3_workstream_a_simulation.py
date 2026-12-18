"""Phase 3 Workstream A tests: Simulation service & events without JSON fallback + what-if DB isolation."""

from __future__ import annotations

import pathlib

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session

from alembic import command
from backend.app.data import loader
from backend.app.database import DatabaseConfigError
from backend.app.database.models import Material, Order, Supplier, SupplierMaterial
from backend.app.database.seeds import run_scenario_seed
from backend.app.domain.simulation.events import _load_valid_supplier_ids, create_disruption_event
from backend.app.services.graph_service import GraphService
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


def test_simulation_benchmark_and_disrupt_use_db_graph_without_json(tmp_path, monkeypatch):
    """simulate_benchmark and simulate_from_params use DB suppliers with zero disk JSON reads."""
    eng = _migrated_sqlite(tmp_path / "ws_a_sim.sqlite")
    try:
        run_scenario_seed(engine=eng)
        gs = GraphService(engine=eng)
        sim = SimulationService(graph_service=gs)

        monkeypatch.setattr(
            loader,
            "load_scenario_dataset",
            lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("Simulation must not read JSON")),
        )

        # Canonical 8-hour benchmark
        bench = sim.simulate_benchmark()
        assert bench["stockout"]["part_id"] == "PART-05"
        assert bench["stockout"]["stockout_hour"] == 8.0
        assert {b["order_id"] for b in bench["stockout"]["breached_orders"]} == {"ORD-01", "ORD-02"}
        assert bench["intervention"]["delta_t_hours"] == 3.0
        assert bench["intervention"]["status"] == "FEASIBLE"

        # Invalid supplier ID raises ValueError cleanly without calling JSON loader
        with pytest.raises(ValueError, match="Unknown supplier ID"):
            sim.simulate_from_params(supplier_id="SUP-DOES-NOT-EXIST", delay_duration_hours=8.0)

        # Custom DB supplier works after DB refresh
        with Session(eng) as s:
            s.add(Supplier(supplier_code="SUP-NEW", name="New Vendor", label="SUP-NEW"))
            s.commit()
        gs.refresh_from_database()
        sim.reset_to_baseline()
        res_new = sim.simulate_from_params(supplier_id="SUP-NEW", delay_duration_hours=4.0)
        assert res_new["status"] == "success"
    finally:
        eng.dispose()


def test_whatif_delete_and_undo_do_not_mutate_postgresql_master_data(tmp_path):
    """What-if node deletion and undo mutate only in-memory graph state, never DB master tables."""
    eng = _migrated_sqlite(tmp_path / "ws_a_whatif.sqlite")
    try:
        run_scenario_seed(engine=eng)
        gs = GraphService(engine=eng)
        sim = SimulationService(graph_service=gs)

        with Session(eng) as s:
            before_counts = {
                "suppliers": s.scalar(select(func.count()).select_from(Supplier)),
                "materials": s.scalar(select(func.count()).select_from(Material)),
                "supplier_materials": s.scalar(select(func.count()).select_from(SupplierMaterial)),
                "orders": s.scalar(select(func.count()).select_from(Order)),
            }

        deleted = gs.apply_delete("SUP-01")
        assert len(deleted["deleted"]) > 1
        assert "SUP-01" not in gs.get_graph()

        # Simulation respects what-if removal in memory without mutating DB
        with pytest.raises(ValueError, match="Unknown supplier ID"):
            sim.simulate_from_params(supplier_id="SUP-01", delay_duration_hours=8.0)

        with Session(eng) as s:
            during_counts = {
                "suppliers": s.scalar(select(func.count()).select_from(Supplier)),
                "materials": s.scalar(select(func.count()).select_from(Material)),
                "supplier_materials": s.scalar(select(func.count()).select_from(SupplierMaterial)),
                "orders": s.scalar(select(func.count()).select_from(Order)),
            }
        assert during_counts == before_counts

        gs.undo()
        assert "SUP-01" in gs.get_graph()

        gs.apply_delete("SUP-02")
        assert "SUP-02" not in gs.get_graph()
        gs.reset()
        assert "SUP-02" in gs.get_graph()
        assert gs.get_graph().number_of_nodes() == 19
    finally:
        eng.dispose()


def test_direct_disruption_event_propagates_db_error_when_not_in_fixture_mode(monkeypatch):
    """When not in fixture mode and DATABASE_URL is empty, _load_valid_supplier_ids raises DatabaseConfigError."""
    from backend.app.services import graph_service as gs_mod

    monkeypatch.setattr(gs_mod.service_instance, "use_database", True)
    monkeypatch.setenv("DATABASE_URL", "")
    with pytest.raises(DatabaseConfigError):
        _load_valid_supplier_ids()
    with pytest.raises(DatabaseConfigError):
        create_disruption_event("SUP-01")
