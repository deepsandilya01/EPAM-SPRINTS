# PROJECT ARCHITECTURE — EPAM PHOTON / RE:Flow

**Platform:** RE:Flow — Multi-Tier Supply Chain Graph, Disruption Simulation & Recovery Engine  
**Stack:** Next.js 15 (React 19, TypeScript, Tailwind CSS, Redux Toolkit, D3 v7) + Python FastAPI + NetworkX + Google OR-Tools CP-SAT + SQLAlchemy 2.x + PostgreSQL / Alembic

---

## 1. End-to-End Dependency Map

```text
Frontend UI (Next.js App Router: /dashboard, /overview, /simulation, /recovery, /import, /settings)
  │  Redux Toolkit slices (`dashboardSlice`, `simulationSlice`, `recoverySlice`, `importSlice`)
  ▼
API Client Layer (`frontend/src/shared/services/api/axiosInstance.ts` + feature `*Api.ts`)
  │  HTTP JSON / Multipart FormData (`/api/v1/*`, same-origin proxy or `NEXT_PUBLIC_API_BASE_URL`)
  ▼
FastAPI Router & Endpoints (`backend/app/api/v1/router.py` -> `endpoints/*`)
  │  Pydantic v2 request/response validation (`backend/app/schemas/*`)
  ▼
Service Layer (`backend/app/services/`)
  ├── GraphService           ──► domain/graph/ (builder, operations, traversal, db_loader) + domain/validation/
  ├── GraphDataService       ──► SQLAlchemy Repositories -> PostgreSQL (or JSON fallback)
  ├── SimulationService      ──► domain/simulation/ (events, ripple, inventory, stockout, intervention)
  ├── RecoveryService        ──► domain/recovery/ (feasibility, OR-Tools optimizer, ranking)
  ├── ImportService          ──► domain/importing/ (parser, normalizer, validator) + database/import_persistence.py
  ├── ValidationService      ──► domain/validation/
  └── BenchmarkService       ──► benchmarks/
  ▼
Repository & Database Layer (`backend/app/database/`)
  ├── 14 SQLAlchemy 2.x ORM Models (`models/`)
  ├── 6 Domain Repositories + BaseRepository (`repositories/`)
  ├── Transactional Import Persistence (`import_persistence.py`, PG advisory lock `734601`)
  └── Alembic Migrations (`alembic/versions/0001`, `0002`)
```

---

## 2. Sprint 1–3 Integrated Data Flow

1. **Sprint 1 — Supply Chain Graph Foundation**
   - `GraphService` boots from PostgreSQL (`GraphDataService.load_scenario`) when `DATABASE_URL` is configured and populated, or falls back to `backend/app/data/datasets/scenario_dataset.json` (19 nodes, 21 directed edges).
   - 4-tier DAG: `supplier` → `part` (`SUPPLIES`), `part` → `product` (`USED_IN`), `product` → `order` (`FULFILLS`).
   - Supports BFS downstream reachability (`<10 ms` SLA), cascading impact preview, node deletion with snapshot-based undo, reset, and cookie-backed session state synchronization.

2. **Sprint 2 — Temporal Simulation & Disruption Propagation**
   - `SimulationService` consumes the live `GraphService` NetworkX DiGraph and scenario metadata.
   - 5-stage pipeline (`<25 ms` SLA): `DisruptionEvent` → downstream ripple BFS → hourly inventory depletion (`0..72h`) for the earliest stockout part (`PART-05` at `8.0h` for `SUP-01` 8h benchmark) → order deadline breach detection (`ORD-01`, `ORD-02`) → intervention window ($\Delta T = T_{\text{stockout}} - T_{\text{current}} - t_{\text{recovery}} = +3.0\text{h}$, `FEASIBLE`).

3. **Sprint 3 — Recovery Optimization & Transactional Data Import**
   - `RecoveryService` resolves disruption context from `SimulationService` (or explicit request parameters), extracts alternate supplier options (merging `recovery_options` with live `SUPPLIES` edges), applies hard feasibility constraints (`NO_AVAILABLE_STOCK`, `ARRIVAL_AFTER_STOCKOUT`, `DEADLINE_CONSTRAINT`), runs Google OR-Tools CP-SAT order allocation (`domain/recovery/optimizer.py`), and ranks feasible options with `domain/recovery/ranking.py`.
   - `ImportService` stages `.csv`/`.xlsx` files (`MAX_UPLOAD_BYTES = 10 MB`), runs header/field/uniqueness/foreign-key/DAG validation (separating `BLOCKING` errors from `WARNING` items), generates impact previews, executes atomic `UPDATE` or confirmed scoped `REPLACE` (persisting to PostgreSQL via `execute_transactional_import` when `DATABASE_URL` is set), and atomically refreshes `GraphService` (`db_loader.records_to_raw_graph_dict`) and `SimulationService` only after commit succeeds.

---

## 3. Frontend Architecture (`frontend/src/`)

- **Routing (`src/app/`):** App Router pages (`/`, `/dashboard`, `/overview`, `/simulation`, `/recovery`, `/import`, `/settings`), supporting both Node.js server mode (`next start` with internal `/api/*` rewrites via `BACKEND_INTERNAL_URL`) and static SPA export (`NEXT_EXPORT=true` served by FastAPI `frontend/out`).
- **Layout (`src/shared/components/`):** `AppShell`, `Sidebar` (collapsible desktop + mobile drawer), `TopNav` (live backend status badge, node/edge/state telemetry, sync action), `Card`, `Badge`, `EmptyState`, `ErrorBoundary`.
- **Feature Modules (`src/features/`):**
  - `dashboard/`: `DashboardPage`, `OverviewPage`, D3 `SupplyChainGraph`, `dashboardApi`, `dashboardSlice`.
  - `simulation/`: `SimulationPage`, `DisruptionForm` (dynamically populated from live graph suppliers), D3 `InventoryDepletionChart`, `TimelineScrubber`, `InterventionGauge`, `AffectedOrdersTable`.
  - `recovery/`: `RecoveryPage` (live simulation context or direct graph supplier selector + weight presets), `RecoveryComparisonCards`, `RecoveryOptionsTable`, `recoveryApi`, `recoverySlice`.
  - `importing/`: `ImportPage`, `FileUploadDropzone` (+ CSV template downloads), `ImportPreviewTable`, `ImportModeModal` (Update / confirmed scoped Replace), `ImportHistoryTable`.
  - `settings/`: `SettingsPage` (runtime API base URL override + Redux reset controls).
