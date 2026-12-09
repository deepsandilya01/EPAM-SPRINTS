# TEAM PHOTON — SPRINT 3: TECHNICAL DEPENDENCIES, FOLDER STRUCTURE & FILE-BY-FILE IMPLEMENTATION BLUEPRINT

> **Project:** RE:Flow — Proactive Supply-Chain Decision, Ripple & Recovery Intelligence System  
> **Duration:** 14 Days | **Team Size:** 12 Members (4 Feature Groups) | **Priority:** Recovery Action Engine (`P0`) first; PostgreSQL + CSV/XLSX Import (`P1`) in parallel  
> **Regression Guard (Must Not Break):** Sprint 2 `SUP-01` 8-hour benchmark (`PART-05` stockout at `8.0h`, `ORD-01` & `ORD-02` breached, `ΔT = +3.0h FEASIBLE`, `< 25 ms`)

---

## 1. Team-to-Team Dependency Analysis

### 1.1 The 4 Feature Groups

| Group | Focus Area | Members |
|---|---|---|
| **Team 1 — Supply Network & Data Foundation** | PostgreSQL schema, CSV/XLSX parsing, validation & NetworkX graph refresh | Soumya, Divyanshu, Aadee |
| **Team 2 — Recovery & Optimization (`P0`)** | OR-Tools optimization, business feasibility constraints & ranking | Mishti, Kanak, Sonal |
| **Team 3 — Backend Integration & Frontend** | FastAPI routes/orchestration, Recovery UI & File Import UI | Ansh, Preetam, Deep |
| **Team 4 — QA, Testing & Delivery** | Recovery tests, import/DB tests, E2E flow & Sprint 2 regression | Anushka, Shanu, Sumit |

### 1.2 Inter-Team Dependency Graph

```text
                       ┌──────────────────────────────────────────┐
                       │ Sprint 2 Baseline (Already in Repo)      │
                       │ simulation/engine.py, graph/builder.py   │
                       └────────────────────┬─────────────────────┘
                                            │ simulation/ripple context
                                            ▼
┌─────────────────────────────────┐    ┌─────────────────────────────────────────┐
│ TEAM 1: Data & Graph Foundation │    │ TEAM 2: Recovery Action Engine (P0)     │
│                                 │    │                                         │
│ Divyanshu (CSV/XLSX Parser)     │    │ Mishti (OR-Tools Model & Candidates)    │
│    │ normalized records         │    │    ▲                        │           │
│    ▼                            │    │    │ feasibility rules      │ candidate │
│ Aadee (Validator + NX Graph) ───┼────┼────┴─► Kanak (Feasibility)  │ options   │
│    ▲              │             │    │           │ reason codes    ▼           │
│    │ schema/tx    │ committed   │    │           └──────────────► Sonal        │
│    │ contract     ▼ data        │    │                          (Ranking)      │
│ Soumya (PostgreSQL + Repos)     │    └────────────────────┬────────────────────┘
└────────┬────────────────────────┘                         │
         │                                                  │
         │ DB repos + import parser/validator/graph         │ recovery orchestrator
         ▼                                                  ▼
┌────────────────────────────────────────────────────────────────────────────────┐
│ TEAM 3: Backend API & Frontend Integration                                     │
│                                                                                │
│   Ansh (FastAPI: /api/import/* + /api/recovery/* + ImportService/RecoverySvc)  │
│      ├──► Preetam (Next.js Recovery Dashboard UI — consumes Recovery API)      │
│      └──► Deep    (Next.js CSV/XLSX Import UI — consumes Import API)           │
└────────┬────────────────────────┬─────────────────────────┬────────────────────┘
         │                        │                         │
         ▼                        ▼                         ▼
┌────────────────────────────────────────────────────────────────────────────────┐
│ TEAM 4: QA, Integration, E2E & Release Verification                            │
│                                                                                │
│   Shanu   ◄── Tests Team 1 (DB, Parser, Validator) + Deep/Ansh Import Flow     │
│   Anushka ◄── Tests Team 2 (OR-Tools, Feasibility, Ranking) + Ansh Recovery API│
│   Sumit   ◄── Tests Full E2E (Team 1 → Team 3 → Team 2 → UI + S2 Benchmark)    │
└────────────────────────────────────────────────────────────────────────────────┘
```

### 1.3 Critical Cross-Team Handoffs & Mock Strategy (Days 1–2 Contract Freeze)

| Upstream → Downstream | What Must Be Handed Off | Blocking Impact if Late | Parallel Workaround (Days 1–6) |
|---|---|---|---|
| **Team 1 (Soumya) → Team 3 (Ansh)** | PostgreSQL ERD, entity schemas, repository interfaces & transaction boundary | Blocks real DB persistence in `ImportService` & `RecoveryService` | Ansh codes against abstract repository interface / in-memory mock repos until Day 5 |
| **Team 1 (Divyanshu) → Team 1 (Aadee) & Team 4 (Shanu)** | Approved CSV/XLSX sheet headers & normalized Python dict/Pydantic record shape | Blocks import validator & test fixtures | Freeze minimum MVP sheet columns by Day 2; share sample CSV/XLSX fixture |
| **Team 1 (Aadee) → Team 3 (Ansh) & Team 2 (Kanak/Mishti)** | Preview payload contract (blocking errors vs warnings) + `GraphService` refresh contract | Blocks `/api/import/{id}/execute` graph refresh & recovery reading imported graph | Only commit-verified data updates NetworkX; Team 2 runs on Sprint 2 canonical JSON + recovery fixtures |
| **Team 2 (Kanak) → Team 2 (Mishti)** | Material, supplier capacity, lead-time & deadline constraint rule functions + reason codes | Blocks solver feasibility enforcement | Mishti models constraints with stub feasibility rules on Days 3–7; plugs Kanak's interface on Day 9 |
| **Team 2 (Mishti + Kanak) → Team 2 (Sonal)** | Structured candidate option schema (cost, delivery delta, feasibility flag, reason codes) | Blocks ranking normalization & rationale output | Sonal builds ranking engine using mock option payloads on Days 4–7 |
| **Team 2 (Sonal/Mishti/Kanak) → Team 3 (Ansh)** | Recovery orchestrator callable (`recommend_recovery(...)`) returning Pydantic output | Blocks `/api/recovery/*` wiring | Ansh exposes `/api/recovery/*` routes returning agreed mock JSON on Day 2 for Preetam |
| **Team 3 (Ansh) → Team 3 (Preetam & Deep)** | OpenAPI schemas & endpoint URLs for `/api/import/*` and `/api/recovery/*` | Blocks real frontend integration | Preetam and Deep develop UI flows against mock JSON starting Day 3 |
| **Teams 1, 2, 3 → Team 4 (Anushka, Shanu, Sumit)** | Working endpoints, sample workbooks & deterministic fixtures | Blocks integrated E2E testing | Team 4 builds pytest test harnesses, CSV/XLSX bad-file matrices & fixtures starting Day 1 |

---

## 2. New Folders to Create

> [!IMPORTANT]
> Use **`backend/app/imports/`** (plural) — **not** `backend/app/import/`, because `import` is a reserved Python keyword and cannot be imported as a module! Likewise on the Next.js side, use `frontend/src/features/imports/` for the feature module while keeping the URL route as `/import`.

### 2.1 Backend Folders to Create
```text
backend/
├── alembic/                            # (or backend/migrations/) Versioned SQL migrations + env.py
│   └── versions/                       # Schema migration revisions (Soumya)
└── app/
    ├── data/
    │   └── templates/                  # Sample CSV files & canonical .xlsx import template (Divyanshu)
    ├── db/                             # PostgreSQL engine, session, ORM models, repositories (Soumya)
    │   └── repositories/               # SupplyChainRepo, ImportRepo, RecoveryRepo
    ├── imports/                        # CSV/XLSX parser, normalizer, import validator (Divyanshu, Aadee)
    └── recovery/                       # P0 OR-Tools Recovery Engine, feasibility, ranking (Mishti, Kanak, Sonal)
```

### 2.2 Test Folders to Create
```text
backend/tests/
├── e2e/                                # Full Sprint 3 workflow & regression tests (Sumit)
└── fixtures/
    └── imports/                        # Valid & invalid CSV/XLSX test workbooks (Shanu, Divyanshu)
```

### 2.3 Frontend Folders to Create (Next.js App Router + Feature Architecture)
```text
frontend/src/
├── app/
│   ├── import/                         # Next.js route /import (Deep)
│   └── recovery/                       # Next.js route /recovery (Preetam)
└── features/
    ├── imports/                        # Deep: CSV/XLSX upload, validation preview, Replace/Update flow
    │   ├── components/
    │   ├── pages/
    │   ├── services/
    │   └── slices/
    └── recovery/                       # Preetam: OR-Tools recovery dashboard, comparison & rationale UI
        ├── components/
        ├── pages/
        ├── services/
        └── slices/
```

---

## 3. Codebase-Specific Integration Guardrails Discovered in Repo

Before individual edits begin, note these **real constraints** in the current repository:

1. **Next.js API Proxy Binary Bug ([frontend/src/app/api/[...path]/route.ts](file:///c:/Users/Ansh/Downloads/EPAM-SPRINTS/EPAM-SPRINTS/frontend/src/app/api/%5B...path%5D/route.ts#L42-L52)):**
   Currently `proxyRequest` reads bodies via `await request.text()`. That corrupts binary `.xlsx` / `multipart/form-data` uploads when proxied in production (Render). **Deep & Ansh** must update line 44 to preserve raw bytes (`await request.arrayBuffer()`) for multipart/file uploads.
2. **Sprint 2 Graph Singleton ([backend/app/services/graph_service.py](file:///c:/Users/Ansh/Downloads/EPAM-SPRINTS/EPAM-SPRINTS/backend/app/services/graph_service.py)):**
   Sprint 2 tests and `simulation_service` depend on the 19-node/21-edge baseline graph. **Aadee & Soumya** must ensure DB-backed / imported graph refreshes happen atomically **only after commit** and keep synthetic fixture isolation so existing `test_api.py` and `test_benchmark_8hr.py` continue to pass (`IMP-12`).
3. **Render Deployment ([render.yaml](file:///c:/Users/Ansh/Downloads/EPAM-SPRINTS/EPAM-SPRINTS/render.yaml)):**
   If deploying PostgreSQL on Render for Sprint 3 review, add a `databases:` block (managed Postgres) wired to `reflow-backend` via `fromDatabase: property: connectionString` (`DATABASE_URL`).

---

## 4. Individual Member Implementation Guide (Create & Modify Matrix)

---

### TEAM 1 — Supply Network & Data Foundation

#### 1. SOUMYA — PostgreSQL & SQL Implementation
- **Primary Deliverable:** Relational persistence, schema constraints, versioned migrations, and transactional Replace/Update repositories (`IMP-01`, `IMP-07`, `IMP-08`, `IMP-09`, `IMP-12`).
- **Depends On:** Ansh (API/repo contract on Day 1), Divyanshu (normalized entity structure on Day 7).
- **Hands Off To:** Ansh (DB session & repository layer), Aadee (committed records for graph refresh), Shanu (persistence/rollback verification).

| Action | File Path | What to Implement / Modify |
|---|---|---|
| **CREATE** | `backend/app/db/__init__.py` | Package exports for DB session, Base, and repositories. |
| **CREATE** | `backend/app/db/session.py` | SQLAlchemy engine & `SessionLocal` / `get_db()` dependency reading `DATABASE_URL` from settings; safe transaction context manager. |
| **CREATE** | `backend/app/db/base.py` | SQLAlchemy `DeclarativeBase` and metadata naming conventions for constraints. |
| **CREATE** | `backend/app/db/orm_models.py` | Normalized ORM tables with PKs, FKs, `UNIQUE`, `NOT NULL`, `CHECK` constraints for MVP entities: `suppliers`, `materials` (parts), `products`, `bom_items`, `warehouses`, `inventory_records`, `customers`, `orders`, `order_lines`, `production_units`, `shipments`, `disruption_events`, `recovery_plans`, `recovery_options`, `import_history`. |
| **CREATE** | `backend/app/db/repositories/__init__.py` | Export repository classes. |
| **CREATE** | `backend/app/db/repositories/supply_chain_repo.py` | CRUD + canonical reader (exports committed DB rows into canonical dict/model structure for Aadee's graph builder). |
| **CREATE** | `backend/app/db/repositories/import_repo.py` | All-or-nothing transactional `execute_replace(scope, records)` (explicit scoped delete + insert, never blind DB truncate) and `execute_update(records)` (upsert by stable business IDs preserving absent rows), plus `ImportHistory` audit logging. |
| **CREATE** | `backend/app/db/repositories/recovery_repo.py` | Persist recovery plans, candidate options, and verification/approval history. |
| **CREATE** | `backend/alembic.ini` & `backend/alembic/versions/0001_initial_sprint3_schema.py` | Initial versioned SQL migration and rollback (`downgrade()`) scripts (`IMP-01`). |
| **CREATE** | `docs/db-setup.md` | PostgreSQL local setup, environment variable instructions, upgrade/downgrade migration commands. |
| **CREATE** | `backend/tests/integration/test_db_persistence.py` | DB migration, FK/check constraint, scoped Replace rollback, and Update upsert tests. |
| **MODIFY** | `requirements.txt` | Add `sqlalchemy>=2.0`, `psycopg[binary]>=3.1` (or `psycopg2-binary`), `alembic>=1.13`. |
| **MODIFY** | `.env.example` | Add `DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/reflow` (no secrets). |
| **MODIFY** | `backend/app/core/config.py` | Add `database_url` setting in `Settings` reading `os.getenv("DATABASE_URL", "")`. |

---

#### 2. DIVYANSHU — CSV/XLSX Parsing & Normalization
- **Primary Deliverable:** Controlled template definitions, CSV + multi-sheet `.xlsx` parser, whitespace/date/numeric normalizer, parser error reporting (`IMP-02`, `IMP-03`, `IMP-04`).
- **Depends On:** Team 1 entity blueprint confirmation (Day 1), Soumya's stable business keys (Day 2).
- **Hands Off To:** Aadee (normalized record sets & parse errors), Deep (expected template headers & error shapes), Shanu (sample workbooks).

| Action | File Path | What to Implement / Modify |
|---|---|---|
| **CREATE** | `backend/app/data/templates/` (`reflow_import_template.xlsx`, `suppliers.csv`, `materials.csv`, `products.csv`, `bom.csv`, `inventory.csv`, `customers.csv`, `orders.csv`, `order_lines.csv`, `warehouses.csv`, `production_units.csv`) | Official MVP import workbook & CSV sample templates matching Appendix A/B agreed headers. |
| **CREATE** | `backend/app/imports/__init__.py` | Package init exporting parser and template constants. |
| **CREATE** | `backend/app/imports/templates.py` | Canonical sheet names, required/optional columns per entity, file size limit, allowed extensions (`.csv`, `.xlsx`), and entity dependency ordering. |
| **CREATE** | `backend/app/imports/normalizer.py` | Trim strings, standardize ID casing, parse ISO dates, coerce numeric stock/capacity/cost fields, convert blanks/NaNs to `None`. |
| **CREATE** | `backend/app/imports/parser.py` | Parse `.csv` (single-entity / mapped) and `.xlsx` (multi-sheet via `openpyxl`/`pandas`), detect unreadable/corrupt files, missing worksheets, and missing/unknown headers (`ParseResult`). |
| **CREATE** | `backend/tests/unit/test_import_parser.py` | Unit tests covering valid CSV/XLSX, corrupt files, wrong extensions, missing sheets/headers, normalization edge cases. |
| **MODIFY** | `requirements.txt` | Add `openpyxl>=3.1`, `pandas>=2.2`, `python-multipart>=0.0.9`. |

---

#### 3. AADEE — Data Validation & NetworkX Graph Integration
- **Primary Deliverable:** Multi-layer import validation (blocking vs warning), preview summary generator, and safe post-commit NetworkX graph construction/refresh (`IMP-05`, `IMP-06`, `IMP-11`).
- **Depends On:** Divyanshu (normalized parsed records), Soumya (committed DB entities), Kanak (entity constraint consistency).
- **Hands Off To:** Ansh (validator + preview service), Deep (preview payload errors/warnings), Team 2 & Simulation (refreshed NetworkX graph).

| Action | File Path | What to Implement / Modify |
|---|---|---|
| **CREATE** | `backend/app/models/imports.py` | Pydantic models: `ImportMode` (`REPLACE`, `UPDATE`), `ValidationSeverity` (`BLOCKING`, `WARNING`), `ImportIssue`, `ImportPreviewSummary`, `ImportExecutionResult`, `ImportHistoryEntry`. |
| **CREATE** | `backend/app/imports/validator.py` | Validate normalized records across all 7 categories: file-level, field types/ranges, duplicate business IDs, FK/reference integrity (`SUPPLIES`, `USED_IN`, `FULFILLS`, `Order_Lines -> Order/Product`), business rules, and advisory warnings (`can_execute = len(blocking_errors) == 0`). |
| **CREATE** | `backend/tests/unit/test_import_validation.py` | Unit tests for duplicates, broken cross-file FKs, non-positive quantities, warning vs blocking separation, and post-commit graph refresh integrity. |
| **MODIFY** | `backend/app/models/__init__.py` | Re-export Sprint 3 import models cleanly. |
| **MODIFY** | `backend/app/graph/builder.py` | Add helper (e.g. `build_graph_from_records(...)`) to build `nx.DiGraph` from committed DB/normalized entity tables while keeping existing `build_graph(raw)` 100% intact for Sprint 1/2 tests. |
| **MODIFY** | `backend/app/services/graph_service.py` | Add `refresh_from_committed_data(...)` that builds the new `nx.DiGraph`, validates DAG/edge integrity first, and swaps `self.graph` atomically under `_STATE_LOCK` only on success (`IMP-11`). |

---

### TEAM 2 — Recovery & Optimization (`P0` Primary Workstream)

#### 4. MISHTI — OR-Tools Recovery Action Engine
- **Primary Deliverable:** Google OR-Tools solver model, candidate recovery-option generation (alternate sourcing, express freight, order prioritization), infeasible/empty handling (`REC-01`, `REC-02`, `REC-07`, `REC-09`).
- **Depends On:** Sprint 2 `simulation/engine.py` output contract, Kanak's feasibility interface/rules (Day 7–9), Ansh's recovery input/output contract (Day 2).
- **Hands Off To:** Kanak (candidate actions to check), Sonal (feasible candidate records to rank), Ansh (`RecoveryService` integration), Anushka (optimization tests).

| Action | File Path | What to Implement / Modify |
|---|---|---|
| **CREATE** | `backend/app/models/recovery.py` | Pydantic models: `RecoveryLever` (`ALTERNATE_SOURCING`, `EXPRESS_FREIGHT`, `ORDER_PRIORITIZATION`), `FeasibilityStatus` (`FEASIBLE`, `INFEASIBLE`), `FeasibilityViolation`, `RecoveryOption`, `RecoveryRecommendationResult`, `RecoveryRequestContext`. |
| **CREATE** | `backend/app/recovery/__init__.py` | Package init exporting public recovery engine entrypoints. |
| **CREATE** | `backend/app/recovery/candidates.py` | Inspect Sprint 2 disruption/ripple output + supply-chain graph/DB data to generate candidate interventions across alternate suppliers, express transport acceleration, and customer order prioritization. |
| **CREATE** | `backend/app/recovery/optimizer.py` | OR-Tools (`ortools.linear_solver` / `ortools.sat.python.cp_model`) optimization model encoding capacity, lead-time, and demand allocation variables; returns up to `>= 3` distinct feasible options when constraints permit, or explicit `no_feasible_options` rationale when solver finds `INFEASIBLE` (never fabricates infeasible options). |
| **CREATE** | `backend/tests/unit/test_recovery_optimizer.py` | Deterministic unit tests for alternate sourcing, express freight, order prioritization, conflicting constraints, and `< 3` feasible options. |
| **MODIFY** | `requirements.txt` | Add `ortools>=9.9`. |
| **MODIFY** | `backend/app/models/__init__.py` | Re-export Sprint 3 recovery Pydantic models. |

---

#### 5. KANAK — Recovery Feasibility & Business-Rule Validation
- **Primary Deliverable:** Hard constraint checks for material availability, supplier capacity, lead time, order deadlines, and structured rejection reason codes (`REC-03`, `REC-04`).
- **Depends On:** Mishti (candidate action shape, Day 2), Aadee (validated supply entity schema, Day 2).
- **Hands Off To:** Mishti (constraint checks plugged into candidate filtering), Sonal (feasibility status + violation reason codes), Anushka (boundary fixtures).

| Action | File Path | What to Implement / Modify |
|---|---|---|
| **CREATE** | `backend/app/recovery/feasibility.py` | Evaluators: `check_material_availability(...)`, `check_supplier_capacity(...)`, `check_lead_time_and_deadline(...)`, and unified `evaluate_option_feasibility(...)` returning `FeasibilityStatus` + structured `FeasibilityViolation` reason codes. Ensures hard violations can never be marked feasible. |
| **CREATE** | `backend/tests/unit/test_recovery_feasibility.py` | Unit tests covering capacity overflow, insufficient stock, missed deadlines after expedited lead time, missing optional metadata handling, and hard-constraint rejection. |
| **MODIFY** | `backend/app/data/datasets/scenario_dataset.json` | **(Carefully & additively only if needed):** Add optional alternate-sourcing/capacity/express-freight metadata fields for Sprint 3 fixtures without modifying any Sprint 2 counts (`19` nodes / `21` edges) or `PART-05` / `SUP-01` benchmark values. |
| **MODIFY** | `backend/app/recovery/__init__.py` | Export `evaluate_option_feasibility`. |

---

#### 6. SONAL — Recovery Option Ranking & Comparison
- **Primary Deliverable:** Cost vs delivery-delay scoring/normalization, tie-breaking, exclusion of infeasible options from recommended rankings, explainable rationale, and full recovery orchestrator (`REC-05`, `REC-06`).
- **Depends On:** Mishti (candidate options), Kanak (feasibility outcomes & reason codes).
- **Hands Off To:** Ansh (`engine.recommend_recovery()` -> FastAPI endpoint), Preetam (ranked option comparison fields & rationale text).

| Action | File Path | What to Implement / Modify |
|---|---|---|
| **CREATE** | `backend/app/recovery/ranking.py` | Compute `estimated_cost`, `cost_delta`, `delivery_delay_hours`, `delivery_impact_summary`, normalized composite score with configurable weights (`w_cost`, `w_delay`), deterministic tie-breaking, strict filtering so `INFEASIBLE` options never rank as recommended, and human-readable `ranking_rationale`. |
| **CREATE** | `backend/app/recovery/engine.py` | Sprint 3 recovery pipeline orchestrator (`run_recovery_engine()`): takes simulation result + graph/data → candidate generation (`Mishti`) → feasibility (`Kanak`) → OR-Tools optimization (`Mishti`) → ranking (`Sonal`) → structured `RecoveryRecommendationResult`. |
| **CREATE** | `backend/tests/unit/test_recovery_ranking.py` | Unit tests for cost/delay trade-offs, ties, missing cost edge cases, and guaranteeing infeasible options are excluded from recommended rank order. |
| **MODIFY** | `backend/app/recovery/__init__.py` | Export `rank_recovery_options` and `run_recovery_engine`. |

---

### TEAM 3 — Backend Integration & Frontend

#### 7. ANSH — Backend API Development & Integration Lead
- **Primary Deliverable:** FastAPI schemas, `ImportService`, `RecoveryService`, `/api/import/*` & `/api/recovery/*` routes, DB/transaction wiring, error handling, and Swagger/OpenAPI docs (`REC-08`, `IMP-10`).
- **Depends On:** Soumya (DB repos), Divyanshu (parser), Aadee (validator + graph refresh), Mishti/Kanak/Sonal (`run_recovery_engine()`).
- **Hands Off To:** Preetam (Recovery API & schemas), Deep (Import API & schemas), Team 4 (live endpoints for integration & E2E tests).

| Action | File Path | What to Implement / Modify |
|---|---|---|
| **CREATE** | `backend/app/schemas/imports.py` | Request/response Pydantic schemas for `/api/import/*` (upload response, validation/preview response, execute request with `mode` + `scope` + `confirm_replace`, history response, error details response). |
| **CREATE** | `backend/app/schemas/recovery.py` | Request/response Pydantic schemas for `/api/recovery/*` (disruption/simulation reference or inline payload → ranked feasible options + infeasible reasons + metadata). |
| **CREATE** | `backend/app/services/import_service.py` | Orchestrates staging uploaded files → parser (`Divyanshu`) → validator (`Aadee`) → preview cache/DB → transactional Replace/Update via `ImportRepository` (`Soumya`) → import history logging → post-commit graph refresh (`Aadee`). |
| **CREATE** | `backend/app/services/recovery_service.py` | Bridges simulation output (from `SimulationService` or persisted `DisruptionEvent`) + active DB/graph context into `run_recovery_engine()` (`Team 2`) and persists plans via `RecoveryRepository`. |
| **CREATE** | `backend/app/api/routes/imports.py` | Implement FastAPI endpoints:<br>• `POST /api/import/upload`<br>• `POST /api/import/validate`<br>• `GET /api/import/{import_id}/preview`<br>• `POST /api/import/{import_id}/execute`<br>• `GET /api/import/history`<br>• `GET /api/import/{import_id}/errors` |
| **CREATE** | `backend/app/api/routes/recovery.py` | Implement recovery endpoints (e.g. `POST /api/recovery/recommend` and `GET /api/recovery/plans/{plan_id}` / `/api/v1/recovery/...` as agreed Days 1–2). |
| **CREATE** | `docs/api-reference-sprint3.md` | Document new `/api/import/*` and `/api/recovery/*` request/response contracts. |
| **MODIFY** | `backend/app/api/routes/__init__.py` & `backend/app/api/__init__.py` | Register `imports_router` and `recovery_router` onto `api_router` (`/api` prefix). |
| **MODIFY** | `backend/app/schemas/__init__.py` & `backend/app/services/__init__.py` | Re-export Sprint 3 schemas and services. |
| **MODIFY** | `backend/app/main.py` | Wire DB initialization/lifespan check cleanly (keeping `/health`, CORS, and Sprint 1/2 routes untouched). |
| **MODIFY** | `backend/app/services/simulation_service.py` | Optional additive helper allowing simulations to run on the refreshed graph and feed directly into `RecoveryService` while keeping `POST /api/v1/simulation/disrupt` and `GET /api/v1/simulation/benchmark` response shapes unchanged. |

---

#### 8. PREETAM — Recovery Frontend Development
- **Primary Deliverable:** Interactive Recovery Action Dashboard displaying scenario context, ranked recovery options, cost/delivery comparison, rationale, and empty/no-feasible states (`REC-08`).
- **Depends On:** Ansh (Recovery API schema), Sonal (comparison fields & rationale structure).
- **Hands Off To:** Anushka & Sumit (Recovery UI integration & E2E verification).

| Action | File Path | What to Implement / Modify |
|---|---|---|
| **CREATE** | `frontend/src/app/recovery/page.tsx` | Next.js App Router entry for `/recovery` rendering `AppRoutes`. |
| **CREATE** | `frontend/src/features/shared/types/recovery.ts` | TypeScript interfaces matching Ansh's `schemas/recovery.py`. |
| **CREATE** | `frontend/src/features/recovery/recoverySchema.ts` | Zod schema for recovery trigger/parameter validation. |
| **CREATE** | `frontend/src/features/recovery/services/recoveryApi.ts` | Axios calls to `/api/recovery/*` using `axiosInstance` + payload assertions. |
| **CREATE** | `frontend/src/features/recovery/slices/recoverySlice.ts` | Redux Toolkit slice managing loading, error, active plan, ranked options, and selected comparison option. |
| **CREATE** | `frontend/src/features/recovery/components/RecoveryOptionCard.tsx` | Option card showing rank, lever badge, feasibility status, estimated cost, and delivery impact. |
| **CREATE** | `frontend/src/features/recovery/components/RecoveryComparisonTable.tsx` | Side-by-side comparison matrix across feasible vs rejected/infeasible options. |
| **CREATE** | `frontend/src/features/recovery/components/RecoveryRationalePanel.tsx` | Explains scoring factors and feasibility constraint violations/reason codes. |
| **CREATE** | `frontend/src/features/recovery/components/NoFeasibleState.tsx` | Explicit clear empty/no-feasible-option UI state when no option satisfies hard constraints. |
| **CREATE** | `frontend/src/features/recovery/pages/RecoveryPage.tsx` | Main recovery command view combining disruption summary, trigger button, ranked cards, comparison table & rationale. |
| **MODIFY** | `frontend/src/AppRoutes.tsx` | Add `/recovery` route → `<RecoveryPage />`. |
| **MODIFY** | `frontend/next.config.ts` | Add `{ source: "/recovery", destination: "/" }` rewrite. |
| **MODIFY** | `frontend/src/store.ts` | Register `recovery: recoveryReducer`. |
| **MODIFY** | `frontend/src/features/shared/components/Sidebar.tsx` | Add `Recovery Options` nav item (`/recovery`). |
| **MODIFY** | `frontend/src/features/simulation/pages/SimulationPage.tsx` | Add "Generate Recovery Options" handoff action/button passing active disruption context to Recovery flow. |

---

#### 9. DEEP — File-Import Frontend & Integration
- **Primary Deliverable:** CSV/XLSX upload UI, validation preview, blocking vs warning feedback, Replace vs Update choice with confirmation modal, and import history (`IMP-06`, `IMP-07`).
- **Depends On:** Ansh (Import API contracts), Divyanshu (supported file types & template specs), Aadee (preview error/warning format), Shanu (validation edge cases).
- **Hands Off To:** Shanu & Sumit (Import UI verification & E2E demo).

| Action | File Path | What to Implement / Modify |
|---|---|---|
| **CREATE** | `frontend/src/app/import/page.tsx` | Next.js App Router entry for `/import` rendering `AppRoutes`. |
| **CREATE** | `frontend/src/features/shared/types/imports.ts` | TypeScript interfaces matching `schemas/imports.py`. |
| **CREATE** | `frontend/src/features/imports/services/importApi.ts` | Multipart upload (`FormData`), `/validate`, `/preview`, `/execute`, `/history`, `/errors` calls via `axiosInstance`. |
| **CREATE** | `frontend/src/features/imports/slices/importSlice.ts` | Redux Toolkit slice managing upload stage, preview rows, blocking errors, mode selection, execution status & history. |
| **CREATE** | `frontend/src/features/imports/components/FileUploadDropzone.tsx` | `.csv` / `.xlsx` client extension + size validation and upload progress UI. |
| **CREATE** | `frontend/src/features/imports/components/ImportPreviewTable.tsx` | Shows parsed counts (valid/invalid rows), blocking errors vs advisory warnings before execution. |
| **CREATE** | `frontend/src/features/imports/components/ImportModeSelector.tsx` | Radio/card choice between `Update` (upsert preserving missing records) and `Replace` (scoped overwrite) with clear scope explanation. |
| **CREATE** | `frontend/src/features/imports/components/ReplaceConfirmModal.tsx` | Mandatory explicit confirmation modal showing selected Replace scope before executing destructive replacement. |
| **CREATE** | `frontend/src/features/imports/components/ImportHistoryList.tsx` | Displays past import runs (timestamp, mode, status, inserted/updated counts, expandable errors). |
| **CREATE** | `frontend/src/features/imports/pages/ImportPage.tsx` | Step-by-step Import workflow page (`Upload → Validate & Preview → Mode & Confirm → Results & History`). |
| **MODIFY** | `frontend/src/app/api/[...path]/route.ts` | **Critical fix:** Replace `await request.text()` with `await request.arrayBuffer()` (or stream) when forwarding non-JSON / `multipart/form-data` requests so `.xlsx` binary uploads are not corrupted by the Next.js proxy. |
| **MODIFY** | `frontend/src/AppRoutes.tsx` | Add `/import` route → `<ImportPage />`. |
| **MODIFY** | `frontend/next.config.ts` | Add `{ source: "/import", destination: "/" }` rewrite. |
| **MODIFY** | `frontend/src/store.ts` | Register `imports: importReducer`. |
| **MODIFY** | `frontend/src/features/shared/components/Sidebar.tsx` | Add `Data Import` nav item (`/import`). |

---

### TEAM 4 — QA, Testing & Delivery

#### 10. ANUSHKA — Recovery Integration Testing & Acceptance Verification
- **Primary Deliverable:** Integration and acceptance test suite proving `REC-01` through `REC-09` + Sprint 2 benchmark non-regression.
- **Depends On:** Mishti, Kanak, Sonal, Ansh (contracts Day 2; live modules Days 6–12).
- **Hands Off To:** Sumit (recovery pass/fail evidence for final sign-off).

| Action | File Path | What to Implement / Modify |
|---|---|---|
| **CREATE** | `backend/tests/fixtures/recovery_scenarios.json` | Deterministic test fixtures for alternate sourcing, express freight, order prioritization, conflicting constraints, and zero-feasible-option cases. |
| **CREATE** | `backend/tests/integration/test_recovery_pipeline.py` | Automated tests covering `REC-01..REC-09` (optimizer integration, hard constraint exclusion, ranking rationale, `< 3` feasible handling, FastAPI `/api/recovery/*` contract tests). |
| **NO EDIT** | `backend/tests/test_simulation_engine.py`, `backend/tests/test_benchmark_8hr.py` | Run unchanged on Day 11 & Day 13 as Sprint 2 benchmark regression guard (`SUP-01`, `8h`, `PART-05`, `ORD-01/02`, `ΔT = +3.0h`). |

---

#### 11. SHANU — File-Import & Data-Validation Testing
- **Primary Deliverable:** Comprehensive CSV/XLSX parser, validation, preview, Replace rollback, Update upsert, import history, and graph-isolation tests (`IMP-01` through `IMP-12`).
- **Depends On:** Divyanshu, Aadee, Soumya, Ansh, Deep.
- **Hands Off To:** Sumit (import QA report & test evidence).

| Action | File Path | What to Implement / Modify |
|---|---|---|
| **CREATE** | `backend/tests/fixtures/imports/` (`valid_baseline.xlsx`, `valid_suppliers.csv`, `corrupt_file.xlsx`, `invalid_extension.txt`, `duplicate_ids.csv`, `broken_fk_orders.xlsx`, `replace_scope_subset.csv`, `update_upsert_delta.csv`) | Controlled import test matrix fixtures prepared Days 2–3. |
| **CREATE** | `backend/tests/integration/test_import_workflow.py` | Integration & API tests covering `IMP-01..IMP-12`: upload validation, blocking errors block execution, scoped Replace + confirmation + transactional rollback on error, Update upsert preserves absent rows, history tracking, failed import does not mutate NetworkX graph. |

---

#### 12. SUMIT — End-to-End Testing & Release Verification
- **Primary Deliverable:** Full E2E test suite (`upload → validate → preview → execute → DB → NetworkX graph refresh → simulation → recovery`), CI alignment, release checklist, and Sprint 3 sign-off evidence (`IMP-12`, Sprint 2 regression).
- **Depends On:** All 11 team members.
- **Hands Off To:** Product Owner / EPAM Mentors (final Sprint 3 demo & sign-off).

| Action | File Path | What to Implement / Modify |
|---|---|---|
| **CREATE** | `backend/tests/e2e/test_sprint3_e2e.py` | Full integrated flow test: clean CSV/XLSX upload → preview → Replace/Update DB commit → NetworkX graph refresh → disruption simulation → OR-Tools recovery ranked options + coexistence check with Sprint 2 synthetic benchmark fixture. |
| **CREATE** | `docs/SPRINT3_EVIDENCE.md` | Acceptance evidence table (`REC-01..09`, `IMP-01..12`), E2E test results, Sprint 2 benchmark regression output, and known limitations. |
| **MODIFY** | `README.md` | Add Sprint 3 PostgreSQL setup, Alembic migration commands, CSV/XLSX import instructions, and Recovery endpoints. |
| **MODIFY** | `render.yaml` | Add Render managed PostgreSQL (`databases:`) wired to `reflow-backend` via `DATABASE_URL` if deploying Sprint 3 to Render. |
| **MODIFY** | `.github/workflows/ci.yml` | Add PostgreSQL service container (or configured DB test env) and run `pytest backend/tests -q` + `ruff check backend scripts` + Sprint 2 benchmark check. |

---

## 5. Summary: Phased Execution Sequence (14 Days)

| Days | Active Milestone | Key Synchronization Checkpoint |
|---|---|---|
| **Days 1–2** | **Contract & Schema Freeze** | Soumya + Ansh freeze PostgreSQL ERD/repo APIs; Divyanshu + Aadee freeze CSV/XLSX headers; Mishti + Kanak + Sonal + Ansh freeze Recovery I/O schemas; QA prepares test fixtures. |
| **Days 3–6** | **Core Parallel Build (`P0` Protected)** | Soumya builds tables/migrations; Divyanshu builds parser; Aadee builds validator; Mishti builds OR-Tools model (`P0`); Kanak builds feasibility rules; Sonal builds ranker on mocks; Ansh builds FastAPI skeletons; Preetam/Deep build UIs on mocks; Team 4 writes unit/integration suites. |
| **Days 7–9** | **Module Integration** | Soumya repos → Ansh; Divyanshu → Aadee → graph refresh; Kanak + Mishti → Sonal (`run_recovery_engine`) → Ansh; Preetam & Deep switch from mocks to real FastAPI endpoints. |
| **Days 10–12** | **End-to-End Integration & Defect Fixing** | Full workflow verified (`Import → DB → Graph → Simulation → Recovery → UI`); Replace rollback & no-feasible-option edge cases tested; Sprint 2 `SUP-01` benchmark verified unchanged (`Day 11`). |
| **Days 13–14** | **Regression, Handover & Demo** | Full CI/pytest green, migration & API docs finalized (`docs/SPRINT3_EVIDENCE.md`, `README.md`), demo flow rehearsed and signed off. |
