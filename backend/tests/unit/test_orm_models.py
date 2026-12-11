"""Unit tests for Sprint 3 Phase 2/3: SQLAlchemy 2.x ORM models, constraints, and relationships."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import backend.app.database.models as orm_models
from backend.app.database.base import Base
from backend.app.database.models import (
    BOM,
    BOMItem,
    Customer,
    ImportError,
    ImportJob,
    Inventory,
    Material,
    Order,
    OrderLine,
    Product,
    ProductionUnit,
    Supplier,
    SupplierMaterial,
    Warehouse,
)

EXPECTED_TABLES = {
    "suppliers",
    "materials",
    "supplier_materials",
    "products",
    "boms",
    "bom_items",
    "warehouses",
    "inventory",
    "customers",
    "orders",
    "order_lines",
    "production_units",
    "import_jobs",
    "import_errors",
}


@pytest.fixture
def sqlite_db():
    """Create an isolated in-memory SQLite engine with foreign keys enabled."""
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_conn, _conn_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield engine, session
    engine.dispose()


def test_all_14_baseline_tables_registered_in_metadata():
    """Centralized Base.metadata must register all 14 approved Sprint 3 tables."""
    assert orm_models is not None
    registered = set(Base.metadata.tables.keys())
    assert EXPECTED_TABLES.issubset(registered)
    assert len(EXPECTED_TABLES) == 14


def test_metadata_constraints_and_indexes_defined():
    """Verify key partial unique indexes and CHECK constraints exist on metadata."""
    boms_table = Base.metadata.tables["boms"]
    bom_index_names = {idx.name for idx in boms_table.indexes}
    assert "uq_boms_one_active_per_product" in bom_index_names

    inventory_table = Base.metadata.tables["inventory"]
    inv_index_names = {idx.name for idx in inventory_table.indexes}
    assert "uq_inventory_warehouse_material" in inv_index_names
    assert "uq_inventory_warehouse_product" in inv_index_names
    inv_checks = {c.name for c in inventory_table.constraints if hasattr(c, "sqltext")}
    assert "ck_inventory_single_item_target" in inv_checks


def test_supplier_material_bom_and_order_line_relationships(sqlite_db):
    """Verify full 4-tier ORM relationships and reconciled OrderLine commitments."""
    engine, session = sqlite_db

    supplier = Supplier(
        supplier_code="SUP-01",
        name="Apex Components",
        label="Apex Components",
        location="Pune",
        recovery_lead_time_hours=5.0,
    )
    material = Material(
        material_code="PART-05",
        name="Wiring Harness",
        label="Wiring Harness",
        stock_on_hand=10,
        daily_consumption=30,
        days_of_supply=0.33,
        initial_stock_units=10.0,
        hourly_consumption_units=1.25,
    )
    product = Product(
        product_code="PROD-01",
        name="Smart Controller Unit",
        label="Smart Controller Unit",
        parts_needed="PART-05 x2",
    )
    customer = Customer(customer_code="CUST-MERIDIAN", name="Meridian Retail")
    warehouse = Warehouse(warehouse_code="WH-01", name="Pune Main", location="Pune")
    prod_unit = ProductionUnit(
        unit_code="LINE-A", name="Assembly Line A", location="Pune", capacity_per_hour=20.0
    )

    session.add_all([supplier, material, product, customer, warehouse, prod_unit])
    session.flush()

    link = SupplierMaterial(
        supplier=supplier,
        material=material,
        lead_time_hours=18,
        max_capacity_units_per_day=200,
        unit_cost=Decimal("12.5000"),
        min_order_qty=5,
        is_primary=True,
    )
    bom = BOM(bom_code="BOM-PROD-01-V1", product=product, version="v1", is_active=True)
    bom_item = BOMItem(bom=bom, material=material, quantity_per_unit=2)

    order = Order(
        order_code="ORD-01",
        customer=customer,
        label="Order ORD-01 (Meridian Retail)",
        deadline_date=date(2026, 11, 5),
        delivery_deadline_hours=10.0,
        priority=1,
    )
    line_inherited = OrderLine(
        order_line_code="ORD-01-L01",
        order=order,
        product=product,
        line_number=1,
        quantity=40,
    )
    line_override = OrderLine(
        order_line_code="ORD-01-L02",
        order=order,
        product=product,
        line_number=2,
        quantity=15,
        priority=2,
        deadline_date=date(2026, 11, 6),
        delivery_deadline_hours=14.0,
    )

    session.add_all([link, bom, bom_item, order, line_inherited, line_override])
    session.commit()

    inspector = inspect(engine)
    assert EXPECTED_TABLES.issubset(set(inspector.get_table_names()))

    fetched_order = session.query(Order).filter_by(order_code="ORD-01").one()
    assert len(fetched_order.lines) == 2
    l1, l2 = sorted(fetched_order.lines, key=lambda x: x.line_number)
    assert l1.effective_priority == 1
    assert l1.effective_delivery_deadline_hours == 10.0
    assert l1.effective_deadline_date == date(2026, 11, 5)
    assert l2.effective_priority == 2
    assert l2.effective_delivery_deadline_hours == 14.0
    assert l2.effective_deadline_date == date(2026, 11, 6)


def test_bom_single_active_version_per_product_enforced(sqlite_db):
    """At most one BOM version per product can have is_active=True."""
    _, session = sqlite_db
    product = Product(product_code="PROD-01", name="Controller", label="Controller")
    session.add(product)
    session.flush()

    bom_v1 = BOM(bom_code="BOM-P1-V1", product_id=product.id, version="v1", is_active=False)
    bom_v2 = BOM(bom_code="BOM-P1-V2", product_id=product.id, version="v2", is_active=True)
    bom_v3_inactive = BOM(bom_code="BOM-P1-V3", product_id=product.id, version="v3", is_active=False)
    session.add_all([bom_v1, bom_v2, bom_v3_inactive])
    session.commit()

    # Adding a second active BOM for the same product must fail
    bom_v4_conflict = BOM(bom_code="BOM-P1-V4", product_id=product.id, version="v4", is_active=True)
    session.add(bom_v4_conflict)
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_inventory_non_polymorphic_xor_and_uniqueness_enforced(sqlite_db):
    """Inventory requires exactly one of material_id or product_id and prevents duplicates."""
    _, session = sqlite_db
    wh = Warehouse(warehouse_code="WH-01", name="Central")
    mat = Material(material_code="PART-01", name="Board", label="Board")
    prod = Product(product_code="PROD-01", name="Unit", label="Unit")
    session.add_all([wh, mat, prod])
    session.flush()

    # Valid material inventory
    inv_mat = Inventory(warehouse_id=wh.id, material_id=mat.id, physical_qty=50.0, reserved_qty=10.0)
    inv_prod = Inventory(warehouse_id=wh.id, product_id=prod.id, physical_qty=20.0)
    session.add_all([inv_mat, inv_prod])
    session.commit()
    assert inv_mat.available_qty == 40.0

    # Both null -> violates XOR CHECK constraint
    session.add(Inventory(warehouse_id=wh.id, physical_qty=5.0))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    # Both set -> violates XOR CHECK constraint
    session.add(Inventory(warehouse_id=wh.id, material_id=mat.id, product_id=prod.id, physical_qty=5.0))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    # Duplicate (warehouse, material) -> violates partial unique index
    session.add(Inventory(warehouse_id=wh.id, material_id=mat.id, physical_qty=1.0))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    # Negative stock -> violates CHECK constraint
    session.add(Inventory(warehouse_id=wh.id, material_id=mat.id, physical_qty=-1.0))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_master_fk_restrict_and_import_audit_models(sqlite_db):
    """Master entity deletion is restricted when referenced; ImportJob tracks errors safely."""
    _, session = sqlite_db
    customer = Customer(customer_code="CUST-01", name="Acme Buyer")
    product = Product(product_code="PROD-01", name="Unit", label="Unit")
    session.add_all([customer, product])
    session.flush()

    order = Order(order_code="ORD-99", customer_id=customer.id, delivery_deadline_hours=12.0)
    line = OrderLine(order_line_code="ORD-99-L01", order=order, product_id=product.id, line_number=1, quantity=5)
    job = ImportJob(
        dataset_scope="orders",
        import_mode="update",
        status="completed",
        source_filename="orders.csv",
        file_format="csv",
        total_rows=10,
        inserted_count=8,
        updated_count=1,
        failed_count=1,
    )
    err = ImportError(
        import_job=job,
        entity_type="orders",
        row_number=4,
        business_key="ORD-BAD",
        field_name="quantity",
        error_code="INVALID_QUANTITY",
        severity="error",
        message="Quantity must be greater than 0",
    )
    session.add_all([order, line, job, err])
    session.commit()

    # Customer cannot be deleted while referenced by an Order (RESTRICT)
    session.delete(customer)
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    fetched_job = session.query(ImportJob).one()
    assert len(fetched_job.errors) == 1
    assert fetched_job.errors[0].business_key == "ORD-BAD"
