"""Unit and integration tests for Phase 7: Transactional Replace/Update import persistence."""

from __future__ import annotations

import pathlib

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session

from alembic import command
from backend.app.database.import_persistence import (
    ImportDatasetPayload,
    ImportFindingInput,
    ImportPersistenceError,
    execute_transactional_import,
)
from backend.app.database.models import (
    Material,
    Order,
    OrderLine,
    Product,
    Supplier,
    SupplierMaterial,
)
from backend.app.database.repositories import ImportAuditRepository
from backend.app.database.seeds import run_scenario_seed

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
ALEMBIC_INI = REPO_ROOT / "alembic.ini"


@pytest.fixture
def seeded_local_engine(tmp_path):
    """Create an isolated Alembic-migrated DB pre-seeded with canonical scenario data."""
    db_file = tmp_path / "import_persist_test.sqlite"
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

    seed_report = run_scenario_seed(engine=engine)
    assert seed_report.inserted == 49
    yield engine
    engine.dispose()


def test_update_mode_upserts_preserves_absent_rows_and_is_idempotent(seeded_local_engine):
    """Update mode inserts new IDs, updates matched IDs, preserves absent rows, and avoids duplicates on retry."""
    payload = ImportDatasetPayload(
        suppliers=[
            {
                "supplier_code": "SUP-01",
                "name": "Apex Components",
                "location": "Mumbai",
                "recovery_lead_time_hours": 4.5,
            },
            {
                "supplier_code": "SUP-03",
                "name": "Kaveri Circuits",
                "location": "Chennai",
                "recovery_lead_time_hours": 3.0,
            },
        ],
        order_lines=[
            {
                "order_line_code": "ORD-01-L01",
                "order_code": "ORD-01",
                "product_code": "PROD-01",
                "line_number": 1,
                "quantity": 45,
                "priority": 1,
                "delivery_deadline_hours": 9.5,
            }
        ],
        warnings=[
            ImportFindingInput(
                entity_type="suppliers",
                error_code="LOW_BUFFER_WARN",
                message="SUP-03 lead time below standard 4h buffer",
                severity="warning",
                row_number=2,
                business_key="SUP-03",
                field_name="recovery_lead_time_hours",
            )
        ],
    )

    first = execute_transactional_import(
        payload=payload,
        dataset_scope="full_dataset",
        import_mode="update",
        source_filename="delta_update.xlsx",
        file_format="xlsx",
        engine=seeded_local_engine,
    )
    assert first.committed is True
    assert first.graph_refresh_required is True
    assert first.status == "completed"
    assert first.inserted_count == 1  # SUP-03
    assert first.updated_count == 2   # SUP-01, ORD-01-L01
    assert first.warning_count == 1

    # Retrying identical Update must skip all 3 records and create zero duplicates
    retry = execute_transactional_import(
        payload=payload,
        dataset_scope="full_dataset",
        import_mode="update",
        source_filename="delta_update.xlsx",
        file_format="xlsx",
        engine=seeded_local_engine,
    )
    assert retry.committed is True
    assert retry.inserted_count == 0
    assert retry.updated_count == 0
    assert retry.skipped_count == 3

    with Session(seeded_local_engine) as session:
        assert session.scalar(select(func.count()).select_from(Supplier)) == 3
        # SUP-02 and all 10 orders absent from payload remain preserved
        assert session.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-02")) is not None
        assert session.scalar(select(func.count()).select_from(Order)) == 10
        line = session.scalar(select(OrderLine).where(OrderLine.order_line_code == "ORD-01-L01"))
        assert line is not None
        assert line.quantity == 45
        assert line.priority == 1
        assert line.effective_delivery_deadline_hours == 9.5

        job = ImportAuditRepository(session).get_job_with_errors(
            __import__("uuid").UUID(first.import_job_id)
        )
        assert job is not None
        assert job.status == "completed"
        assert len(job.errors) == 1
        assert job.errors[0].severity == "warning"


def test_replace_mode_requires_confirmation_and_enforces_scope(seeded_local_engine):
    """Replace mode guards against unconfirmed execution, out-of-scope payloads, and unrelated deletion."""
    orders_payload = ImportDatasetPayload(
        orders=[
            {
                "order_code": "ORD-NEW-01",
                "customer_name": "Meridian Retail",
                "delivery_deadline_hours": 16.0,
                "priority": 1,
            }
        ],
        order_lines=[
            {
                "order_line_code": "ORD-NEW-01-L01",
                "order_code": "ORD-NEW-01",
                "product_code": "PROD-01",
                "line_number": 1,
                "quantity": 12,
                "priority": 1,
            }
        ],
    )

    with pytest.raises(ImportPersistenceError, match="explicit confirmation"):
        execute_transactional_import(
            payload=orders_payload,
            dataset_scope="orders",
            import_mode="replace",
            confirm_replace=False,
            engine=seeded_local_engine,
        )

    bad_scope_payload = ImportDatasetPayload(
        suppliers=[{"supplier_code": "SUP-99", "name": "Rogue"}],
        orders=orders_payload.orders,
    )
    with pytest.raises(ImportPersistenceError, match="outside Replace scope"):
        execute_transactional_import(
            payload=bad_scope_payload,
            dataset_scope="orders",
            import_mode="replace",
            confirm_replace=True,
            engine=seeded_local_engine,
        )

    # Scoped replace on 'orders' replaces 10 seeded orders/lines with 1 new order/line,
    # leaving suppliers, materials, and products untouched.
    result = execute_transactional_import(
        payload=orders_payload,
        dataset_scope="orders",
        import_mode="replace",
        confirm_replace=True,
        source_filename="orders_replace.csv",
        file_format="csv",
        engine=seeded_local_engine,
    )
    assert result.committed is True
    assert result.graph_refresh_required is True
    assert result.deleted_count == 20  # 10 order_lines + 10 orders
    assert result.inserted_count == 2

    with Session(seeded_local_engine) as session:
        assert session.scalar(select(func.count()).select_from(Order)) == 1
        assert session.scalar(select(func.count()).select_from(OrderLine)) == 1
        assert session.scalar(select(func.count()).select_from(Supplier)) == 2
        assert session.scalar(select(func.count()).select_from(Material)) == 5
        assert session.scalar(select(func.count()).select_from(Product)) == 2


def test_replace_rollback_preserves_existing_data_and_records_audit_error(seeded_local_engine):
    """Mid-transaction failure during Replace rolls back deletes/inserts and records audit error."""
    failing_replace = ImportDatasetPayload(
        orders=[
            {
                "order_code": "ORD-TEMP-01",
                "customer_name": "Meridian Retail",
                "delivery_deadline_hours": 20.0,
            }
        ],
        order_lines=[
            {
                "order_line_code": "ORD-TEMP-01-L01",
                "order_code": "ORD-TEMP-01",
                "product_code": "PROD-DOES-NOT-EXIST",
                "line_number": 1,
                "quantity": 10,
            }
        ],
    )

    res = execute_transactional_import(
        payload=failing_replace,
        dataset_scope="orders",
        import_mode="replace",
        confirm_replace=True,
        source_filename="broken_orders.csv",
        file_format="csv",
        engine=seeded_local_engine,
    )
    assert res.committed is False
    assert res.graph_refresh_required is False
    assert res.status == "rolled_back"
    assert res.error_message is not None and "PROD-DOES-NOT-EXIST" in res.error_message

    with Session(seeded_local_engine) as session:
        # Original 10 orders and 10 order_lines are completely intact!
        assert session.scalar(select(func.count()).select_from(Order)) == 10
        assert session.scalar(select(func.count()).select_from(OrderLine)) == 10
        assert session.scalar(select(Order).where(Order.order_code == "ORD-TEMP-01")) is None

        job = ImportAuditRepository(session).get_job_with_errors(
            __import__("uuid").UUID(res.import_job_id)
        )
        assert job is not None
        assert job.status == "rolled_back"
        assert len(job.errors) == 1
        assert job.errors[0].error_code == "MISSING_FOREIGN_KEY"


def test_replace_restricted_when_children_depend_on_master_scope(seeded_local_engine):
    """Replacing suppliers directly while supplier_materials depend on them rolls back safely."""
    sup_only = ImportDatasetPayload(
        suppliers=[{"supplier_code": "SUP-NEW", "name": "Replacement Vendor"}]
    )
    res = execute_transactional_import(
        payload=sup_only,
        dataset_scope="suppliers",
        import_mode="replace",
        confirm_replace=True,
        engine=seeded_local_engine,
    )
    assert res.committed is False
    assert res.graph_refresh_required is False
    assert res.status == "rolled_back"

    with Session(seeded_local_engine) as session:
        assert session.scalar(select(func.count()).select_from(Supplier)) == 2
        assert session.scalar(select(func.count()).select_from(SupplierMaterial)) == 6


def test_update_mode_constraint_failure_rolls_back_all_changes(seeded_local_engine):
    """A DB CHECK constraint failure on a later entity rolls back earlier Update mutations."""
    bad_update = ImportDatasetPayload(
        suppliers=[{"supplier_code": "SUP-99", "name": "New Uncommitted Supplier"}],
        order_lines=[
            {
                "order_line_code": "ORD-01-L01",
                "order_code": "ORD-01",
                "product_code": "PROD-01",
                "line_number": 1,
                "quantity": -5,  # Violates ck_order_lines_quantity_positive
            }
        ],
    )
    res = execute_transactional_import(
        payload=bad_update,
        dataset_scope="full_dataset",
        import_mode="update",
        engine=seeded_local_engine,
    )
    assert res.committed is False
    assert res.graph_refresh_required is False
    assert res.status == "failed"

    with Session(seeded_local_engine) as session:
        # SUP-99 must NOT remain committed
        assert session.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-99")) is None
        assert session.scalar(select(func.count()).select_from(Supplier)) == 2
