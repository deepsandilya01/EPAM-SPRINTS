# RE:Flow Sprint 3 PostgreSQL Runtime Integration Report

## 1. Overview & Architecture Flow

PostgreSQL is the persistent source of truth for RE:Flow, while NetworkX remains the in-memory graph computation layer inside the existing modular-monolith architecture:

```text
PostgreSQL (Local / Supabase)
  → SQLAlchemy 2.x Repositories (eager-loaded queries)
  → GraphDataService (backend/app/services/graph_data_service.py)
  → SupplyChainGraph / build_graph() (backend/app/graph/builder.py)
  → GraphService (backend/app/services/graph_service.py)
  → SimulationService / ValidationService / BenchmarkService
  → FastAPI Routes (/api/*) → Next.js Frontend
```

JSON fixtures (`backend/app/data/datasets/scenario_dataset.json`, `sample_scenario.json`) are preserved for isolated unit testing, benchmark determinism, JSON seeding (`backend/app/database/seeds/scenario_seeder.py`), and explicit fallback when no PostgreSQL database is configured or populated.

---

## 2. Backend Changes Implemented

### 2.1 Eager-Loaded Repository Read Helpers (`backend/app/database/repositories/`)
To eliminate N+1 query patterns when reconstructing the full supply-chain graph from PostgreSQL:
- `SupplierMaterialRepository.list_with_relations()` (`network.py`): eager-loads `supplier` and `material` via `joinedload` with bounded pagination and deterministic ordering.
- `BOMRepository.list_active_with_items()` (`manufacturing.py`): filters `BOM.is_active == True` and eager-loads `product`, `items`, and `BOMItem.material`.
- `OrderRepository.list_with_details()` (`orders.py`): eager-loads `customer`, `lines`, and `OrderLine.product` ordered by `Order.order_code`.
- `ImportAuditRepository.get_latest_completed_job()` (`importing.py`): retrieves the latest completed `ImportJob` (`status == "completed"`) to restore preserved `metadata` and `simulation` parameters from `summary_json`.

### 2.2 PostgreSQL Graph Data Service (`backend/app/services/graph_data_service.py`)
- Added `GraphDataService` and `DatabaseEmptyError` (`code="DATABASE_EMPTY"`).
- Reads committed suppliers, materials, active BOMs, orders/order lines, and latest completed import/seed metadata via bounded repository queries (`_fetch_all_pages`).
- Emits the canonical scenario dictionary (`metadata`, `nodes`, `edges`, `simulation`) with schema-compatible IDs (`id`, `supplier_id`, `part_id`, `product_id`, `order_id`), numeric attributes, and deduplicated `SUPPLIES`, `USED_IN`, and `FULFILLS` edges.
- Raises `DatabaseEmptyError` cleanly when PostgreSQL is reachable but contains zero supply-chain domain rows instead of synthesizing placeholder data.

### 2.3 Graph & Simulation Service Synchronization
- `GraphService` (`backend/app/services/graph_service.py`):
  - Loads baseline scenario data from PostgreSQL first when `use_database=True` and `data_path is None`, tracking `data_source` (`"postgresql"`, `"json_fallback"`, or `"json_file"`) and `last_db_error`.
  - Falls back to `load_scenario_dataset()` only at initialization when PostgreSQL is unconfigured (`DatabaseConfigError`), unreachable (`DatabaseConnectionError` / `SQLAlchemyError`), or empty (`DatabaseEmptyError`).
  - Adds `refresh_from_database(engine=None)` to strictly reload and validate committed PostgreSQL state, updating `raw_data`, `startup_report`, `data_source`, and `self.graph` in-place (preserving module-level `GRAPH` references and clearing `undo_stack`/`history`). Any refresh failure leaves the active in-memory graph untouched.
  - Adds `get_scenario_data()` and `get_source_status()`, and updates `reset()` to reload canonical state from PostgreSQL when configured (falling back to the last loaded baseline only if the DB cannot be reached).
- `SimulationService` (`backend/app/services/simulation_service.py`):
  - Synchronizes `_graph`, `_scenario`, and `_sim_config` dynamically from `GraphService` (`get_graph()` and `get_scenario_data()`) whenever explicit `graph` or `scenario` overrides were not passed, eliminating direct JSON reads during runtime simulations.

### 2.4 FastAPI Endpoints & Configuration
- `GET /api/health` (`backend/app/api/routes/health.py`): preserves existing fields and adds `data_source` and `database_backed`.
- `GET /api/health/db` (`backend/app/api/routes/health.py`): verifies live PostgreSQL dialect, Psycopg 3 driver, and connectivity without exposing credentials.
- `POST /api/graph/refresh` (`backend/app/api/routes/graph.py`): triggers `graph_service.refresh_from_database()`, returning `200` on success, `409` (`DATABASE_EMPTY`) when the database is empty, and `503` on configuration/connection failures while preserving the live graph.
- `.env.example`: documents `ENVIRONMENT`, `CORS_ORIGINS`, and `FRONTEND_HOST` alongside backend-only database placeholders (`DATABASE_URL`, `TEST_DATABASE_URL`, `SUPABASE_DATABASE_URL`).

---

## 3. Verified Implementation Results

### 3.1 Automated Backend Tests & Linting
- **Runtime Integration Suite (`backend/tests/integration/test_db_graph_runtime_integration.py`)**: `5 passed`
  - Empty DB raises `DatabaseEmptyError` and `GraphService` falls back safely to `json_fallback`.
  - Eager repository queries + `GraphService` DB bootstrap (`19` nodes, `21` edges, `startup_report.valid == True`) + `SimulationService` benchmark parity (`PART-05` stockout at `8.0h`, breached orders `ORD-01` & `ORD-02`, `ΔT = +3.0h` `FEASIBLE`, `< 25ms`).
  - Graph cascade delete, undo, `refresh_from_database()`, post-restart reconstruction, `reset()`, and failure preservation (`DatabaseConnectionError` leaves active 20-node graph intact).
  - FastAPI `/api/health` and `/api/graph/refresh` status codes (`200`, `409`, `503`) and graph preservation on error.
  - Live local PostgreSQL (`TEST_DATABASE_URL` = `reflow_test_db`) Alembic `downgrade base` → `upgrade head`, canonical seed (`49` records), `GraphService`, and `SimulationService` benchmark verification.
- **Complete Backend Pytest Suite (`.\.venv\Scripts\python -m pytest backend/tests -q`)**: `239 passed, 0 failed` (`20.51s`).
- **Ruff Static Check (`.\.venv\Scripts\ruff check backend alembic`)**: `All checks passed!`.
- **Git Diff Check (`git diff --check`)**: exited cleanly (`0`).

### 3.2 Live Database & Endpoint Verification
- **Local PostgreSQL (`DATABASE_URL` = `reflow_db`) via `TestClient(app)`**:
  - `GET /api/health`: `200`, `node_count: 19`, `edge_count: 21`, `data_source: "postgresql"`, `database_backed: True`.
  - `GET /api/health/db`: `200`, `database: "postgresql"`, `driver: "psycopg"`, `connected: True`.
  - `POST /api/graph/refresh`: `200`, `status: "refreshed"`, `data_source: "postgresql"`, `19` nodes, `21` edges.
  - `GET /api/validation`: `200`, `valid: True`, `mode: "baseline"`.
  - `GET /api/v1/simulation/benchmark`: `200`, `PART-05`, `stockout_hour: 8.0`, `breached_orders: ["ORD-01", "ORD-02"]`, `delta_t_hours: 3.0`, `status: "FEASIBLE"`, `execution_time_ms: 0.8976`.
  - `GET /api/benchmark/tracing`: `200`, `status: "PASS"`, `visited_count: 10`, `under_threshold: True`.
- **Supabase PostgreSQL (`SUPABASE_DATABASE_URL`, read-only verification) via `TestClient(app)`**:
  - `GET /api/health`: `200`, `node_count: 19`, `edge_count: 21`, `data_source: "postgresql"`, `database_backed: True`.
  - `GET /api/health/db`: `200`, `database: "postgresql"`, `driver: "psycopg"`, `connected: True`.
  - `POST /api/graph/refresh` (in-process `refresh_from_database()`): `refreshed`, `postgresql`, `19` nodes, `21` edges.
  - `GET /api/v1/simulation/benchmark`: `200`, `PART-05`, `8.0h`, `["ORD-01", "ORD-02"]`, `ΔT = 3.0h`, `FEASIBLE`.

### 3.3 Frontend Verification (`frontend/`)
- `npm run typecheck` (`tsc --noEmit`): passed (`0` errors).
- `npm run lint` (`next lint`): passed (`No ESLint warnings or errors`).
- `npm run build` (`next build`): failed inside the Windows sandbox with `EPERM: operation not permitted, mkdir '...\frontend\.next\types\app\overview'`, so full production bundle generation was not completed inside the sandbox.

---

## 4. Files Created / Modified
- **Created:** `backend/app/services/graph_data_service.py`
- **Created:** `backend/tests/integration/test_db_graph_runtime_integration.py`
- **Created:** `docs/SPRINT_3_POSTGRESQL_INTEGRATION_REPORT.md`
- **Modified:** `backend/app/database/repositories/network.py`, `manufacturing.py`, `orders.py`, `importing.py`
- **Modified:** `backend/app/services/graph_service.py`, `simulation_service.py`
- **Modified:** `backend/app/api/routes/health.py`, `graph.py`
- **Modified:** `.env.example`
