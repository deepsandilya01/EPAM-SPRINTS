"""Unit and integration tests for Phase 6: SQLAlchemy 2.x repositories & CRUD."""

from __future__ import annotations

import pathlib
from datetime import date
from decimal import Decimal

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from alembic import command
from backend.app.database.repositories import (
    BOMRepository,
    CustomerRepository,
    DuplicateEntityError,
    EntityNotFoundError,
    ForeignKeyConstraintError,
    ImportAuditRepository,
    InvalidRepositoryInputError,
    InventoryRepository,
    MaterialRepository,
    OrderLineRepository,
    OrderRepository,
    ProductionUnitRepository,
    ProductRepository,
    SupplierMaterialRepository,
    SupplierRepository,
    WarehouseRepository,
)
from backend.app.database.seeds import derive_customer_code

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
ALEMBIC_INI = REPO_ROOT / "alembic.ini"


@pytest.fixture
def repo_engine(tmp_path):
    """Create an isolated local Alembic-migrated database for repository testing."""
    db_file = tmp_path / "repo_test.sqlite"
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


def test_derive_customer_code_prevents_slug_and_truncation_collisions():
    """Punctuation variants and >52-char prefix matches produce distinct deterministic codes."""
    c1 = derive_customer_code("Acme & Co")
    c2 = derive_customer_code("Acme - Co")
    c3 = derive_customer_code("Acme & Co")
    assert c1 != c2
    assert c1 == c3
    assert len(c1) <= 64 and len(c2) <= 64

    prefix = "Global Precision Manufacturing International Holdings Division "
    long_a = prefix + "North Campus"
    long_b = prefix + "South Campus"
    code_a = derive_customer_code(long_a)
    code_b = derive_customer_code(long_b)
    assert code_a != code_b
    assert len(code_a) <= 64 and len(code_b) <= 64


def test_master_entity_crud_pagination_and_duplicate_conflict(repo_engine):
    """Repositories support create, business-ID lookup, update, pagination, and duplicate checks."""
    with Session(repo_engine) as session:
        sup_repo = SupplierRepository(session)
        mat_repo = MaterialRepository(session)
        sm_repo = SupplierMaterialRepository(session)

        sup1 = sup_repo.create(
            supplier_code="SUP-10",
            name="Apex Electronics",
            location="Pune",
            recovery_lead_time_hours=4.0,
        )
        sup2 = sup_repo.create(supplier_code="SUP-11", name="Delta Metals", location="Indore")
        mat = mat_repo.create(
            material_code="PART-10",
            name="Resistor Array",
            stock_on_hand=100,
            daily_consumption=24,
            days_of_supply=4.17,
        )
        sm_repo.create_or_update_link(
            supplier_id=sup1.id,
            material_id=mat.id,
            lead_time_hours=12,
            max_capacity_units_per_day=500,
            unit_cost=Decimal("2.2500"),
            min_order_qty=10,
        )

        # Duplicate business key raises DuplicateEntityError
        with pytest.raises(DuplicateEntityError):
            sup_repo.create(supplier_code="SUP-10", name="Duplicate")

        # Update and missing lookup checks
        updated = sup_repo.update_by_code("SUP-10", location="Bengaluru")
        assert updated.location == "Bengaluru"
        with pytest.raises(EntityNotFoundError):
            sup_repo.update_by_code("SUP-UNKNOWN", location="Delhi")

        # Pagination
        page_1 = sup_repo.list_paginated(offset=0, limit=1)
        page_2 = sup_repo.list_paginated(offset=1, limit=1)
        assert len(page_1) == 1 and len(page_2) == 1
        assert sup_repo.count() == 2

        # Eager-loaded relationship queries
        loaded_sup = sup_repo.get_with_materials("SUP-10")
        assert loaded_sup is not None
        assert loaded_sup.supplier_materials[0].material.material_code == "PART-10"
        loaded_mat = mat_repo.get_with_suppliers("PART-10")
        assert loaded_mat is not None
        assert loaded_mat.supplier_materials[0].supplier.supplier_code == "SUP-10"

        # Unreferenced supplier deletes cleanly; referenced supplier is blocked by RESTRICT
        sup_repo.delete_by_code(sup2.supplier_code)
        assert sup_repo.count() == 1
        with pytest.raises(ForeignKeyConstraintError):
            sup_repo.delete_by_code("SUP-10")
        session.rollback()


def test_bom_version_activation_and_manufacturing_crud(repo_engine):
    """BOMRepository switches active BOM safely while respecting single-active-BOM constraint."""
    with Session(repo_engine) as session:
        prod_repo = ProductRepository(session)
        mat_repo = MaterialRepository(session)
        bom_repo = BOMRepository(session)
        unit_repo = ProductionUnitRepository(session)

        prod = prod_repo.create(product_code="PROD-10", name="Drive Module")
        mat = mat_repo.create(material_code="PART-11", name="Controller IC")
        unit = unit_repo.create(
            unit_code="LINE-01", name="SMT Line 1", location="Pune", capacity_per_hour=30.0
        )
        assert unit_repo.get_by_code(unit.unit_code) is not None

        bom_v1 = bom_repo.create(
            bom_code="BOM-P10-V1", product_id=prod.id, version="v1", is_active=True
        )
        bom_repo.upsert_item(bom_id=bom_v1.id, material_id=mat.id, quantity_per_unit=2)
        assert bom_repo.get_active_for_product(prod.id).bom_code == "BOM-P10-V1"

        bom_v2 = bom_repo.create(
            bom_code="BOM-P10-V2",
            product_id=prod.id,
            version="v2",
            is_active=True,
            deactivate_previous=True,
        )
        bom_repo.upsert_item(bom_id=bom_v2.id, material_id=mat.id, quantity_per_unit=3)
        session.commit()

    with Session(repo_engine) as verify_session:
        bom_repo = BOMRepository(verify_session)
        prod_repo = ProductRepository(verify_session)
        prod = prod_repo.get_with_boms("PROD-10")
        assert prod is not None
        active = bom_repo.get_active_for_product(prod.id)
        assert active is not None and active.bom_code == "BOM-P10-V2"
        assert active.items[0].quantity_per_unit == 3


def test_warehouse_inventory_customer_order_and_audit_repositories(repo_engine):
    """Verify inventory XOR validation, order/order_line CRUD, audit logs, and caller rollback."""
    with Session(repo_engine) as session:
        wh_repo = WarehouseRepository(session)
        inv_repo = InventoryRepository(session)
        mat_repo = MaterialRepository(session)
        prod_repo = ProductRepository(session)
        cust_repo = CustomerRepository(session)
        ord_repo = OrderRepository(session)
        ol_repo = OrderLineRepository(session)
        audit_repo = ImportAuditRepository(session)

        wh = wh_repo.create(warehouse_code="WH-01", name="Central Depot", location="Pune")
        mat = mat_repo.create(material_code="PART-20", name="Cable")
        prod = prod_repo.create(product_code="PROD-20", name="Assembly")

        with pytest.raises(InvalidRepositoryInputError):
            inv_repo.upsert_balance(warehouse_id=wh.id, physical_qty=10.0)
        with pytest.raises(InvalidRepositoryInputError):
            inv_repo.upsert_balance(
                warehouse_id=wh.id, material_id=mat.id, product_id=prod.id, physical_qty=10.0
            )

        inv_m, created_m = inv_repo.upsert_balance(
            warehouse_id=wh.id, material_id=mat.id, physical_qty=100.0, reserved_qty=15.0
        )
        assert created_m is True and inv_m.available_qty == 85.0
        _, created_m2 = inv_repo.upsert_balance(
            warehouse_id=wh.id, material_id=mat.id, physical_qty=120.0, reserved_qty=20.0
        )
        assert created_m2 is False
        assert len(inv_repo.list_by_warehouse(wh.id)) == 1

        cust, _ = cust_repo.get_or_create(name="Meridian Retail")
        order = ord_repo.create(
            order_code="ORD-500",
            customer_id=cust.id,
            deadline_date=date(2026, 11, 15),
            delivery_deadline_hours=24.0,
            priority=1,
        )
        line = ol_repo.create(
            order_line_code="ORD-500-L01",
            order_id=order.id,
            product_id=prod.id,
            line_number=1,
            quantity=50,
            priority=2,
            delivery_deadline_hours=18.0,
        )
        assert line.effective_priority == 2
        assert line.effective_delivery_deadline_hours == 18.0

        loaded_order = ord_repo.get_with_lines("ORD-500")
        assert loaded_order is not None and len(loaded_order.lines) == 1

        job = audit_repo.create_job(
            dataset_scope="orders",
            import_mode="update",
            source_filename="orders.csv",
            file_format="csv",
            total_rows=2,
        )
        audit_repo.record_error(
            import_job_id=job.id,
            entity_type="orders",
            error_code="INVALID_QTY",
            message="Quantity must be > 0",
            row_number=2,
            business_key="ORD-BAD",
            field_name="quantity",
        )
        audit_repo.finalize_job(
            job.id, status="completed", total_rows=2, inserted_count=1, failed_count=1
        )
        session.commit()

    # Verify transaction ownership: uncommitted writes roll back cleanly
    with Session(repo_engine) as tx_session:
        SupplierRepository(tx_session).create(supplier_code="SUP-TEMP", name="Temp")
        tx_session.rollback()

    with Session(repo_engine) as verify_session:
        assert SupplierRepository(verify_session).get_by_code("SUP-TEMP") is None
        jobs = ImportAuditRepository(verify_session).list_jobs(dataset_scope="orders")
        assert len(jobs) == 1
        job_detail = ImportAuditRepository(verify_session).get_job_with_errors(jobs[0].id)
        assert job_detail is not None and len(job_detail.errors) == 1
