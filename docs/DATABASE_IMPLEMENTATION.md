# RE:Flow — PostgreSQL Database Implementation Reference

This document describes the implemented PostgreSQL persistence layer inside `backend/app/database/` and `alembic/`. It reflects the verified source code and migration definitions in the repository.

---

## 1. Database Foundation

The database foundation separates configuration, connection pooling, declarative metadata, and session lifecycle management across focused modules:

- **Environment & URL Access ([`backend/app/core/config.py`](../backend/app/core/config.py)):**
  - `Settings` dataclass reads `DATABASE_URL`, `DB_POOL_SIZE` (default `5`), `DB_MAX_OVERFLOW` (default `10`), `DB_POOL_TIMEOUT` (default `30`), `DB_POOL_RECYCLE` (default `1800`), and `DB_ECHO` (default `False`).
  - Helper functions resolve separate connection targets cleanly: `get_database_url()` (`DATABASE_URL`), `get_test_database_url()` (`TEST_DATABASE_URL`), and `get_supabase_database_url()` (`SUPABASE_DATABASE_URL`).
- **Connection & Engine Lifecycle ([`backend/app/database/connection.py`](../backend/app/database/connection.py)):**
  - `normalize_database_url()` accepts `postgres://`, `postgresql://`, `postgresql+psycopg2://`, and `postgresql+psycopg://`, rewriting all schemes to the Psycopg 3 SQLAlchemy dialect (`postgresql+psycopg://`). It safely percent-encodes credentials (`rsplit("@", 1)`) so special characters such as `@`, `#`, or `?` in passwords do not break host resolution, and automatically appends `sslmode=require` on non-local hosts.
  - `mask_database_url()` redacts passwords with `***` prior to logging.
  - `build_engine()` and `get_engine()` initialize a lazy singleton SQLAlchemy 2.x `Engine` with `pool_pre_ping=True`. Connections are not opened at module import time.
  - `reset_engine()` disposes the cached engine (invoked on FastAPI shutdown via `lifespan` in [`backend/app/main.py`](../backend/app/main.py)).
  - `verify_database_connection()` executes `SELECT 1` and translates `SQLAlchemyError` into sanitized `DatabaseConnectionError` exceptions without exposing connection strings.
- **Declarative Base & Naming Conventions ([`backend/app/database/base.py`](../backend/app/database/base.py)):**
  - Defines a unified `MetaData(naming_convention=NAMING_CONVENTION)` (`pk_`, `fk_`, `uq_`, `ck_`, `ix_`) on `Base(DeclarativeBase)` so Alembic autogenerate produces consistent constraint names across PostgreSQL environments.
- **Session Lifecycle ([`backend/app/database/session.py`](../backend/app/database/session.py)):**
  - `get_session_factory()` configures `sessionmaker(class_=Session, autoflush=False, autocommit=False, expire_on_commit=False)`.
  - `get_db()` provides a FastAPI request dependency that rolls back on unhandled exceptions and always closes the session in `finally`.
  - `session_scope()` provides a context manager for scripts and transactional services (commits on normal exit, rolls back on exception, always closes).

---

## 2. Relational Database Schema & Entity Diagram

The persistence schema consists of **14 application tables** (`12` supply-chain master/operational entities and `2` import audit tables) plus Alembic's `alembic_version` tracking table.

```mermaid
erDiagram
    suppliers ||--o{ supplier_materials : supplies
    materials ||--o{ supplier_materials : sourced_by
    products ||--o{ boms : has_versions
    boms ||--o{ bom_items : contains
    materials ||--o{ bom_items : used_in
    customers ||--o{ orders : places
    orders ||--o{ order_lines : contains
    products ||--o{ order_lines : ordered_in
    warehouses ||--o{ inventory : stores
    materials ||--o{ inventory : stocked_as
    products ||--o{ inventory : stocked_as
    import_jobs ||--o{ import_errors : logs
```

### Application Tables Summary

| Table | ORM Class | Unique Business Key(s) | Responsibility & Integrity Rules |
|---|---|---|---|
| `suppliers` | `Supplier` | `supplier_code` | Tier-1 vendors (`name`, `label`, `location`, `note`, `recovery_lead_time_hours >= 0`, `is_active`). |
| `materials` | `Material` | `material_code` | Raw materials/BOM parts (`unit`, non-negative `stock_on_hand`, `daily_consumption`, `days_of_supply`, `initial_stock_units`, `hourly_consumption_units`). |
| `supplier_materials` | `SupplierMaterial` | `(supplier_id, material_id)` | Many-to-many supplier sourcing terms (`lead_time_hours >= 0`, `max_capacity_units_per_day >= 0`, `unit_cost >= 0`, `min_order_qty >= 0`, `is_primary`). |
| `products` | `Product` | `product_code` | Finished assemblies (`name`, `label`, optional `parts_needed` text summary). |
| `boms` | `BOM` | `bom_code`, `(product_id, version)` | Versioned Bill of Materials header. Partial unique index `uq_boms_one_active_per_product` enforces at most one `is_active = TRUE` BOM per `product_id`. |
| `bom_items` | `BOMItem` | `(bom_id, material_id)` | Component quantity per BOM (`quantity_per_unit > 0`). |
| `warehouses` | `Warehouse` | `warehouse_code` | Physical storage locations (`name`, `location`, `is_active`). |
| `inventory` | `Inventory` | Partial unique `(warehouse_id, material_id)` & `(warehouse_id, product_id)` | Stock balances (`physical_qty`, `reserved_qty`, `damaged_qty` all `>= 0`). Non-polymorphic `CHECK` constraint enforces `material_id IS NOT NULL XOR product_id IS NOT NULL`. |
| `customers` | `Customer` | `customer_code`, `name` | Customer accounts linked to purchase orders. |
| `orders` | `Order` | `order_code` | Order headers (`customer_id`, `label`, `deadline_date`, `delivery_deadline_hours > 0`, `priority >= 1`, `status` default `'PENDING'`). |
| `order_lines` | `OrderLine` | `order_line_code`, `(order_id, line_number)` | Individual ordered product lines (`line_number >= 1`, `quantity > 0`, optional line-level `priority >= 1`, `deadline_date`, and `delivery_deadline_hours > 0`). |
| `production_units` | `ProductionUnit` | `unit_code` | Manufacturing lines/facilities (`name`, `location`, `capacity_per_hour >= 0`, `is_active`). |
| `import_jobs` | `ImportJob` | `id` (UUID) | Tracks import scope, `replace`/`update` mode, status, counts, `JSONB` `summary_json`, and timestamps. |
| `import_errors` | `ImportError` | `id` (UUID) | Row/field-level `error`/`warning` logs referencing `import_jobs`. |

---

## 3. ORM Implementation Details

All ORM classes inherit from `TimestampMixin` ([`mixins.py`](../backend/app/database/models/mixins.py)) and `Base`, and are registered via [`backend/app/database/models/__init__.py`](../backend/app/database/models/__init__.py):

- **Primary Keys & Types:** Every table uses `Uuid(as_uuid=True)` primary keys (`default=uuid.uuid4`). `import_jobs.summary_json` uses `JSON().with_variant(JSONB(astext_type=Text()), "postgresql")` (`JSONVariant`).
- **Timestamps:** `created_at` and `updated_at` use timezone-aware `DateTime(timezone=True)` with `server_default=func.now()`.
- **Referential Integrity & Delete Rules:** Master-entity foreign keys (`suppliers`, `materials`, `products`, `customers`, `warehouses`) use `ondelete="RESTRICT"` to prevent accidental deletion of referenced master data. Composite detail lines (`bom_items.bom_id`, `order_lines.order_id`, `import_errors.import_job_id`) use `ondelete="CASCADE"`.
- **BOM Single-Active Enforcement ([`manufacturing.py`](../backend/app/database/models/manufacturing.py)):** `uq_boms_one_active_per_product` compiles to `CREATE UNIQUE INDEX ... ON boms (product_id) WHERE is_active IS TRUE` on PostgreSQL (with `sqlite_where=text("is_active = 1")` for SQLite compatibility).
- **Non-Polymorphic Inventory Ownership ([`inventory.py`](../backend/app/database/models/inventory.py)):** Instead of an unvalidated polymorphic key, `Inventory` defines nullable `material_id` and `product_id` foreign keys guarded by `ck_inventory_single_item_target`, partial unique indexes per item type, and an `available_qty` property (`max(0.0, physical_qty - reserved_qty - damaged_qty)`).
- **Order-Line Commitments ([`orders.py`](../backend/app/database/models/orders.py)):** `OrderLine` exposes `effective_priority`, `effective_deadline_date`, and `effective_delivery_deadline_hours`, returning line-level overrides when present or falling back to parent `Order` defaults.
- **Explicit Loading Strategies:** Relationships explicitly specify `lazy="joined"`, `lazy="selectin"`, or `lazy="select"` to balance single-record lookups with N+1 avoidance.

---

## 4. Alembic Migrations

Alembic is configured at [`alembic.ini`](../alembic.ini) (keeping `sqlalchemy.url` empty so no secrets are stored) and [`alembic/env.py`](../alembic/env.py):

- **Revisions:**
  - `0001` ([`0001_initial_database_foundation.py`](../alembic/versions/0001_initial_database_foundation.py)) — Empty baseline establishing `alembic_version`.
  - `0002` ([`0002_create_supply_chain_mvp_tables.py`](../alembic/versions/0002_create_supply_chain_mvp_tables.py)) — Current head creating all `14` tables in valid FK dependency order and dropping them in reverse order on downgrade.
- **Target Routing Safeguards:** `_resolve_sqlalchemy_url()` checks (1) explicit programmatic `sqlalchemy.url`, then (2) `-x target=<local|test|supabase>` or `ALEMBIC_TARGET` (default `local`).
  - `local` rejects `.supabase.` hosts.
  - `test` reads `TEST_DATABASE_URL` and rejects `.supabase.` hosts.
  - `supabase` reads `SUPABASE_DATABASE_URL`, rejects non-Supabase/local hosts, and blocks destructive `alembic downgrade` operations (`_block_supabase_downgrade()`).
- **Standard Safe Commands:**
  ```powershell
  .\.venv\Scripts\alembic heads
  .\.venv\Scripts\alembic current
  .\.venv\Scripts\alembic upgrade head
  .\.venv\Scripts\alembic -x target=supabase current
  .\.venv\Scripts\alembic -x target=supabase upgrade head
  .\.venv\Scripts\alembic -x target=supabase check
  .\.venv\Scripts\alembic revision --autogenerate -m "describe_change"
  ```
  Never run `alembic downgrade` against Supabase.

---

## 5. Canonical Scenario Seeder

[`backend/app/database/seeds/scenario_seeder.py`](../backend/app/database/seeds/scenario_seeder.py) converts [`backend/app/data/datasets/scenario_dataset.json`](../backend/app/data/datasets/scenario_dataset.json) (`19` nodes, `21` edges) into normalized relational records via `seed_scenario_dataset()` (caller-owned transaction / `SAVEPOINT`) and `run_scenario_seed()` (atomic `session_scope()` runner).

| Entity | Records Seeded | Source & Mapping Notes |
|---|---:|---|
| `suppliers` | `2` | From `nodes.suppliers` (`id`/`supplier_id` → `supplier_code`) |
| `materials` | `5` | From `nodes.parts` (`id`/`part_id` → `material_code`) |
| `supplier_materials` | `6` | From `edges.supplies` (`lead_time_hours`, `max_capacity_units_per_day`) |
| `products` | `2` | From `nodes.products` (`id`/`product_id` → `product_code`) |
| `boms` | `2` | Active `v1` BOM header per product (`BOM-<PRODUCT_CODE>-V1`) |
| `bom_items` | `5` | From `edges.used_in` (`quantity_per_unit`) |
| `customers` | `7` | Distinct names in `nodes.orders[].customer` with deterministic `derive_customer_code()` (`CUST-<SLUG>-<SHA256_HEX6>`) preventing punctuation and truncation collisions |
| `orders` | `10` | From `nodes.orders` (`deadline` → `deadline_date`, `delivery_deadline_hours`, `status='PENDING'`) |
| `order_lines` | `10` | One line per JSON order (`<ORDER_CODE>-L01`), cross-checked against `edges.fulfills` |
| **Total domain records** | **49** | `warehouses`, `inventory`, and `production_units` remain intentionally empty (`0` rows) |

- **Idempotency & Audit:** Running unchanged data a second time updates `0` records and skips all `49`. `SeedReport` and an `import_jobs` record (`file_format='json'`) preserve the JSON `metadata` and `simulation` configuration verbatim (`8.0h` disruption on `SUP-01`, `PART-05` stockout, breached `ORD-01`/`ORD-02`, `3.0h` intervention window) and document graph-only/derived keys via `inspect_json_field_mapping()`.
- **Validation & Integrity:** `_validate_dataset_for_seed()` and `verify_seeded_relationships()` validate all foreign keys before commit; any failure rolls back completely.

---

## 6. Repository Layer

Implemented in [`backend/app/database/repositories/`](../backend/app/database/repositories/__init__.py):

- **Shared Base ([`base.py`](../backend/app/database/repositories/base.py)):** `BaseRepository[ModelT]` provides `get_by_id`, bounded `list_paginated` (capped at `500`), `count`, `add_and_flush`, and `delete_instance`. Low-level repository methods **never call `session.commit()`**, leaving transaction ownership to callers or `session_scope()`.
- **Domain Repositories:**
  - [`network.py`](../backend/app/database/repositories/network.py): `SupplierRepository`, `MaterialRepository`, `SupplierMaterialRepository` (business-code CRUD + `selectinload`/`joinedload` graph lookups).
  - [`manufacturing.py`](../backend/app/database/repositories/manufacturing.py): `ProductRepository`, `BOMRepository` (`get_active_for_product`, `create(..., deactivate_previous=True)`, `upsert_item`), `ProductionUnitRepository`.
  - [`inventory.py`](../backend/app/database/repositories/inventory.py): `WarehouseRepository`, `InventoryRepository` (`get_for_item`, `list_by_warehouse`, `upsert_balance` enforcing single material/product target).
  - [`orders.py`](../backend/app/database/repositories/orders.py): `CustomerRepository` (`get_or_create`), `OrderRepository` (`get_with_lines`, `list_by_customer`), `OrderLineRepository` (`get_by_code`, `get_by_order_and_line_number`).
  - [`importing.py`](../backend/app/database/repositories/importing.py): `ImportAuditRepository` (`create_job`, `record_error`, `finalize_job`, `get_job_with_errors`, `list_jobs`).
- **Exception Translation ([`exceptions.py`](../backend/app/database/repositories/exceptions.py)):** Translates SQLAlchemy `IntegrityError` and lookup/validation errors into `DuplicateEntityError`, `EntityNotFoundError`, `ForeignKeyConstraintError`, and `InvalidRepositoryInputError` (subclasses of `ReflowException`).

---

## 7. Transactional Import Persistence

[`backend/app/database/import_persistence.py`](../backend/app/database/import_persistence.py) provides `execute_transactional_import()` as the persistence boundary accepting already-parsed and validated `ImportDatasetPayload` records:

- **Three-Phase Execution Model:**
  1. **Phase A (Audit Open):** Opens a durable `running` row in `import_jobs`.
  2. **Phase B (Atomic Domain Write):** Serializes concurrent imports via an in-process `threading.RLock()` and PostgreSQL `pg_advisory_xact_lock`, executes `Replace` deletes or `Update` upserts inside one `session_scope()` transaction, persists warnings, and updates `import_jobs` to `completed`. Returns `committed=True` and `graph_refresh_required=True` **only after commit succeeds**.
  3. **Phase C (Failure Audit):** On any exception or constraint violation, Phase B rolls back 100% of domain changes, and Phase C writes sanitized error details into `import_errors` while marking `import_jobs` as `rolled_back` (for `replace`) or `failed` (`committed=False`, `graph_refresh_required=False`).
- **`Replace` Safeguards:** Requires `confirm_replace=True`, rejects payloads containing entities outside the selected `dataset_scope`, deletes only tables inside the selected scope in FK-safe leaf-to-root order, and respects `RESTRICT` foreign keys.
- **`Update` Behavior:** Upserts matched records by stable business keys (or `(order_id, line_number)` when `order_line_code` is omitted), detects explicit `order_line_code` vs occupied line conflicts via DB constraints, skips unchanged rows on retry, and preserves records absent from the upload.
- **Boundary Note:** CSV/XLSX parsing, business validation rules, NetworkX graph rebuild, and `/api/import/*` FastAPI routes reside outside `backend/app/database/` and integrate via `ImportDatasetPayload`, `ImportFindingInput`, and `ImportExecutionResult`.

---

## 8. Database Health-Check Endpoint

Defined in [`backend/app/api/routes/health.py`](../backend/app/api/routes/health.py):

- **Route:** `GET /api/health/db`
- **Behavior:** Calls `verify_database_connection()` (`SELECT 1` on the SQLAlchemy engine).
- **Responses:**
  - `200 OK`: `{"status": "healthy", "database": "postgresql", "driver": "psycopg", "connected": true}`
  - `503 Service Unavailable`: `{"status": "unhealthy", "database": "postgresql", "connected": false, "error_code": "<DatabaseConfigError|DatabaseConnectionError>", "error": "<sanitized message>"}`
- The existing `GET /health` and `GET /api/health` endpoints remain unchanged and operational without requiring a database connection.
