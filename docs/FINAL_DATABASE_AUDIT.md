# FINAL DATABASE AUDIT — PHOTON / RE:Flow

**Database Stack:** PostgreSQL (`psycopg` 3 driver) / SQLAlchemy 2.x / Alembic `>=1.13.1`

---

## 1. Schema, ORM Models & Migrations

- **Alembic Configuration (`alembic.ini` & `alembic/env.py`):**
  - Root `alembic.ini` stores `script_location = alembic` with empty `sqlalchemy.url` (zero credentials stored in Git).
  - `alembic/env.py` imports `backend.app.database.models` so `Base.metadata` registers all **14 tables**, supports `local`, `test`, and `supabase` target selection (`-x target=...` / `ALEMBIC_TARGET`), blocks accidental Supabase `downgrade`, and rejects default `local`/`test` URLs pointing to `.supabase.` hosts.
- **Migration Chain (`alembic/versions/`):**
  - `0001_initial_database_foundation.py` -> `0002_create_supply_chain_mvp_tables.py`
  - Single head confirmed: `0002 (head)`
  - Offline PostgreSQL DDL check (`alembic upgrade head --sql`) emitted all **15 `CREATE TABLE`** statements cleanly.
- **14 ORM Tables (`backend/app/database/models/`):**
  1. `suppliers`, `materials`, `supplier_materials` (`network.py`)
  2. `products`, `boms`, `bom_items`, `production_units` (`manufacturing.py`)
  3. `warehouses`, `inventory` (`inventory.py` — includes partial unique indexes `uq_inventory_warehouse_material` and `uq_inventory_warehouse_product`)
  4. `customers`, `orders`, `order_lines` (`orders.py`)
  5. `import_jobs`, `import_errors` (`importing.py` — persistent upload/execution audit history and row findings)

---

## 2. Persistence, Concurrency & Transaction Integrity

- **Engine & Connection Pooling (`backend/app/database/connection.py`):**
  - Configures `pool_pre_ping=True`, `pool_size`, `max_overflow`, `pool_timeout`, `pool_recycle`, and `connect_args={"connect_timeout": DB_CONNECT_TIMEOUT}`.
  - Disposes pool cleanly via FastAPI lifespan hook (`reset_engine()` on shutdown).
  - Read endpoints (`/api/v1/health/db`, `/api/v1/health/ready`, `/api/v1/graph/refresh`) translate configuration/connectivity exceptions cleanly into `503` / `409` JSON without exposing credentials.
- **Import Transactions & Concurrency (`backend/app/database/import_persistence.py`):**
  - Executes inside a single `session_scope()` transaction; rolls back completely on error and logs a separate persisted failure audit job if needed.
  - Acquires `pg_advisory_xact_lock(:lock_key)` when dialect is `postgresql` to serialize concurrent transactional imports.
  - `ImportService._refresh_graph_after_commit()` swaps both `GraphService` and `SimulationService` in-memory views **only** after DB commit succeeds.
- **Idempotent Baseline Seeder (`backend/app/database/seeds/scenario_seeder.py`):**
  - Verified against fresh Alembic-migrated SQLite file DB: Run 1 inserted `49` records (`0` failed); Run 2 skipped all `49` (`0` inserted, `0` updated, `0` failed); fresh `GraphService(use_database=True)` reconstructed `19` nodes and `21` edges (`database_backed=True`).
- **PostgreSQL Runtime Status:**
  - **PASS (via SQLite integration + offline PostgreSQL DDL):** 46 database/ORM/migration/repository/seeder/restart tests pass in CI-independent offline checks.
  - **BLOCKED LOCALLY (Live PostgreSQL 16 engine):** `psql` and `docker` are not installed on this macOS machine, so live `postgres-integration` checks execute in GitHub Actions (`.github/workflows/ci.yml`) rather than locally. Never run test migrations against remote Supabase without explicit authorization (`TEST_DATABASE_URL` excluded cleanly).
