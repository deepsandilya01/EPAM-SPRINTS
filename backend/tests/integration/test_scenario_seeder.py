"""Unit and integration tests for Phase 5: JSON-to-PostgreSQL scenario seeder."""

from __future__ import annotations

import copy
import pathlib

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from alembic import command
from backend.app.data.loader import load_scenario_dataset
from backend.app.database.models import (
    BOM,
    BOMItem,
    Customer,
    ImportJob,
    Inventory,
    Material,
    Order,
    OrderLine,
    Product,
    ProductionUnit,
    RecoveryOption,
    Supplier,
    SupplierMaterial,
    Warehouse,
)
from backend.app.database.repositories import RecoveryOptionRepository
from backend.app.database.seeds import (
    SeedValidationError,
    inspect_json_field_mapping,
    run_scenario_seed,
    seed_scenario_dataset,
)
from backend.app.services.simulation_service import SimulationService

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
ALEMBIC_INI = REPO_ROOT / "alembic.ini"


@pytest.fixture
def migrated_local_engine(tmp_path):
    """Provision an isolated local database migrated via Alembic to head (0002)."""
    db_file = tmp_path / "seed_test.sqlite"
    db_url = f"sqlite:///{db_file.as_posix()}"

    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")

    engine = create_engine(db_url)

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _conn_record):
        dbapi_conn.isolation_level = None
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    @event.listens_for(engine, "begin")
    def _do_begin(conn):
        conn.exec_driver_sql("BEGIN")

    yield engine
    engine.dispose()


def test_inspect_json_field_mapping_reports_unmapped_and_derived():
    """Field mapping audit explicitly documents graph aliases, derived keys, and empty tables."""
    dataset = load_scenario_dataset()
    mapping = inspect_json_field_mapping(dataset)

    assert "metadata" in mapping["top_level_non_table_blocks"]
    assert "simulation" in mapping["top_level_non_table_blocks"]
    assert mapping["intentionally_empty_tables"] == [
        "warehouses",
        "inventory",
        "production_units",
    ]
    assert "customers.customer_code" in mapping["derived_identifiers"]
    assert "order_lines.order_line_code" in mapping["derived_identifiers"]
    assert mapping["unexpected_extra_source_keys"] == {}


def test_initial_seed_populates_canonical_entities_and_preserves_empty_tables(
    migrated_local_engine,
):
    """Initial seed inserts all 52 canonical records (49 graph + 3 recovery options) cleanly."""
    canonical = load_scenario_dataset()
    report = run_scenario_seed(engine=migrated_local_engine)

    assert report.inserted == 52
    assert report.updated == 0
    assert report.skipped == 0
    assert report.failed == 0
    assert report.by_entity["suppliers"].inserted == 2
    assert report.by_entity["materials"].inserted == 5
    assert report.by_entity["supplier_materials"].inserted == 6
    assert report.by_entity["products"].inserted == 2
    assert report.by_entity["boms"].inserted == 2
    assert report.by_entity["bom_items"].inserted == 5
    assert report.by_entity["customers"].inserted == 7
    assert report.by_entity["orders"].inserted == 10
    assert report.by_entity["order_lines"].inserted == 10
    assert report.by_entity["recovery_options"].inserted == 3

    assert report.preserved_metadata == canonical["metadata"]
    assert report.preserved_simulation == canonical["simulation"]
    assert report.preserved_recovery_options == canonical["recovery_options"]
    assert report.relationship_check["valid"] is True
    assert report.relationship_check["empty_tables_preserved"] is True
    assert report.relationship_check["table_counts"]["recovery_options"] == 3
    assert report.audit_job_id is not None

    with Session(migrated_local_engine) as session:
        assert session.scalar(select(func.count()).select_from(Warehouse)) == 0
        assert session.scalar(select(func.count()).select_from(Inventory)) == 0
        assert session.scalar(select(func.count()).select_from(ProductionUnit)) == 0
        assert session.scalar(select(func.count()).select_from(RecoveryOption)) == 3

        part05_opts = RecoveryOptionRepository(session).list_for_material_code("PART-05")
        assert [o.supplier_code for o in part05_opts] == ["SUP-02", "SUP-03"]
        sup03_opt = next(o for o in part05_opts if o.supplier_code == "SUP-03")
        assert sup03_opt.supplier_id is None  # Off-graph alternate vendor
        assert sup03_opt.available_quantity == 200
        assert sup03_opt.capacity_units == 160
        assert sup03_opt.lead_time_hours == 6.5
        assert float(sup03_opt.unit_cost) == 16.5
        assert sup03_opt.express_available is True
        assert sup03_opt.express_lead_time_hours == 4.0
        assert float(sup03_opt.express_unit_cost) == 24.0

        # Verify persisted audit summary preserves metadata and simulation blocks
        audit_job = session.scalar(select(ImportJob))
        assert audit_job is not None
        assert audit_job.file_format == "json"
        assert audit_job.summary_json["preserved_simulation"] == canonical["simulation"]
        assert audit_job.summary_json["preserved_metadata"] == canonical["metadata"]

        # Verify Sprint 2 critical supply chain path: SUP-01 -> PART-05 -> PROD-01 -> ORD-01/ORD-02
        sup01 = session.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-01"))
        assert sup01 is not None
        assert sup01.recovery_lead_time_hours == 5.0
        supplied_codes = {sm.material.material_code for sm in sup01.supplier_materials}
        assert supplied_codes == {"PART-01", "PART-02", "PART-05"}

        prod01 = session.scalar(select(Product).where(Product.product_code == "PROD-01"))
        assert prod01 is not None
        active_boms = [b for b in prod01.boms if b.is_active]
        assert len(active_boms) == 1
        bom_parts = {item.material.material_code: item.quantity_per_unit for item in active_boms[0].items}
        assert bom_parts == {"PART-01": 1, "PART-02": 1, "PART-05": 2}

        ord01 = session.scalar(select(Order).where(Order.order_code == "ORD-01"))
        assert ord01 is not None
        assert ord01.customer.name == "Meridian Retail"
        assert ord01.delivery_deadline_hours == 10.0
        assert len(ord01.lines) == 1
        assert ord01.lines[0].order_line_code == "ORD-01-L01"
        assert ord01.lines[0].effective_delivery_deadline_hours == 10.0
        assert ord01.lines[0].product.product_code == "PROD-01"


def test_repeated_seeding_is_idempotent_and_tracks_updates(migrated_local_engine):
    """Re-running seed with unchanged data skips all 52 records; updates only changed fields."""
    first = run_scenario_seed(engine=migrated_local_engine)
    assert first.inserted == 52

    second = run_scenario_seed(engine=migrated_local_engine)
    assert second.inserted == 0
    assert second.updated == 0
    assert second.skipped == 52
    assert second.failed == 0

    # Mutate an in-memory copy of the dataset (original JSON stays untouched)
    modified = copy.deepcopy(load_scenario_dataset())
    modified["nodes"]["suppliers"][0]["location"] = "Mumbai"
    third = run_scenario_seed(engine=migrated_local_engine, dataset=modified)
    assert third.inserted == 0
    assert third.updated == 1
    assert third.skipped == 51
    assert third.failed == 0

    with Session(migrated_local_engine) as session:
        assert session.scalar(select(func.count()).select_from(Supplier)) == 2
        assert session.scalar(select(func.count()).select_from(OrderLine)) == 10
        assert session.scalar(select(func.count()).select_from(RecoveryOption)) == 3
        sup01 = session.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-01"))
        assert sup01 is not None and sup01.location == "Mumbai"


def test_seed_validation_rejects_broken_fk_and_conflicting_edges(migrated_local_engine):
    """Invalid cross-references fail cleanly before writing partial rows."""
    broken = copy.deepcopy(load_scenario_dataset())
    broken["edges"]["supplies"][0]["target"] = "PART-DOES-NOT-EXIST"

    with pytest.raises(SeedValidationError, match="unknown material"):
        run_scenario_seed(engine=migrated_local_engine, dataset=broken)

    conflict = copy.deepcopy(load_scenario_dataset())
    conflict["edges"]["fulfills"][0]["source"] = "PROD-02"
    with pytest.raises(SeedValidationError, match="conflicts with order.product_id"):
        run_scenario_seed(engine=migrated_local_engine, dataset=conflict)

    with Session(migrated_local_engine) as session:
        assert session.scalar(select(func.count()).select_from(Supplier)) == 0
        assert session.scalar(select(func.count()).select_from(ImportJob)) == 0


def test_seed_rolls_back_completely_on_mid_transaction_database_failure(
    migrated_local_engine, monkeypatch
):
    """If an error occurs after flushing earlier tables, the entire seed transaction rolls back."""
    import backend.app.database.seeds.scenario_seeder as seeder_mod

    def _boom(_session):
        raise IntegrityError("INSERT INTO order_lines", {}, Exception("simulated db constraint failure"))

    monkeypatch.setattr(seeder_mod, "verify_seeded_relationships", _boom)

    with pytest.raises(IntegrityError):
        run_scenario_seed(engine=migrated_local_engine)

    # Confirm zero partial rows were committed across every table
    with Session(migrated_local_engine) as session:
        for model_cls in (Supplier, Material, SupplierMaterial, Product, BOM, BOMItem, Customer, Order, OrderLine, ImportJob):
            assert session.scalar(select(func.count()).select_from(model_cls)) == 0


def test_caller_owned_transaction_and_json_loader_sprint2_compatibility(migrated_local_engine):
    """seed_scenario_dataset respects caller rollback and preserves Sprint 2 JSON simulation."""
    with Session(migrated_local_engine) as session:
        report = seed_scenario_dataset(session, record_audit_job=False)
        assert report.inserted == 52
        session.rollback()

    with Session(migrated_local_engine) as verify_session:
        assert verify_session.scalar(select(func.count()).select_from(Supplier)) == 0

    # Verify JSON loader & Sprint 2 canonical benchmark remain completely unaffected
    sim_service = SimulationService()
    bench = sim_service.simulate_benchmark()
    assert bench["critical_part"]["part_id"] == "PART-05"
    assert bench["stockout"]["stockout_hour"] == 8.0
    assert {b["order_id"] for b in bench["stockout"]["breached_orders"]} == {"ORD-01", "ORD-02"}
    assert bench["intervention"]["delta_t_hours"] == 3.0
    assert bench["intervention"]["status"] == "FEASIBLE"
