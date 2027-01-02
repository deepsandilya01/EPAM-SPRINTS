"""Sprint 4 QA unit tests for 0003 recovery/staging repositories and PostgreSQL URL normalization."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from backend.app.database.base import Base
from backend.app.database.connection import (
    DatabaseConfigError,
    mask_database_url,
    normalize_database_url,
)
from backend.app.database.models import Material, RecoveryPlan, StagedImport, Supplier
from backend.app.database.repositories.exceptions import DuplicateEntityError
from backend.app.database.repositories.importing import StagedImportRepository
from backend.app.database.repositories.recovery import (
    RecoveryOptionRepository,
    RecoveryPlanRepository,
)


def _sqlite_memory_engine():
    eng = create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(eng, "connect")
    def _fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(eng)
    return eng


@pytest.mark.unit
def test_recovery_option_repository_upsert_insert_and_update():
    """Verify RecoveryOptionRepository.upsert_option inserts once then updates cleanly."""
    eng = _sqlite_memory_engine()
    try:
        with Session(eng) as session:
            mat = Material(
                material_code="PART-U1",
                name="Part U1",
                label="Part U1",
                stock_on_hand=10,
                daily_consumption=5.0,
                initial_stock_units=10,
                hourly_consumption_units=1.0,
            )
            sup = Supplier(
                supplier_code="SUP-U1",
                name="Supplier U1",
                label="Supplier U1",
                location="Pune",
                recovery_lead_time_hours=4.0,
            )
            session.add_all([mat, sup])
            session.flush()

            repo = RecoveryOptionRepository(session)
            created_row, created_flag = repo.upsert_option(
                material_id=mat.id,
                supplier_code=" SUP-U1 ",
                supplier_id=sup.id,
                available_quantity=100,
                capacity_units=80,
                lead_time_hours=6.0,
                unit_cost=Decimal("12.5000"),
                express_available=True,
                express_lead_time_hours=3.0,
                express_unit_cost=Decimal("20.0000"),
            )
            assert created_flag is True
            assert created_row.supplier_code == "SUP-U1"

            updated_row, updated_flag = repo.upsert_option(
                material_id=mat.id,
                supplier_code="SUP-U1",
                supplier_id=sup.id,
                available_quantity=250,
                capacity_units=150,
                lead_time_hours=4.5,
                unit_cost=Decimal("11.0000"),
                express_available=False,
            )
            assert updated_flag is False
            assert updated_row.id == created_row.id
            assert updated_row.available_quantity == 250
            assert updated_row.express_available is False
            assert len(repo.list_for_material_code("PART-U1")) == 1
    finally:
        eng.dispose()


@pytest.mark.unit
def test_recovery_plan_repository_duplicate_code_and_pagination_bounds():
    """Verify RecoveryPlanRepository rejects duplicate plan_code and clamps list_recent bounds."""
    eng = _sqlite_memory_engine()
    try:
        with Session(eng) as session:
            repo = RecoveryPlanRepository(session)
            plan = RecoveryPlan(
                plan_code="REC-UNIT-01",
                disruption_id="SIM-01",
                part_code="PART-05",
                status="SUCCESS",
                current_hour=0.0,
                cost_weight=0.5,
                delay_weight=0.5,
                total_feasible_options=1,
                execution_time_ms=1.2,
                message="ok",
            )
            repo.create_with_options(plan=plan, options=[])
            session.commit()

            dup = RecoveryPlan(
                plan_code="REC-UNIT-01",
                disruption_id="SIM-02",
                part_code="PART-05",
                status="SUCCESS",
                current_hour=0.0,
                cost_weight=0.5,
                delay_weight=0.5,
                total_feasible_options=0,
                execution_time_ms=0.5,
                message="dup",
            )
            with pytest.raises(DuplicateEntityError):
                repo.create_with_options(plan=dup, options=[])

            assert len(repo.list_recent(offset=-10, limit=9999)) == 1
    finally:
        eng.dispose()


@pytest.mark.unit
def test_staged_import_repository_lookup_and_recent_ordering():
    """Verify StagedImportRepository lookup by import_code and negative/large bounds."""
    eng = _sqlite_memory_engine()
    try:
        with Session(eng) as session:
            repo = StagedImportRepository(session)
            staged = StagedImport(
                import_code="IMP-UNIT-01",
                source_filename="suppliers.csv",
                file_format="csv",
                entity_type="suppliers",
                status="uploaded",
                message="staged",
                uploaded_at=datetime.now(timezone.utc),
            )
            repo.add_and_flush(staged, identifier="IMP-UNIT-01")
            session.commit()

            fetched = repo.get_by_import_code(" IMP-UNIT-01 ")
            assert fetched is not None
            assert fetched.source_filename == "suppliers.csv"
            assert repo.get_by_import_code("IMP-MISSING") is None
            assert len(repo.list_recent(offset=-5, limit=1000)) == 1
    finally:
        eng.dispose()


@pytest.mark.unit
def test_normalize_database_url_supabase_ssl_and_encoded_passwords():
    """Verify special chars in passwords, automatic sslmode=require on remote hosts, and masking."""
    remote = normalize_database_url(
        "postgresql://postgres.proj:Lnctphoton%40123@aws-0-ap-northeast-2.pooler.supabase.com:5432/postgres"
    )
    assert remote.startswith("postgresql+psycopg://postgres.proj:Lnctphoton%40123@")
    assert "sslmode=require" in remote

    local = normalize_database_url("postgresql://reflow_user:1234@localhost:5432/reflow_db")
    assert local == "postgresql+psycopg://reflow_user:1234@localhost:5432/reflow_db"
    assert "sslmode=" not in local

    masked = mask_database_url(remote)
    assert "Lnctphoton" not in masked
    assert "***@" in masked

    with pytest.raises(DatabaseConfigError):
        normalize_database_url("mysql://user:pass@localhost:3306/db")
