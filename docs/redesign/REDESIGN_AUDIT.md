# RE:Flow — Phase 1 Complete Repository & Functionality Audit

**Audit Scope:** Read-Only Baseline Audit (Phase 1 of 6)  
**Repository:** `EPAM-SPRINTS` (RE:Flow — Team PHOTON)  
**Git Branch:** `main`  
**Audit Commit SHA:** `c2beac9acd729b12d9854ee66c42c5301d24f1ba`  
**Audit Date:** 2026-12-17  

> **Status Legend (used throughout all Phase 1 deliverables):**
> - `VERIFIED`: Confirmed directly in source code or via successful execution during this audit.
> - `PARTIALLY VERIFIED`: Implementation evidence exists in source code, but runtime execution could not be completed locally (e.g., PostgreSQL/Alembic dependencies absent on host).
> - `UNVERIFIED`: Insufficient evidence or not executed (e.g., live browser UI rendering, live PostgreSQL/Docker smoke tests).
> - `BROKEN`: Confirmed malfunction or tracked failing contract (`DEF-01`).
> - `PROPOSED`: Future design or architectural recommendation for Phases 2–6.

---

## 1. Repository Overview

RE:Flow is a multi-tier supply-chain intelligence, temporal disruption simulation, OR-Tools recovery optimization, and CSV/XLSX relational data import platform.

Top-level layout (`VERIFIED`):
- [backend/](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/backend/) — FastAPI REST service, NetworkX DAG engine, 5-stage simulation pipeline, Google OR-Tools CP-SAT recovery optimizer, CSV/XLSX import pipeline, SQLAlchemy 2.x ORM models & repositories, and pytest suites.
- [frontend/](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/) — Next.js 15 App Router UI with React 19, TypeScript, Tailwind CSS, Redux Toolkit, React Hook Form + Zod, Axios, Lucide React, and D3.js v7.
- [alembic/](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/alembic/) & [alembic.ini](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/alembic.ini) — Database migrations (`0001_initial_database_foundation`, `0002_create_supply_chain_mvp_tables`).
- [scripts/](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/scripts/) — CLI utilities (`run_local.py`, `validate_graph.py`, `demo_simulation.py`, `run_benchmarks.py`, `generate_import_templates.py`).
- [docs/](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/docs/) — Sprint documentation, architecture docs, test reports, security/DB audits.
- Deployment & CI/CD: [Dockerfile](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/Dockerfile), [docker-compose.yml](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/docker-compose.yml), [render.yaml](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/render.yaml), [.github/workflows/ci.yml](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/.github/workflows/ci.yml), [.github/workflows/cd.yml](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/.github/workflows/cd.yml).

---

## 2. Actual Technology Stack

Verified directly against [frontend/package.json](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/package.json), [pyproject.toml](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/pyproject.toml), [requirements.txt](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/requirements.txt), and local build/runtime output (`VERIFIED`):

### Frontend
| Layer | Declared Version | Observed / Notes | Status |
|---|---|---|---|
| Framework | `next: ^15.3.1` | `15.5.29` built locally; App Router, supports both Node SSR/proxy and `NEXT_EXPORT=true` static export | `VERIFIED` |
| UI Runtime | `react: ^19.0.0`, `react-dom: ^19.0.0` | Client-rendered pages (`"use client"`) | `VERIFIED` |
| Language | `typescript: ^5.8.3` | `strict: true`, `noUncheckedIndexedAccess: true`, `noImplicitAny: true` | `VERIFIED` |
| Styling | `tailwindcss: ^3.4.17`, `autoprefixer: ^10.4.21`, `postcss: ^8.5.3` | Utility classes + custom `.reflow-slider` in `globals.css`; `clsx` + `tailwind-merge` | `VERIFIED` |
| State Management | `@reduxjs/toolkit: ^2.7.0`, `react-redux: ^9.2.0` | 4 slices (`dashboard`, `simulation`, `recovery`, `importing`); no persistence middleware | `VERIFIED` |
| Forms & Validation | `react-hook-form: ^7.56.1`, `@hookform/resolvers: ^5.0.1`, `zod: ^3.24.2` | Used in `DisruptionForm.tsx` via `simulationSchema.ts` | `VERIFIED` |
| Visualization | `d3: ^7.9.0`, `@types/d3: ^7.4.3` | Direct SVG DOM manipulation inside `useEffect` in `SupplyChainGraph` and `InventoryDepletionChart` | `VERIFIED` |
| HTTP Client | `axios: ^1.8.4` | Centralized `axiosInstance` with runtime `setApiBaseUrl` override | `VERIFIED` |
| Icons | `lucide-react: ^0.487.0` | Consistent icon set across nav, cards, badges, tables | `VERIFIED` |
| Linting | `eslint: ^9.24.0`, `eslint-config-next: ^15.3.1` | `next lint` passes (with Next.js 16 deprecation notice) | `VERIFIED` |
| Frontend Test Runner | None | Zero test runner packages and zero `*.test.*` / `*.spec.*` files in `frontend/src` | `VERIFIED` |

### Backend & Persistence
| Layer | Declared (`pyproject.toml` / `requirements.txt`) | Host Environment Observed | Status |
|---|---|---|---|
| Python Runtime | `>=3.11` (`Dockerfile`: `python:3.11-slim`, CI: `3.11`) | Windows host has `Python 3.14.5`; prior docs note macOS `.venv` `3.9.6` | `VERIFIED` |
| Web Framework | `fastapi>=0.110.0`, `uvicorn[standard]>=0.28.0`, `python-multipart>=0.0.9` | Installed: `fastapi 0.142.2`, `uvicorn 0.54.0` | `VERIFIED` |
| Graph Engine | `networkx>=3.2.1` | Installed: `networkx 3.7` | `VERIFIED` |
| Optimization | `ortools>=9.10.4067,<10` | Installed: `ortools 9.15.6755` (CP-SAT `cp_model`), with pure-Python fallback in `recovery_service.py` if `ortools` missing | `VERIFIED` |
| Validation / Models | `pydantic>=2.6.0` | Installed: `pydantic 2.13.5` | `VERIFIED` |
| Spreadsheets | `openpyxl>=3.1.0` | Installed: `openpyxl 3.1.5` | `VERIFIED` |
| ORM / DB | `sqlalchemy>=2.0.30`, `psycopg[binary]>=3.1.18`, `alembic>=1.13.1` | `SQLAlchemy 2.0.54` installed; **`alembic` and `psycopg` NOT installed on host Python 3.14.5** | `PARTIALLY VERIFIED` |
| Testing & Lint | `pytest>=8.0.0`, `ruff>=0.3.0`, `httpx>=0.27.0` | Installed: `pytest 9.2.0`, `ruff 0.17.6`, `httpx 0.28.1` | `VERIFIED` |

---

## 3. Application Architecture

### Deployment & Networking Topologies (`VERIFIED`)
1. **Local Development**: Next.js dev server on `:3000` calls FastAPI on `:5001` via `resolveApiBaseUrl()` auto-detecting `localhost:3000` (`frontend/src/shared/utils/constants.ts`) or `NEXT_PUBLIC_API_BASE_URL`.
2. **Multi-Container Docker Compose**: `frontend` (`:3000`) runs `next start` with `BACKEND_INTERNAL_URL=http://backend:5001` rewriting `/api/:path*` and `/health` internally (`next.config.ts`).
3. **Unified Single Container (Render / `Dockerfile` default `unified` target)**: `NEXT_EXPORT=true` exports static HTML/JS/RSC `.txt` files into `frontend/out/`, and `backend/app/main.py` serves `/`, `/dashboard`, `/simulation`, `/recovery`, `/import`, `/settings`, `/overview`, `/_next/*`, and `*.txt` RSC payloads alongside `/api/v1/*` on port `10000`.

### Frontend Architecture (`VERIFIED`)
- **Shell**: `RootLayout` (`app/layout.tsx`) wraps `<Providers>` (Redux `store` + React `ErrorBoundary`) and `<AppShell>` (`useBackendSync` + collapsible `Sidebar` + sticky `TopNav`).
- **State**: 4 Redux Toolkit slices (`dashboard`, `simulation`, `recovery`, `importing`). `useBackendSync` runs on shell mount to fetch `/api/v1/health` and `/api/v1/graph` once (`hasLoadedGraph` guard).
- **Auth**: **No authentication or authorization** exists anywhere in frontend or backend (`VERIFIED`).

### Backend Service & Persistence Architecture (`VERIFIED`)
- **Dual-prefix API Router** (`backend/app/api/v1/router.py`): Mounts all endpoint modules under `/api/v1` and unversioned `/api` (with `include_in_schema=False`).
- **State & Storage Modes**:
  - **PostgreSQL mode** (`DATABASE_URL` configured & populated): `GraphDataService` loads 14 SQLAlchemy ORM tables via repositories; `import_persistence.py` commits imports atomically using PostgreSQL advisory lock `734601`.
  - **JSON Fallback / In-Memory mode** (`DATABASE_URL` unset or DB empty/unavailable): `GraphService` loads `backend/app/data/datasets/scenario_dataset.json` (19 nodes, 21 edges). `ImportService` maintains `_committed_store` in memory and updates `GraphService` + `SimulationService` on commit.
  - **Cookie State Sync Middleware** (`backend/app/main.py`): Reads `photon_history` cookie on `/api/*` requests and replays deletion history (`GraphService.sync_state_from_cookie`) for serverless/stateless safety. Note: `axiosInstance` does **not** set `withCredentials: true` explicitly, so same-origin works automatically while cross-origin cookie persistence (`localhost:3000` → `localhost:5001`) depends on browser default/CORS settings.

---

## 4. Route & Component Inventory

### Frontend Route Inventory (`VERIFIED`)
All 7 user routes render inside `AppShell` (`Sidebar` + `TopNav`):

| Route | App Router File | Page Component | Nav Link | Static Export (`main.py`) | Status |
|---|---|---|---|---|---|
| `/` | [app/page.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/app/page.tsx) | `AppRoutes` -> `DashboardPage` | Logo / Breadcrumb `RE:Flow` -> `/dashboard` | `GET /` (`index.html`) | `VERIFIED` |
| `/dashboard` | [app/dashboard/page.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/app/dashboard/page.tsx) | `DashboardPage` | Sidebar: "Dashboard" | `GET /dashboard` | `VERIFIED` |
| `/simulation` | [app/simulation/page.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/app/simulation/page.tsx) | `SimulationPage` | Sidebar: "Disruption Simulation" | `GET /simulation` | `VERIFIED` |
| `/recovery` | [app/recovery/page.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/app/recovery/page.tsx) | `RecoveryPage` | Sidebar: "Recovery Engine" | `GET /recovery` | `VERIFIED` |
| `/import` | [app/import/page.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/app/import/page.tsx) | `ImportPage` | Sidebar: "Data Import" | `GET /import` | `VERIFIED` |
| `/overview` | [app/overview/page.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/app/overview/page.tsx) | `OverviewPage` | Sidebar: "Supply Chain Overview" | `GET /overview` | `VERIFIED` |
| `/settings` | [app/settings/page.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/app/settings/page.tsx) | `SettingsPage` | Sidebar: "Settings" | `GET /settings` | `VERIFIED` |

**Routing Observations:**
- **No unlinked or hidden frontend routes** exist (`VERIFIED`).
- **Redundant route dispatcher**: `AppRoutes.tsx` duplicates the route table (`/simulation`, `/recovery`, `/import`, `/overview`, `/settings`, default `DashboardPage`) inside `usePathname()`, even though every route has a dedicated `app/<route>/page.tsx` file. It is only invoked via `app/page.tsx` at `/` (and as SPA fallback if static HTML falls back to `index.html`).

### Component & Module Inventory (`VERIFIED`)
Total inspected in `frontend/src/`: **7 shared UI components**, **6 feature pages**, **12 feature components**, **1 route dispatcher (`AppRoutes`)**, **1 `Providers`**, **1 `RootLayout`**, **7 route wrappers**, **4 Redux slices**, **1 selector module**, **4 API service modules**, **1 hook (`useBackendSync`)**, **1 Zod schema**, **4 type files**, **2 util files**, **1 Axios instance**, **1 store**.

| Category | Module / Component | Referenced By | Unused / Dead Code Findings |
|---|---|---|---|
| Shared UI | `AppShell`, `Sidebar`, `TopNav`, `ErrorBoundary` | `layout.tsx`, `providers.tsx` | Active |
| Shared UI | `Card` (`Card`, `CardHeader`, `CardBody`), `Badge`, `EmptyState` | All 6 feature pages | Active |
| Dashboard | `DashboardPage`, `OverviewPage`, `SupplyChainGraph`, `dashboardApi`, `dashboardSlice` | Routes `/`, `/dashboard`, `/overview` | Active |
| Simulation | `SimulationPage`, `DisruptionForm`, `InventoryDepletionChart`, `TimelineScrubber`, `InterventionGauge`, `AffectedOrdersTable`, `simulationApi`, `simulationSlice`, `simulationSelectors`, `simulationSchema` | Route `/simulation` (`InterventionGauge` also on `DashboardPage`; `selectLatestResponse` on `OverviewPage` & `RecoveryPage`) | Active |
| Recovery | `RecoveryPage`, `RecoveryComparisonCards`, `RecoveryOptionsTable`, `recoveryApi`, `recoverySlice` | Route `/recovery` | **`recoveryApi.compareRecoveryPlan()`** and `RecoveryCompareResponse` type are defined and exported but **never called anywhere in the frontend** (`VERIFIED`) |
| Importing | `ImportPage`, `FileUploadDropzone`, `ImportPreviewTable`, `ImportModeModal`, `ImportHistoryTable`, `importApi`, `importSlice` | Route `/import` | Active (`ImportModeModal` renders inline `Card` + modal confirmation dialog only for `REPLACE`) |
| Settings | `SettingsPage` | Route `/settings` | Active |

---

## 5. Complete Feature Inventory (Actual vs Proposed/Missing)

### A. Dashboard (`/`, `/dashboard` — `DashboardPage`) (`VERIFIED`)
- **Displayed Metrics (7 KPI cards, all dynamic from Redux/backend)**:
  1. `Total Suppliers` (`nodes` filtered by `supplier` + total `nodes` / `edges` count).
  2. `Affected Parts` (from `latestResponse.impact.affected_parts`, plus `critical_part.part_id`).
  3. `Affected Products` (from `latestResponse.impact.affected_products`).
  4. `Affected Orders` (`latestResponse.stockout.total_breached` + downstream order count).
  5. `Stockout Prediction` (`Hour X` or `No Stockout`, `critical_part.part_id`).
  6. `Intervention Status` (`FEASIBLE` / `CRITICAL` / `BREACHED` badge + `ΔT`).
  7. `Execution Time` (`execution_time_ms` vs `<25ms` SLA target — SLA string is static threshold `25ms`).
- **Charts / Widgets**: `InterventionGauge` (proportion bar + 4 sub-cards), `Simulation Overview` (`<dl>` summary), `Session Simulation Activity` table (last 10 runs in Redux `sessionRuns`; **client-session only** — backend is stateless for simulation history).
- **Actions**: `Restore Baseline Graph` (only visible when `connectionStatus === "connected" && supplierCount === 0`), `Run Benchmark` (`GET /api/v1/simulation/benchmark`), links to `/simulation` and `/recovery`.
- **States**: Empty states for unexecuted simulation and empty session log; inline alert banner on `graphError`; no dedicated skeleton loader for KPI cards.

### B. Supply Chain Overview / Network Explorer (`/overview` — `OverviewPage`, `SupplyChainGraph`) (`VERIFIED`)
- **Supported Entity Types**: 4 tiers (`supplier`, `part`, `product`, `order`) + 3 directed edge relations (`SUPPLIES`, `USED_IN`, `FULFILLS`).
- **Actual Graph Capabilities (`SupplyChainGraph.tsx`)**:
  - **Graph Initialization**: Fixed 4-column tiered DAG layout computed via `useMemo` + `ResizeObserver` + D3 SVG rendering.
  - **Node Selection & Downstream Traversal**: Hover tooltip; click node -> sets `selectedNode`, opens right-hand inspector panel (4 cols), calls `GET /api/v1/downstream/{node_id}` to highlight node + downstream subgraph and show reachable node badges + node metadata. Clicking SVG background clears selection.
  - **Impact Analysis Overlay**: Automatically highlights `disruptedSupplier`, `criticalPart`, `breachedOrders`, and `impactedNodes` in red/amber when `latestResponse` exists and no node is clicked.
  - **Node Deletion / Undo / Reset**: `Cascade Delete {id}` (`DELETE /api/v1/node/{node_id}`), `Undo` (`POST /api/v1/undo`), `Reset` (`POST /api/v1/reset`).
  - **Table Filtering & Search**: `OverviewPage` renders 4 tier count cards, `SupplyChainGraph`, and an entity table with tier filter buttons (`all`, `supplier`, `part`, `product`, `order`) and text search (`id`, `name`, `label`, `location`, `customer`, `product_id`).
- **Explicitly NOT Implemented in UI (`VERIFIED` absent)**:
  - **No zoom or pan** (`d3.zoom` is absent; mobile relies on horizontal container scroll `min-w-[540px]`).
  - **No node or edge creation UI** (data modification is import-only).
  - **Table search/tier filters do NOT filter or focus the D3 graph SVG** (they only filter the bottom HTML table).
  - **No graph validation button** (`GET /api/v1/validation` is backend-only).
  - **No blast-radius preview before deletion** (`GET /api/v1/impact/{node_id}` is unused by frontend; clicking a node calls `/downstream/{id}` and deletes immediately on clicking `Cascade Delete` without a confirmation modal).

### C. Disruption Simulation (`/simulation` — `SimulationPage`) (`VERIFIED`)
- **Supported Event Types**: `SUPPLIER_DELAY`, `CAPACITY_DROP`, `FORCE_MAJEURE` (note: backend `simulation/engine.py` uses `delay_duration_hours` identically across types; `disruption_type` is recorded on `DisruptionEvent` without altering depletion math).
- **Inputs & Validation**: `DisruptionForm` with `react-hook-form` + `zod` (`disruptionFormSchema`): `supplier_id` (populated dynamically from Redux `dashboard.nodes` suppliers, falling back to `SUP-01`, `SUP-02`), `disruption_type`, `delay_duration_hours` (`> 0` and `<= 720`, step `0.5`), optional `description` (`<= 240` chars).
- **Execution & Data Flow**: Submits to `POST /api/v1/simulation/disrupt` -> 5-stage backend pipeline:
  1. `propagate_ripple_effect`: BFS downstream (`affected_parts`, `affected_products`, `affected_orders`).
  2. `_find_critical_part` + `simulate_inventory_depletion`: Selects direct `PART-*` successor with minimum `initial_stock / hourly_consumption`, simulates hours `0..72` (`resupply_hour = delay_duration_hours + recovery_lead_time_hours`; note: `engine.py:180` calls `simulate_inventory_depletion` **without** passing `recovery_lead_time_hours`, so it uses the function default `5.0` even if a supplier has a different `recovery_lead_time_hours`, e.g., `SUP-02` has `6.0`! Meanwhile Stages 3 & 4 pass `recovery_lead_time` from the dataset!).
  3. `predict_stockout_and_orders`: Flags orders reachable from the critical part where `deadline <= stockout_hour + recovery_lead_time_hours`.
  4. `calculate_intervention_window`: $\Delta T = T_{\text{stockout}} - T_{\text{current}} - t_{\text{recovery}}$ (`FEASIBLE` if $>0$, `CRITICAL` if $=0$, `BREACHED` if $<0$).
  5. Returns response with `execution_time_ms`.
- **Visualizations & Client Logic**:
  - Contextual CTA banner linking to `/recovery`.
  - 3 summary cards (Downstream Ripple, Critical BOM Component, Pipeline SLA `<25ms`).
  - D3 `InventoryDepletionChart` (0–72h area/line chart, blocked supply shaded region, stockout vertical dashed line, interactive click/hover sync with `selectedTimelineHour`).
  - `TimelineScrubber` (range slider `0..72`, `-`/`+` buttons, `Jump to T_stockout`, `0h` reset; zero extra API calls).
  - `InterventionGauge` (authoritative backend $\Delta T$ status & proportional bar).
  - `AffectedOrdersTable` (`ALL` / `FAILED` / `SAFE` / `UNKNOWN` filter tabs). Note: `simulationApi.deriveOrderImpacts()` supplements backend `breached_orders` with `graphNodes` metadata to classify non-breached downstream orders as `SAFE` or `UNKNOWN` client-side.

### D. Recovery Optimization (`/recovery` — `RecoveryPage`) (`VERIFIED`)
- **Backend OR-Tools Engine (`domain/recovery/optimizer.py` + `engine.py` + `feasibility.py` + `ranking.py`)**:
  - Decision variables: Boolean `serve_order_{i}` per eligible order (all-or-nothing order fulfillment).
  - Constraint: $\sum (\text{required\_quantity}_i \cdot x_i) \le \min(\text{available\_quantity}, \text{capacity\_units})$.
  - Objective: Maximize $\sum (\text{priority}_i \cdot 100000 + \max(0, 10000 - \lfloor \text{deadline\_hours}_i \cdot 100 \rfloor)) \cdot x_i$ using CP-SAT (2s limit, 1 worker). Pure-Python greedy fallback exists in `recovery_service.py` only if `ortools` module is absent.
  - Pre-solver feasibility: Excludes `current_supplier_id`; validates `STANDARD` and `EXPRESS` modes; rejects `NO_AVAILABLE_STOCK`, `NO_SUPPLIER_CAPACITY`, `ARRIVAL_AFTER_STOCKOUT`, `DEADLINE_CONSTRAINT`, `INSUFFICIENT_CAPACITY`, `INCOMPLETE_EXPRESS_DATA`. Post-solver audit via `validate_solved_option()`.
  - Ranking (`domain/recovery/ranking.py`): Min-max normalizes `estimated_cost` (`cost_score` 0–100) and `delivery_delay_hours` (`delay_score` 0–100), weighted by normalized `cost_weight` & `delay_weight` (`final_score` 0–100; higher ranks #1).
- **Frontend Capabilities**:
  - Uses live `latestSimulation` context automatically if present, OR allows selecting `supplier_id` + `delay_duration_hours` directly (`Direct Backend Lookup`).
  - Weight presets: `Balanced (50/50)`, `Cost Priority (80/20)`, `Speed Priority (20/80)` — changing preset triggers `POST /api/v1/recovery/recommend`.
  - `RecoveryComparisonCards`: 4 summary cards for the selected/recommended option, plus dedicated `IDLE`, `INSUFFICIENT_DATA`, and `NO_FEASIBLE_SOLUTION` (with rejected candidate cards) states.
  - `RecoveryOptionsTable`: Interactive ranked table (`onClick` row selection), detailed `Ranking Rationale` card for selected option, collapsible `Excluded Infeasible Candidates` panel.
  - **Gap**: `recoveryApi.compareRecoveryPlan` (`GET /api/v1/recovery/{plan_id}/compare`) and `GET /api/v1/recovery/{plan_id}` are **not** used in the UI; comparison is done client-side across `options` returned by `/recommend`.

### E. Data Import (`/import` — `ImportPage`) (`VERIFIED`)
- **Supported Formats**: `.csv` and `.xlsx` (`MAX_UPLOAD_BYTES = 10 MB`).
- **4-Step Frontend Workflow**:
  1. **Upload & Stage** (`FileUploadDropzone`): Drag-and-drop or browse; client-side extension/empty/10MB check; optional `entity_type` hint (11 options); `strictWarnings` checkbox; 6 downloadable sample CSV templates generated client-side in `importApi.ts`. Calls `POST /api/v1/import/upload` -> `POST /api/v1/import/validate` -> `GET /api/v1/import/{id}/preview`.
  2. **Validation & Impact Preview** (`ImportPreviewTable`): Shows incoming/valid/blocking error/warning counts, per-entity `inserts`/`updates`/`deletes_on_replace` table, and tabbed `Blocking Errors` / `Warnings` / `Sample Rows` (up to 5 rows/sheet).
  3. **Commit Mode & Execute** (`ImportModeModal`): Inline card choosing `UPDATE` (upsert) or `REPLACE` (scoped overwrite with entity pill selector `ALL` or individual entities; opens modal confirmation dialog requiring checkbox confirmation before calling `POST /api/v1/import/{id}/execute`). On commit, `ImportPage` dispatches `fetchSupplyChainGraphThunk()`, `fetchBackendHealthThunk()`, and `fetchImportHistoryThunk()`.
  4. **Import Audit History** (`ImportHistoryTable`): Lists session + PostgreSQL `import_jobs` from `GET /api/v1/import/history`; clicking `Inspect` calls `GET /api/v1/import/{id}/errors` and renders an inline validation report box.
- **No Column Mapping UI**: Column aliasing is automatic backend header normalization (`parser.py`, `templates.py`); users cannot interactively map custom column names in the UI.
- **Confirmed Backend Defect (`DEF-01`, `BROKEN` / `xfail`)**: `REQUIRED_COLUMNS["suppliers"]` only requires `supplier_id` and `name`, allowing `suppliers.csv` without `location` or `recovery_lead_time_hours` to pass validation.

### F. Settings & Diagnostics (`/settings` — `SettingsPage`) (`VERIFIED`)
- **Backend URL Configuration**: Displays default `NEXT_PUBLIC_API_BASE_URL` (or same-origin proxy); validates `http(s)://` or blank, updates in-memory `customBaseUrl` via `setApiBaseUrl()`, and triggers `refreshBackendData()`. **Note**: `customBaseUrl` is stored only in a module-level JS variable (lost on page reload).
- **Endpoint Reference Cards**: Static display of 3 endpoint paths + live `health.version` & `health.data_source`.
- **Redux State Controls**: `Reset Simulation State` and `Reset Recovery State` buttons.
- **Missing Diagnostics UI**: Backend `/api/v1/health/db`, `/api/v1/health/ready`, `/api/v1/validation`, `/api/v1/benchmark/tracing`, and `/api/v1/warehouses` have no UI in Settings or elsewhere.

---

## 6. Backend API & Data Flow Mapping

### Backend Endpoints Inventory (`VERIFIED`)
All endpoints are mounted under `/api/v1/*` and mirrored under `/api/*`.

| Method | Endpoint (`/api/v1`) | Used by Frontend? | Calling Frontend Module |
|---|---|---|---|
| `GET` | `/health` (root) | No (Docker/Render probe) | — |
| `GET` | `/api/v1/health` | **Yes** | `dashboardApi.getHealth` |
| `GET` | `/api/v1/health/db` | No | — |
| `GET` | `/api/v1/health/ready` | No | — |
| `GET` | `/api/v1/graph` | **Yes** | `dashboardApi.getGraph` |
| `GET` | `/api/v1/downstream/{node_id}` | **Yes** | `dashboardApi.getDownstream` |
| `GET` | `/api/v1/impact/{node_id}` | No | — |
| `POST` | `/api/v1/traversal` | No | — |
| `DELETE` | `/api/v1/node/{node_id}` | **Yes** | `dashboardApi.deleteNode` |
| `POST` | `/api/v1/undo` | **Yes** | `dashboardApi.undoGraph` |
| `POST` | `/api/v1/reset` | **Yes** | `dashboardApi.resetGraph` |
| `POST` | `/api/v1/graph/refresh` | No | — |
| `GET` | `/api/v1/validation` | No | — |
| `GET` | `/api/v1/benchmark/tracing` (`/benchmarks`) | No | — |
| `POST` | `/api/v1/simulation/disrupt` (`/disruptions`) | **Yes** | `simulationApi.runDisruptionSimulation` |
| `GET` | `/api/v1/simulation/benchmark` (`/disruptions/benchmark`) | **Yes** | `simulationApi.runBenchmarkSimulation` |
| `POST` | `/api/v1/recovery/recommend` (`/generate`) | **Yes** | `recoveryApi.generateRecoveryPlan` |
| `GET` | `/api/v1/recovery/{plan_id}` | No | — |
| `GET` | `/api/v1/recovery/{plan_id}/compare` | **Defined, unused** | `recoveryApi.compareRecoveryPlan` (unreferenced) |
| `POST` | `/api/v1/import/upload` | **Yes** | `importApi.uploadFile` |
| `POST` | `/api/v1/import/validate` | **Yes** | `importApi.validateImport` |
| `GET` | `/api/v1/import/{import_id}/preview` | **Yes** | `importApi.getPreview` |
| `POST` | `/api/v1/import/{import_id}/execute` | **Yes** | `importApi.executeImport` |
| `GET` | `/api/v1/import/history` | **Yes** | `importApi.getHistory` |
| `GET` | `/api/v1/import/{import_id}/errors` | **Yes** | `importApi.getErrors` |
| `GET/POST/PUT/DELETE` | `/api/v1/warehouses` | No | — |

### Data-Flow Diagrams

#### 1. Dashboard Data Loading
```mermaid
sequenceDiagram
    participant AppShell
    participant useBackendSync
    participant Redux as dashboardSlice
    participant API as FastAPI
    participant GS as GraphService
    participant DB as PostgreSQL / JSON

    AppShell->>useBackendSync: Mount / Sync click
    useBackendSync->>Redux: dispatch(fetchBackendHealthThunk)
    useBackendSync->>Redux: dispatch(fetchSupplyChainGraphThunk)
    Redux->>API: GET /api/v1/health
    API->>GS: get_source_status()
    GS-->>API: status, node_count, edge_count, data_source
    API-->>Redux: HealthResponse -> state.dashboard.health
    Redux->>API: GET /api/v1/graph
    API->>GS: get_graph_json()
    GS->>DB: (Loaded at startup/refresh)
    API-->>Redux: nodes[], edges[] -> state.dashboard
```

#### 2. Graph Loading & Synchronization
```mermaid
flowchart LR
    A[SupplyChainGraph Click / Action] -->|Click Node| B[GET /api/v1/downstream/node_id]
    B --> C[Highlight Node + Descendants in SVG]
    A -->|Cascade Delete| D[DELETE /api/v1/node/node_id]
    D --> E[cookie_state_middleware sets photon_history]
    E --> F[dashboardSlice updates nodes/edges + undoDepth++]
    A -->|Undo| G[POST /api/v1/undo]
    G --> F
    A -->|Reset| H[POST /api/v1/reset]
    H --> I[GraphService.reset -> PG or JSON baseline + SimulationService.reset_to_baseline]
    I --> F
```

#### 3. Disruption Simulation
```mermaid
sequenceDiagram
    participant Form as DisruptionForm (Zod)
    participant Slice as simulationSlice
    participant API as POST /api/v1/simulation/disrupt
    participant Engine as domain/simulation/engine.py

    Form->>Slice: setValidating -> runDisruptionSimulationThunk
    Slice->>API: DisruptionRequest
    API->>Engine: run_disruption_simulation(event, graph, scenario)
    Engine->>Engine: 1. propagate_ripple_effect (BFS)
    Engine->>Engine: 2. _find_critical_part + simulate_inventory_depletion (0..72h)
    Engine->>Engine: 3. predict_stockout_and_orders
    Engine->>Engine: 4. calculate_intervention_window (Delta T)
    Engine-->>API: SimulationResponse (<25ms SLA)
    API-->>Slice: latestResponse + prepend sessionRuns (max 10)
    Slice-->>Form: Render Chart, Scrubber, Gauge, Orders Table
```

#### 4. Recovery Optimization
```mermaid
sequenceDiagram
    participant Page as RecoveryPage
    participant Slice as recoverySlice
    participant API as POST /api/v1/recovery/recommend
    participant RecSvc as RecoveryService
    participant SimSvc as SimulationService
    participant Engine as RecoveryEngine (OR-Tools CP-SAT)
    participant Rank as domain/recovery/ranking.py

    Page->>Slice: generateRecoveryPlanThunk(supplier, delay, weights)
    Slice->>API: RecoveryRecommendRequest
    API->>RecSvc: recommend(payload)
    alt Missing affected_orders or supplier_options
        RecSvc->>SimSvc: simulate_from_params()
        RecSvc->>RecSvc: _extract_orders + _extract_supplier_options
    end
    RecSvc->>Engine: generate_options() + CP-SAT solve + post-audit
    RecSvc->>Rank: rank_recovery_options(cost_weight, delay_weight)
    RecSvc-->>API: RecoveryPlanResponseSchema (stored in _plans)
    API-->>Slice: options[], rejectedCandidates[], status
```

#### 5. Transactional Import
```mermaid
sequenceDiagram
    participant UI as ImportPage
    participant Slice as importSlice
    participant API as FastAPI /api/v1/import/*
    participant ImpSvc as ImportService
    participant DB as PostgreSQL (PG Advisory Lock 734601)
    participant Graph as GraphService & SimulationService

    UI->>Slice: uploadAndPreviewImportThunk(file, entityType, strictWarnings)
    Slice->>API: POST /upload (multipart <=10MB)
    API->>ImpSvc: parse_import_bytes -> _staged[import_id]
    Slice->>API: POST /validate
    API->>ImpSvc: validate_import_sheets (headers, types, FK, DAG)
    Slice->>API: GET /{id}/preview
    UI->>Slice: executeImportThunk(UPDATE or confirmed REPLACE)
    Slice->>API: POST /{id}/execute
    API->>ImpSvc: execute_import (snapshot -> mutate store)
    ImpSvc->>DB: execute_transactional_import (commit or rollback)
    ImpSvc->>Graph: refresh_from_committed_data (atomic swap)
    Slice-->>UI: Refetch graph, health, import history
```

---

## 7. Existing Design & UX Audit (`VERIFIED`)

| Area | Observed Implementation | UX / Usability Problem & Consequence |
|---|---|---|
| **Color & Visual Language** | High-contrast monochrome (`#F5F5F5` cool gray canvas, `#FFFFFF` cards, `#111111`/`#181818` carbon-black sidebar, `#991B1B` red, `#166534` green) | Harsh starkness (`#111` sidebar vs `#F5F5F5` canvas) feels clinical/wireframe-like rather than refined editorial software; `CRITICAL` status uses `#3F3F46` gray (`status-critical`), which looks indistinguishable from `neutral` badges. |
| **Typography** | `globals.css` aliases `--font-geist-sans` to `"Inter", system-ui` without loading any webfont (`next/font` unused). Heavy reliance on `font-mono uppercase tracking-wider text-[11px]` across badges, table headers, labels, and numbers. | Overuse of uppercase monospace labels creates visual noise and slows scanning of prose vs tabular data. |
| **Card & Container Overhead** | Every section is wrapped in `<Card>` with `border-hairline` + nested `<div className="rounded-sm border ... bg-canvas">` boxes (e.g., `DashboardPage` has hero card + 7 KPI cards + 2 split cards containing 4 nested boxes + gauge containing 5 nested boxes + activity card). | "Box-inside-box" nesting competes for attention, inflates vertical scroll, and dilutes primary vs secondary hierarchy. |
| **Repeated Information** | Connection/health telemetry appears in `TopNav` (`Backend Connected` + `19N · 21E · idle`), `DashboardPage` hero badges (`FastAPI v2.0.0 Online`, `Source: json_fallback`), AND `SettingsPage`. `T_stockout` & `Breached` appear in Dashboard KPIs, Simulation Overview `<dl>`, AND `InterventionGauge`. | Redundant status badges clutter the header and hero area without adding actionable insight. |
| **Navigation & IA** | 6 flat items in `Sidebar` (`Dashboard`, `Disruption Simulation`, `Recovery Engine`, `Data Import`, `Supply Chain Overview`, `Settings`) with no workflow grouping; `Overview` is 5th despite being the core topology explorer. | Disconnected mental model between Dashboard (summary), Overview (graph), Simulation, and Recovery; users must jump back and forth to see graph impact after running a simulation. |
| **Graph & Table Disconnect** | On `/overview`, `tierFilter` and `searchQuery` only filter the bottom table, NOT the `SupplyChainGraph` SVG above it. Graph lacks zoom/pan and forces horizontal scroll below `540px`. | Users filtering to `PART-05` expect the graph to focus/filter too; large imported graphs (e.g., 50+ nodes) will vertically crowd fixed `470px` SVG height without zoom/pan. |
| **Action Discoverability & Safety** | `Cascade Delete {node_id}` on `SupplyChainGraph` executes immediately without confirmation or blast-radius preview (even though `/api/v1/impact/{id}` exists). | High-impact cascading deletion is one accidental click away with no preview dialog. |
| **Interactive Accessibility** | `RecoveryOptionsTable` uses clickable `<tr onClick={...}>` alongside an inner button; D3 SVG nodes in `SupplyChainGraph` and chart canvas in `InventoryDepletionChart` have mouse/pointer events only (no keyboard focus/`Enter` selection). | Keyboard-only and screen-reader users cannot select graph nodes or scrub chart points via the SVG. |
| **Unclear Persistence States** | Simulation runs and Settings `customBaseUrl` are ephemeral in-memory client state; `photon_history` cookie only tracks node deletions. | Refreshing the browser silently wipes `sessionRuns`, `latestResponse`, `recovery` results, and custom `API Base URL` without user warning. |

---

## 8. Technical Constraints & Architectural Risks

1. **Dual Deployment Constraint (Static Export vs Server Mode)** (`VERIFIED`): `frontend/next.config.ts` supports `NEXT_EXPORT=true` (`output: "export"`). Therefore:
   - Pages cannot rely on dynamic Next.js server-side rendering (`getServerSideProps` / dynamic Route Handlers / Server Actions) unless unified container mode is dropped.
   - All backend calls must remain client-side relative (`/api/v1/*`) or configurable via `resolveApiBaseUrl()`.
   - Adding new frontend routes requires updating `backend/app/main.py` (`@app.get(...)` and `*.txt` RSC route lists) if static export on FastAPI is preserved.
2. **Backend In-Memory Singletons & Multi-Worker Caveat** (`VERIFIED`): `GraphService`, `SimulationService`, `RecoveryService._plans`, and `ImportService._staged` hold state in Python process memory. Multi-worker Uvicorn/Gunicorn without sticky shared storage will desynchronize staged imports, recovery `plan_id` lookups, and in-memory graph state.
3. **Simulation Depletion Lead-Time Mismatch** (`VERIFIED`): In `backend/app/domain/simulation/engine.py:180`, `simulate_inventory_depletion(...)` is called without `recovery_lead_time_hours`, defaulting to `5.0` hours even when a supplier (like `SUP-02` at `6.0h`) has a different `recovery_lead_time_hours` passed to Stages 3 & 4.
4. **Zero Automated Frontend Tests** (`VERIFIED`): No Jest, Vitest, Testing Library, or Playwright tests exist in `frontend/`.
5. **Host Environment Mismatch** (`VERIFIED`): `pyproject.toml` specifies `>=3.11`; Windows host runs `Python 3.14.5` without `alembic` or `psycopg`, causing 10 pytest collection errors and 1 unit test failure locally.

---

## 9. Discrepancies Found (Docs vs Code vs Deployment)

1. **`frontend/README.md` is stale (Sprint 2)**: Lists missing/wrong paths (`src/store.ts`, `features/dashboard/hooks/useBackendSync`, omits `recovery/` and `importing/` modules and `/recovery` and `/import` routes).
2. **Font Configuration**: `tailwind.config.ts` and `globals.css` reference `--font-geist-sans`, which is actually mapped to `"Inter", ...` in CSS without loading Geist or Inter via `next/font`.
3. **Frontend vs Backend Import Templates**: `importApi.ts` offers 6 simplified CSV templates (`parts_template.csv` etc.), whereas `backend/app/data/templates/` has 11 canonical CSVs + `reflow_import_template.xlsx` using DB column names (`materials.csv`, `supplier_materials.csv`, etc.).
4. **Unused Backend API Surface**: 9 backend endpoint groups (`/validation`, `/benchmark/tracing`, `/impact/{id}`, `/traversal`, `/recovery/{id}`, `/recovery/{id}/compare`, `/warehouses`, `/health/db`, `/health/ready`, `/graph/refresh`) are implemented and tested on the backend but unexposed in the frontend UI (`recoveryApi.compareRecoveryPlan` is dead code).
5. **Confirmed Defect `DEF-01` (`BROKEN`)**: `test_def_01_missing_required_columns_should_block_import` (`xfail(strict=True)`) confirms `suppliers.csv` without `location`/`recovery_lead_time_hours` passes import validation.

---

## 10. Testing & Deployment Baseline (Observed Execution Results)

All non-destructive checks executed on `main` (`c2beac9`):

| Check | Command | Observed Result | Status |
|---|---|---|---|
| Frontend Typecheck | `cd frontend && npm run typecheck` | `tsc --noEmit` exit `0` | `VERIFIED` |
| Frontend Lint | `cd frontend && npm run lint` | `next lint` exit `0`, `No ESLint warnings or errors` | `VERIFIED` |
| Frontend Server Build | `BACKEND_INTERNAL_URL="http://backend:5001" NEXT_PUBLIC_API_BASE_URL="" npm run build` | Exit `0`, Next.js `15.5.29`, 10/10 static pages generated (compiled in `7.2s`) | `VERIFIED` |
| Frontend Static Export | `NEXT_EXPORT=true NEXT_PUBLIC_API_BASE_URL="" npm run build` | Exit `0`, Next.js `15.5.29`, `Exporting (2/2)` (`out/` generated in `7.7s`) | `VERIFIED` |
| Backend Lint | `ruff check backend/ scripts/ alembic/` | Exit `0`, `All checks passed!` | `VERIFIED` |
| Backend Compile | `python -m compileall -q backend/app backend/benchmarks backend/tests scripts alembic` | Exit `0` | `VERIFIED` |
| Full Pytest Suite | `DATABASE_URL="" TEST_DATABASE_URL="" pytest -q` | **Exit `2` (10 collection errors)**: `ModuleNotFoundError: No module named 'alembic.config'` on host Python `3.14.5` | `BROKEN` (Host Env) |
| Non-Alembic Pytest Subset | `pytest -q --ignore=...` (ignoring 10 alembic-importing files) | **605 passed, 1 failed** (`test_build_engine_configures_connect_timeout` missing `psycopg`), **1 xfailed** (`test_def_01`) | `PARTIALLY VERIFIED` |
| CLI Validation / Demo / Bench | `scripts/validate_graph.py`, `scripts/demo_simulation.py`, `scripts/run_benchmarks.py` (`DATABASE_URL=""`) | All 3 exited `0` (`19N/21E`, `PART-05` stockout `8.0h`, `Delta T = 3.0h`, `2.4523 ms` `<25ms`, benchmark `PASS`) | `VERIFIED` |
| Live PostgreSQL / Alembic / Docker | Live DB migrations, `postgres-integration`, Docker compose build | Not executed locally (`alembic`, `psycopg`, PostgreSQL, Docker not verified on host) | `UNVERIFIED` / `UNKNOWN` |
| Live Browser E2E UI Rendering | Visual inspection in running browser | Not executed in Phase 1 | `UNVERIFIED` / `UNKNOWN` |
