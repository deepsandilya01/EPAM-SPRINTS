"""Focused Sprint 3 database QA regression tests for Somya's persistence work.

These tests use isolated SQLite databases and do not require live PostgreSQL credentials.
Run from the repository root:
    pytest backend/tests/unit/test_sprint3_database_qa.py -v
"""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import backend.app.database.models as orm_models
from backend.app.database.base import Base
from backend.app.database.connection import mask_database_url, normalize_database_url
from backend.app.database.import_persistence import ImportDatasetPayload
from backend.app.database.models import Customer
from backend.app.database.repositories.orders import CustomerRepository
from backend.app.database.seeds.scenario_seeder import derive_customer_code
from backend.app.database.session import session_scope

EXPECTED_DATABASE_TABLES = {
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
def sqlite_engine():
    """Create an isolated in-memory SQLite database using the real ORM metadata."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


def test_database_models_register_all_expected_tables():
    """All approved Sprint 3 ORM tables must be registered on the shared Base metadata."""
    assert orm_models is not None
    assert EXPECTED_DATABASE_TABLES.issubset(set(Base.metadata.tables))
    assert len(EXPECTED_DATABASE_TABLES) == 14


def test_database_url_normalization_and_secret_masking():
    """PostgreSQL URLs normalize consistently and log-safe URLs hide passwords."""
    remote_url = "postgres://qa_user:qa_secret@db.example.supabase.co:5432/reflow"
    normalized = normalize_database_url(remote_url)

    assert normalized.startswith("postgresql+psycopg://")
    assert "sslmode=require" in normalized

    masked = mask_database_url(normalized)
    assert "qa_secret" not in masked
    assert "***" in masked


def test_customer_repository_get_or_create_is_idempotent(sqlite_engine):
    """CustomerRepository must create once and return the existing row on repeat lookup."""
    with Session(sqlite_engine) as session:
        repository = CustomerRepository(session)

        first, created_first = repository.get_or_create(name="  Meridian Retail  ")
        second, created_second = repository.get_or_create(name="Meridian Retail")

        assert created_first is True
        assert created_second is False
        assert first.id == second.id
        assert repository.count() == 1


def test_session_scope_commits_success_and_rolls_back_exceptions(sqlite_engine):
    """The shared transaction helper commits normal work and rolls back failed work."""
    with session_scope(engine=sqlite_engine) as session:
        session.add(
            Customer(
                customer_code="CUST-COMMIT",
                name="Committed Customer",
            )
        )

    with pytest.raises(RuntimeError, match="force rollback"):
        with session_scope(engine=sqlite_engine) as session:
            session.add(
                Customer(
                    customer_code="CUST-ROLLBACK",
                    name="Rolled Back Customer",
                )
            )
            raise RuntimeError("force rollback")

    with Session(sqlite_engine) as verify_session:
        assert CustomerRepository(verify_session).get_by_code("CUST-COMMIT") is not None
        assert CustomerRepository(verify_session).get_by_code("CUST-ROLLBACK") is None


def test_import_dataset_payload_counts_rows_across_entity_types():
    """ImportDatasetPayload.total_input_rows must include every supported entity bucket."""
    payload = ImportDatasetPayload(
        suppliers=[{"supplier_code": "SUP-01"}],
        materials=[{"material_code": "PART-01"}, {"material_code": "PART-02"}],
        products=[{"product_code": "PROD-01"}],
        orders=[{"order_code": "ORD-01"}],
        order_lines=[{"order_line_code": "ORD-01-L01"}],
        warehouses=[{"warehouse_code": "WH-01"}],
    )

    assert payload.total_input_rows() == 7


def test_customer_code_derivation_is_deterministic_and_collision_resistant():
    """Derived customer identifiers must be repeatable and distinguish punctuation variants."""
    code_a = derive_customer_code("Acme & Co")
    code_b = derive_customer_code("Acme - Co")

    assert code_a == derive_customer_code("Acme & Co")
    assert code_a != code_b
    assert len(code_a) <= 64


def test_alembic_revision_chain_has_single_expected_head():
    """The migration history must have one head and chain cleanly 0001 -> 0002 -> 0003."""
    repository_root = Path(__file__).resolve().parents[3]
    alembic_config = Config(str(repository_root / "alembic.ini"))
    scripts = ScriptDirectory.from_config(alembic_config)

    assert scripts.get_heads() == ["0003"]
    rev_0002 = scripts.get_revision("0002")
    assert rev_0002 is not None
    assert rev_0002.down_revision == "0001"
    rev_0003 = scripts.get_revision("0003")
    assert rev_0003 is not None
    assert rev_0003.down_revision == "0002"
