# RE:Flow — Supply Chain Decision, Ripple & Recovery Intelligence System

**RE:Flow** is a proactive supply-chain decision-intelligence platform that maps multi-tier supply topologies (`Suppliers → Materials → Products → Orders`), simulates downstream disruption ripples and hourly stock depletion, predicts order commitment breaches, computes remaining intervention windows ($\Delta T$), and provides a PostgreSQL persistence foundation via SQLAlchemy 2.x and Alembic.

---

## Key Capabilities

### Implemented
- **Multi-Tier Supply Network Graph:** Builds and validates a 4-tier Directed Acyclic Graph (DAG) in NetworkX (`19` canonical nodes, `21` edges) with BFS downstream reachability and blast-radius previews.
- **Temporal Disruption Simulation:** Executes a 5-stage deterministic simulation pipeline (`< 25 ms` SLA): disruption event validation, cycle-safe BFS ripple propagation, 73-hour (`0..72`) inventory depletion, stockout/order-breach prediction, and intervention window ($\Delta T$) calculation.
- **OR-Tools Recovery Action Engine:** Generates, validates against feasibility constraints (`backend/app/recovery/feasibility.py`), optimizes via Google OR-Tools CP-SAT (`backend/app/recovery/optimizer.py`), and ranks recovery options (`/api/recovery/*`, `/recovery` UI).
- **CSV / `.xlsx` Data Import & Graph Refresh:** Supports template parsing, normalization, blocking vs warning validation, preview, transactional `Update` / scoped `Replace` execution, audit history, and post-commit NetworkX graph refresh (`/api/import/*`, `/import` UI).
- **PostgreSQL Persistence Foundation:** Implements SQLAlchemy 2.x ORM models (`14` application tables), Psycopg 3 driver support, Alembic versioned migrations (`0001` baseline, `0002` MVP schema), an idempotent JSON-to-PostgreSQL scenario seeder (`49` domain records), typed CRUD repositories, transactional `Replace`/`Update` import persistence, and `GET /api/health/db`.
- **Interactive Web Dashboard:** Next.js App Router UI with supply-chain DAG visualization, disruption parameter controls, depletion charts, timeline scrubber, intervention gauge, recovery engine comparison, and CSV/XLSX data import workflow.

### Runtime Configuration Note
- **Optional PostgreSQL Mode:** When `DATABASE_URL` is configured, `GraphService` and `ImportService` persist and load relational data via PostgreSQL (`execute_transactional_import`); when `DATABASE_URL` is unset, the backend operates cleanly against `scenario_dataset.json` and the in-memory NetworkX `DiGraph`.

---

## Technology Stack

| Layer | Technology | Responsibility |
|---|---|---|
| Frontend | Next.js 15, React 19, TypeScript, Tailwind CSS, Redux Toolkit, D3.js | Supply-chain visualization, simulation controls, recovery comparison, and data import (`frontend/`) |
| Backend API | Python 3.11+, FastAPI, Uvicorn, Pydantic v2 | REST API endpoints, validation schemas, and service orchestration (`backend/app/`) |
| Recovery Optimization | Google OR-Tools (`cp_model`) | Constrained order allocation, feasibility checks, and weighted recovery ranking |
| Graph Engine | NetworkX | In-memory DAG traversal, acyclicity checks, and ripple computation |
| Persistence & ORM | PostgreSQL (Local & Supabase), SQLAlchemy 2.x, Psycopg 3 (`psycopg[binary]`) | Relational source of truth, engine/session management, CRUD repositories, and atomic transactions |
| Migrations | Alembic | Schema versioning, offline DDL generation, and isolated local/test/Supabase target routing |
| Quality & Testing | Pytest, Ruff | Unit, API, migration, repository, seeder, and transactional import test suites + linting |
| Deployment | Docker, Render | Unified multi-stage container serving FastAPI and static Next.js export |

---

## Project Structure

```text
EPAM-SPRINTS/
├── alembic/                         # Alembic environment & versioned migrations (0001, 0002)
├── alembic.ini                      # Alembic configuration (resolves URL dynamically from env)
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI entrypoint, CORS middleware & engine lifespan disposal
│   │   ├── api/                     # Unified /api router and endpoint route modules
│   │   ├── benchmarks/              # Graph & traversal benchmark utilities
│   │   ├── core/                    # Environment settings, domain constants & exceptions
│   │   ├── data/                    # JSON dataset loader & canonical scenario_dataset.json
│   │   ├── database/                # PostgreSQL engine, Base, session, 14 ORM models, seeds, repos & import persistence
│   │   ├── graph/                   # NetworkX DiGraph builder, snapshots & BFS traversal
│   │   ├── models/                  # In-memory domain dataclasses & Pydantic simulation models
│   │   ├── schemas/                 # FastAPI Pydantic request/response schemas
│   │   ├── services/                # GraphService, SimulationService, ValidationService, BenchmarkService
│   │   ├── simulation/              # Disruption events, ripple, depletion, stockout & intervention engine
│   │   └── validation/              # Structural DAG & JSON dataset validation
│   └── tests/
│       ├── unit/                    # Unit tests (foundation, ORM models, Alembic targets, graph, simulation)
│       └── integration/             # Integration tests (API, migrations, seeder, repositories, import, E2E)
├── docs/                            # Technical reference, setup & testing documentation
├── frontend/                        # Next.js 15 TypeScript application
├── scripts/                         # Local helper scripts (demo_simulation.py, validate_graph.py, run_benchmarks.py)
├── .env.example                     # Safe environment-variable template (no real credentials)
├── pyproject.toml                   # Pytest pythonpath/markers, Ruff, and project dependency metadata
└── requirements.txt                 # Python backend dependencies
```

---

## Database Implementation Overview

RE:Flow implements a complete PostgreSQL database foundation under [backend/app/database/](backend/app/database/__init__.py) and [alembic/](alembic/env.py):

- **Connection & Session Lifecycle:** [connection.py](backend/app/database/connection.py) normalizes PostgreSQL URLs to `postgresql+psycopg://`, enforces `sslmode=require` on non-local hosts, masks credentials in logs, and initializes a lazy singleton engine with `pool_pre_ping=True`. [session.py](backend/app/database/session.py) provides FastAPI's `get_db()` dependency and script-level `session_scope()`, while [main.py](backend/app/main.py) disposes the engine on shutdown.
- **Relational Schema & ORM Models:** [base.py](backend/app/database/base.py) defines deterministic `NAMING_CONVENTION` metadata shared across `14` SQLAlchemy 2.x models in [backend/app/database/models/](backend/app/database/models/__init__.py): `suppliers`, `materials`, `supplier_materials`, `products`, `boms`, `bom_items`, `warehouses`, `inventory`, `customers`, `orders`, `order_lines`, `production_units`, `import_jobs`, and `import_errors`.
- **Alembic Migrations:** Revisions `0001` and `0002` live in [alembic/versions/](alembic/versions/0002_create_supply_chain_mvp_tables.py), with explicit environment-target safeguards (`local` default, `test`, `supabase`) in [env.py](alembic/env.py).
- **Scenario Seeder:** [scenario_seeder.py](backend/app/database/seeds/scenario_seeder.py) idempotently seeds `49` relational records from [scenario_dataset.json](backend/app/data/datasets/scenario_dataset.json) while keeping `warehouses`, `inventory`, and `production_units` empty (`0` rows) and preserving JSON `metadata` and `simulation` blocks.
- **Repositories & Transactional Import Persistence:** [backend/app/database/repositories/](backend/app/database/repositories/__init__.py) provides CRUD, pagination, eager loading, and constraint-safe error translation, while [import_persistence.py](backend/app/database/import_persistence.py) implements atomic `Replace` and `Update` import execution with durable `import_jobs` / `import_errors` audit tracking.
- **Database Health Check:** `GET /api/health/db` verifies live PostgreSQL connectivity via `SELECT 1` without exposing credentials.

See [Database Implementation Reference](docs/DATABASE_IMPLEMENTATION.md) and [Database Setup & Testing Guide](docs/DATABASE_SETUP_AND_TESTING.md) for complete technical details.

---

## Prerequisites

- **Python:** `3.11+`
- **Node.js & npm:** Node.js `20+`
- **PostgreSQL:** Local PostgreSQL (`15+` recommended) for local development/testing, and/or a Supabase PostgreSQL project

---

## Installation & Setup (Windows PowerShell)

1. **Clone the repository and create the virtual environment:**
   ```powershell
   git clone <repository-url>
   cd EPAM-SPRINTS
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install backend dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

3. **Install frontend dependencies:**
   ```powershell
   cd frontend
   npm install
   Copy-Item .env.local.example .env.local
   cd ..
   ```
   *(Update `frontend/.env.local` to `NEXT_PUBLIC_API_BASE_URL=http://localhost:5050` if running uvicorn on port `5050`.)*

4. **Configure environment variables:**
   ```powershell
   Copy-Item .env.example .env
   ```
   Set `DATABASE_URL` (local dev), `TEST_DATABASE_URL` (isolated local test DB), and optionally `SUPABASE_DATABASE_URL` (remote Supabase) in `.env`. Never commit `.env`.

5. **Create local PostgreSQL databases (`reflow_db` and `reflow_test_db`):**
   Ensure PostgreSQL is running on `localhost:5432` and both databases exist for your configured user.

6. **Apply database migrations locally:**
   ```powershell
   .\.venv\Scripts\alembic upgrade head
   .\.venv\Scripts\alembic current
   ```

7. **Run the canonical scenario seeder locally (optional):**
   ```powershell
   .\.venv\Scripts\python -c "from backend.app.database.seeds import run_scenario_seed; print(run_scenario_seed().to_dict()['totals'])"
   ```

8. **Start the FastAPI backend:**
   ```powershell
   .\.venv\Scripts\python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 5050 --reload
   ```
   API documentation is available at `http://127.0.0.1:5050/docs`.

9. **Start the Next.js frontend (in a second terminal):**
   ```powershell
   cd frontend
   npm run dev
   ```
   Frontend UI runs at `http://localhost:3000`.

---

## Environment Variables

| Variable | Target | Purpose |
|---|---|---|
| `DATABASE_URL` | Local PostgreSQL (`reflow_db`) | Default backend application connection and default Alembic (`local`) migration target. |
| `TEST_DATABASE_URL` | Local test PostgreSQL (`reflow_test_db`) | Dedicated isolated database for live PostgreSQL integration tests; blocked from pointing to Supabase. |
| `SUPABASE_DATABASE_URL` | Remote Supabase PostgreSQL | Remote cloud target used strictly when `ALEMBIC_TARGET=supabase` or `alembic -x target=supabase` is specified. |

Additional optional runtime tuning variables in [.env.example](.env.example): `PORT`, `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT`, `DB_POOL_RECYCLE`, and `DB_ECHO`. Never commit real credentials or place database variables inside `frontend/.env.local`.

---

## Database Health Check

The API exposes `GET /api/health/db` (defined in [health.py](backend/app/api/routes/health.py)) alongside the existing graph health endpoint (`GET /api/health`):

- **Success (`200 OK`):**
  ```json
  {
    "status": "healthy",
    "database": "postgresql",
    "driver": "psycopg",
    "connected": true
  }
  ```
- **Failure / Unconfigured (`503 Service Unavailable`):** Returns `{"status": "unhealthy", "database": "postgresql", "connected": false, "error_code": "...", "error": "..."}` with sanitized messages that never expose connection strings or passwords.

---

## Testing & Quality Checks

```powershell
# Full backend & database test suite (234 tests)
.\.venv\Scripts\python -m pytest backend/tests -v

# Database-focused unit & integration tests only
.\.venv\Scripts\python -m pytest backend/tests/unit/test_database_foundation.py backend/tests/unit/test_orm_models.py backend/tests/unit/test_alembic_target_selection.py backend/tests/integration/test_migrations.py backend/tests/integration/test_scenario_seeder.py backend/tests/integration/test_repositories.py backend/tests/integration/test_import_persistence.py backend/tests/integration/test_phase8_db_e2e.py -v

# Backend linter
.\.venv\Scripts\ruff check backend alembic

# Frontend typecheck & lint
cd frontend
npm run typecheck
npm run lint
```

---

## Documentation References

- [Database Implementation Reference](docs/DATABASE_IMPLEMENTATION.md) — SQLAlchemy 2.x foundation, 14-table schema, ER diagram, Alembic revisions, scenario seeder, repositories, transactional import persistence, and health checks.
- [Database Setup & Testing Guide](docs/DATABASE_SETUP_AND_TESTING.md) — Local PostgreSQL & Supabase configuration, target separation, schema verification, troubleshooting, and automated test verification.
- [Frontend README](frontend/README.md) — Next.js UI folder layout, routes, and frontend environment setup.
- [Architecture Gap Analysis & Roadmap](docs/ARCHITECTURE_GAP_ANALYSIS_AND_ROADMAP.md) — Historical architectural baseline and gap analysis.

---

## Current Implementation Status

| Capability | Status | Notes |
|---|---|---|
| NetworkX DAG & 5-stage disruption simulation API | **Implemented** | Active on JSON dataset (`scenario_dataset.json`) and canonical benchmark endpoints |
| PostgreSQL foundation, 14 ORM models & Alembic `0001`/`0002` | **Implemented** | Applied and verified on both local PostgreSQL (`reflow_db`) and Supabase (`0002` head) |
| Idempotent scenario seeder, CRUD repositories & transactional import persistence | **Implemented** | Verified on local SQLite, local PostgreSQL (`234` backend tests), and canonical Supabase seed (`49` domain rows, idempotent) |
| Live FastAPI graph/import/recovery DB route integration | **Pending** | Existing live routes still read JSON/NetworkX until API & graph-refresh wiring completes |

---

## Unified Render Deployment (Single Docker Web Service)

The root [Dockerfile](Dockerfile) and [render.yaml](render.yaml) build and serve both the static Next.js export (`frontend/out/`) and FastAPI backend from one container (`uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-10000}`), checked via `GET /health`.
