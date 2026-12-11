# RE:Flow — Local PostgreSQL, Supabase Setup & Testing Guide

This guide covers environment configuration, local PostgreSQL setup, Supabase PostgreSQL migration/verification, troubleshooting, and automated database testing on Windows PowerShell.

---

## 1. Environment Variable Separation

Configure three separate database connection variables inside repository-root `.env` (gitignored; use [`.env.example`](../.env.example) as the template):

| Variable | Target Database | Purpose |
|---|---|---|
| `DATABASE_URL` | Local PostgreSQL (`reflow_db`) | Default runtime database and default Alembic (`local`) target. Blocked from targeting `.supabase.` hosts by default. |
| `TEST_DATABASE_URL` | Isolated test PostgreSQL (`reflow_test_db`) | Live PostgreSQL migration and E2E integration tests. Blocked from targeting `.supabase.` hosts. |
| `SUPABASE_DATABASE_URL` | Remote Supabase PostgreSQL (`postgres`) | Remote cloud database used explicitly when `-x target=supabase` or `ALEMBIC_TARGET=supabase` is provided. |

Example template (placeholders only — never commit real credentials):
```env
DATABASE_URL=postgresql+psycopg://reflow_user:password@localhost:5432/reflow_db
TEST_DATABASE_URL=postgresql+psycopg://reflow_user:password@localhost:5432/reflow_test_db
SUPABASE_DATABASE_URL=postgresql+psycopg://postgres.<project_ref>:<url_encoded_password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
```

---

## 2. Local PostgreSQL Setup & Validation

1. Install PostgreSQL locally (`15+`) listening on `localhost:5432`.
2. Create the application role and two isolated databases (`reflow_db` and `reflow_test_db`).
3. Populate `DATABASE_URL` and `TEST_DATABASE_URL` in `.env`.
4. Apply migrations and verify connectivity in PowerShell:
   ```powershell
   .\.venv\Scripts\alembic upgrade head
   .\.venv\Scripts\alembic current
   .\.venv\Scripts\python -c "from backend.app.database import verify_database_connection; print(verify_database_connection())"
   ```
   Expected result: `0002 (head)` and `{'connected': True, 'dialect': 'postgresql', 'driver': 'psycopg'}`.

---

## 3. Supabase PostgreSQL Configuration & Migration

### Connection & SSL Requirements
- Copy the IPv4 **Session Pooler** URI (port `5432`) from Supabase into `SUPABASE_DATABASE_URL`.
- If the database password contains special characters (`@`, `#`, `?`, `/`), percent-encode them (`@` → `%40`, `#` → `%23`, `?` → `%3F`) so URL parsers do not misinterpret the host.
- `normalize_database_url()` automatically normalizes the scheme to `postgresql+psycopg://` and enforces `sslmode=require` on remote hosts.
- When connecting through Supabase's Supavisor pooler (`5432`), Psycopg uses TLS (`ssl_in_use = True`) for the client-to-pooler connection, while PostgreSQL's internal `pg_stat_ssl` view may report `False` for the internal pooler-to-server hop.

### Preflight, Migration & Schema Verification Commands
Always use the explicit `supabase` target (`-x target=supabase`) and never run `alembic downgrade` against Supabase:
```powershell
# 1. Confirm expected migration head
.\.venv\Scripts\alembic -x target=supabase heads

# 2. Apply migrations (0001 -> 0002)
.\.venv\Scripts\alembic -x target=supabase upgrade head

# 3. Verify applied revision and zero metadata drift
.\.venv\Scripts\alembic -x target=supabase current
.\.venv\Scripts\alembic -x target=supabase check

# 4. Read-only connectivity verification
.\.venv\Scripts\python -c "from backend.app.core.config import get_supabase_database_url; from backend.app.database import get_engine, verify_database_connection, reset_engine; eng = get_engine(get_supabase_database_url()); print(verify_database_connection(engine=eng)); reset_engine()"
```

### Verified Environment State
- **Local PostgreSQL (`DATABASE_URL` → `reflow_db`):** Configured, connected, migrated (`0002`), and verified locally.
- **Test PostgreSQL (`TEST_DATABASE_URL` → `reflow_test_db`):** Configured, connected, and verified by live PostgreSQL integration tests.
- **Supabase PostgreSQL (`SUPABASE_DATABASE_URL` → `postgres`):** Connection verified (`PostgreSQL 17.12`, client TLS active), migrations `0001` → `0002 (head)` applied, `alembic -x target=supabase check` passed with zero drift, all `14` application tables (`+ alembic_version`) confirmed present, and canonical scenario dataset seeded idempotently (`49` domain records inserted on run 1, `49` skipped on run 2; `warehouses`/`inventory`/`production_units` empty at `0` rows).

---

## 4. Scenario Seeder Procedure (Authorization Required for Remote)

To seed the canonical `19`-node / `21`-edge dataset (`49` relational rows) locally:
```powershell
.\.venv\Scripts\python -c "from backend.app.database.seeds import run_scenario_seed; print(run_scenario_seed().to_dict()['totals'])"
```

When explicitly authorized to seed remote Supabase:
```powershell
.\.venv\Scripts\python -c "from backend.app.core.config import get_supabase_database_url; from backend.app.database import get_engine, reset_engine; from backend.app.database.seeds import run_scenario_seed; eng = get_engine(get_supabase_database_url()); r = run_scenario_seed(engine=eng); print(r.to_dict()['totals'], r.relationship_check); reset_engine()"
```

---

## 5. Automated Database & Regression Testing

Pytest test modules covering the persistence layer:

| Test File | Scope Verified |
|---|---|
| [`test_database_foundation.py`](../backend/tests/unit/test_database_foundation.py) | URL normalization, SSL enforcement, password masking, missing/invalid config errors, lazy engine caching, `get_db()` cleanup/rollback, Alembic discovery, `/api/health` & `/api/health/db` |
| [`test_alembic_target_selection.py`](../backend/tests/unit/test_alembic_target_selection.py) | Separate `DATABASE_URL`/`TEST_DATABASE_URL`/`SUPABASE_DATABASE_URL` helpers, target safeguards, blocking `downgrade` on Supabase |
| [`test_orm_models.py`](../backend/tests/unit/test_orm_models.py) | Metadata registration of all `14` tables, single-active-BOM enforcement, non-polymorphic inventory XOR & unique checks, `OrderLine` priority/commitment fallbacks, master FK `RESTRICT` protection |
| [`test_migrations.py`](../backend/tests/integration/test_migrations.py) | Revision `0001 -> 0002` graph, PostgreSQL offline `--sql` DDL, SQLite `upgrade`/`downgrade`, live `TEST_DATABASE_URL` PostgreSQL migration test |
| [`test_scenario_seeder.py`](../backend/tests/integration/test_scenario_seeder.py) | Field mapping audit, `49`-row canonical seed, empty `warehouses`/`inventory`/`production_units`, idempotent skip on rerun, selective update, mid-transaction rollback, Sprint 2 simulation parity |
| [`test_repositories.py`](../backend/tests/integration/test_repositories.py) | CRUD, bounded pagination, eager relationship loading, duplicate rejection, active BOM switching, inventory XOR checks, collision-resistant `derive_customer_code()`, caller-owned rollback |
| [`test_import_persistence.py`](../backend/tests/integration/test_import_persistence.py) | `Update` upserts/idempotency, `Replace` confirmation & scope isolation, mid-transaction `Replace`/`Update` rollback, durable `import_jobs` & `import_errors` persistence |
| [`test_phase8_db_e2e.py`](../backend/tests/integration/test_phase8_db_e2e.py) | Normalized multi-entity payloads, post-commit NetworkX refresh gating, 4-thread concurrency serialization, FastAPI `Depends(get_db)`, live `TEST_DATABASE_URL` PostgreSQL E2E lifecycle |

### Running Tests & Checks
```powershell
.\.venv\Scripts\python -m pytest backend/tests -v
.\.venv\Scripts\ruff check backend alembic
git diff --check
```

Observed results: **`234 passed, 0 failed`** (`backend/tests`), **`All checks passed!`** (`ruff`), and clean `git diff --check`. Local `TEST_DATABASE_URL` targets `reflow_test_db` and never executes destructive tests against Supabase.

---

## 6. Troubleshooting

- **`failed to resolve host '...pooler.supabase.com': getaddrinfo failed`:** Usually caused by an unencoded `@` inside the password in `.env` when using raw SQLAlchemy `create_engine()`, or offline network access. Percent-encode `@` as `%40` or route through `normalize_database_url()`.
- **`Use ALEMBIC_TARGET=supabase` error:** Default `alembic` commands guard against `.supabase.` hosts in `DATABASE_URL`. Keep `DATABASE_URL` local and pass `-x target=supabase`.
- **`Destructive alembic downgrade operations are blocked`:** Intended safety guard preventing accidental schema drops on Supabase.
- **`GET /api/health/db` returns `503`:** Verify `DATABASE_URL` in `.env`, confirm PostgreSQL is running, or check network connectivity. Existing `/api/health` remains `200` regardless of database status.
