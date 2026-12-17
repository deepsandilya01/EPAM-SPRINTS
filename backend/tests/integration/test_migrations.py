"""Phase 4 Alembic migration tests (PostgreSQL DDL verification + local DB lifecycle)."""

from __future__ import annotations

import os
import pathlib

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, event, inspect, text

from alembic import command

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
ALEMBIC_INI = REPO_ROOT / "alembic.ini"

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
    "staged_imports",
    "recovery_options",
    "recovery_plans",
    "recovery_plan_options",
}


def test_alembic_revision_chain_reaches_0003():
    """Migration chain must cleanly progress from 0001 -> 0002 -> 0003."""
    cfg = Config(str(ALEMBIC_INI))
    scripts = ScriptDirectory.from_config(cfg)
    assert scripts.get_heads() == ["0003"]
    rev_0002 = scripts.get_revision("0002")
    assert rev_0002 is not None
    assert rev_0002.down_revision == "0001"
    rev_0003 = scripts.get_revision("0003")
    assert rev_0003 is not None
    assert rev_0003.down_revision == "0002"


def test_postgresql_offline_ddl_generation(monkeypatch, capsys):
    """Verify alembic upgrade head --sql emits valid PostgreSQL DDL for all 14 tables."""
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://user:pass@localhost:5432/reflow_local_ddl_check",
    )
    cfg = Config(str(ALEMBIC_INI))
    command.upgrade(cfg, "head", sql=True)
    ddl = capsys.readouterr().out

    for table_name in EXPECTED_TABLES:
        assert f"CREATE TABLE {table_name}" in ddl

    # PostgreSQL-specific types, partial unique indexes, and order_lines reconciliation
    assert "summary_json JSONB" in ddl
    assert (
        "CREATE UNIQUE INDEX uq_boms_one_active_per_product ON boms (product_id) "
        "WHERE is_active IS TRUE"
    ) in ddl
    assert (
        "CREATE UNIQUE INDEX uq_inventory_warehouse_material ON inventory "
        "(warehouse_id, material_id) WHERE material_id IS NOT NULL"
    ) in ddl
    assert (
        "CREATE UNIQUE INDEX uq_inventory_warehouse_product ON inventory "
        "(warehouse_id, product_id) WHERE product_id IS NOT NULL"
    ) in ddl
    assert "order_line_code VARCHAR(64) NOT NULL" in ddl
    assert "CONSTRAINT uq_order_lines_order_line_number UNIQUE (order_id, line_number)" in ddl
    assert "CONSTRAINT uq_recovery_options_material_supplier UNIQUE (material_id, supplier_code)" in ddl
    assert "ON DELETE RESTRICT" in ddl
    assert "ON DELETE CASCADE" in ddl


def test_sqlite_local_upgrade_downgrade_compatibility(tmp_path):
    """Run real Alembic upgrade -> downgrade -> upgrade against an isolated local SQLite DB."""
    db_file = tmp_path / "local_migration_compat.sqlite"
    sqlite_url = f"sqlite:///{db_file.as_posix()}"

    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", sqlite_url)

    # Upgrade to head (0003)
    command.upgrade(cfg, "head")

    engine = create_engine(sqlite_url)

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _conn_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    inspector = inspect(engine)
    assert EXPECTED_TABLES.issubset(set(inspector.get_table_names()))
    sm_cols = {c["name"] for c in inspector.get_columns("supplier_materials")}
    assert {
        "lead_time_hours",
        "available_quantity",
        "capacity_units",
        "recovery_unit_cost",
        "express_available",
        "express_lead_time_hours",
        "express_unit_cost",
    }.issubset(sm_cols)
    order_line_cols = {c["name"] for c in inspector.get_columns("order_lines")}
    assert {
        "order_line_code",
        "line_number",
        "quantity",
        "priority",
        "deadline_date",
        "delivery_deadline_hours",
    }.issubset(order_line_cols)
    with engine.connect() as conn:
        ver = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert ver == "0003"
    engine.dispose()

    # Downgrade cleanly from 0003 -> 0002
    command.downgrade(cfg, "0002")
    engine = create_engine(sqlite_url)
    inspector = inspect(engine)
    tables_0002 = set(inspector.get_table_names())
    assert {
        "recovery_options",
        "recovery_plans",
        "recovery_plan_options",
        "staged_imports",
    }.isdisjoint(tables_0002)
    with engine.connect() as conn:
        ver = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert ver == "0002"
    engine.dispose()

    # Downgrade cleanly back to 0001
    command.downgrade(cfg, "0001")
    engine = create_engine(sqlite_url)
    inspector = inspect(engine)
    remaining = set(inspector.get_table_names())
    assert EXPECTED_TABLES.isdisjoint(remaining)
    with engine.connect() as conn:
        ver = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert ver == "0001"
    engine.dispose()

    # Re-upgrade back to head (0003)
    command.upgrade(cfg, "head")


def test_local_postgresql_upgrade_downgrade_when_configured():
    """Run live Alembic upgrade/downgrade against an isolated local PostgreSQL DB if configured."""
    test_pg_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not test_pg_url:
        pytest.skip(
            "Local PostgreSQL migration test pending: TEST_DATABASE_URL is not set "
            "(remote Supabase is intentionally excluded)."
        )
    if "supabase" in test_pg_url.lower():
        pytest.fail("TEST_DATABASE_URL must target an isolated local DB, never remote Supabase.")

    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", test_pg_url)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0002")
    command.upgrade(cfg, "0003")
    command.downgrade(cfg, "0001")
    command.upgrade(cfg, "head")
