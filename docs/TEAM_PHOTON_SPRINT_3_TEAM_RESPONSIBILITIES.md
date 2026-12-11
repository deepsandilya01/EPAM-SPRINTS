# TEAM PHOTON — SPRINT 3: TEAM RESPONSIBILITIES, FILE MAP & DEPENDENCY GUIDE

## RE:Flow — Recovery Action Engine, PostgreSQL Persistence & CSV/XLSX Import

> **Sprint Duration:** 14 Days (`Day 1` – `Day 14`) | **Team Size:** 12 Members (4 Collaborative Feature Groups)  
> **Primary Priority (`P0`):** OR-Tools Recovery Action Engine (`REC-01` to `REC-09`)  
> **Enabling Parallel Work (`P1`):** PostgreSQL Persistence + CSV/XLSX Import (`Replace` / `Update`) (`IMP-01` to `IMP-12`)  
> **Preserved Sprint 2 Benchmark (Non-Negotiable):** `SUP-01` 8h delay → `PART-05` stockout at `8.0h` → `ORD-01`, `ORD-02` breached → `ΔT = +3.0h` (`FEASIBLE`)

---

## PART A: SPRINT 3 OVERVIEW (Kya Ban Raha Hai & Priority Kya Hai)

Sprint 2 ne **"Kya tootega aur kitna time bacha hai (`ΔT`)"** solve kiya.  
Sprint 3 **"Ab is disruption ko recover kaise karein, aur real data PostgreSQL + CSV/XLSX se kaise laayein"** solve karega.

### Priority Order
| Priority | Workstream | Core Rule |
|---|---|---|
| **P0 (Highest)** | **Recovery Action Engine (OR-Tools)** | Sabse pehli commitment. Disruption/simulation output lekar feasible recovery options generate, validate, cost/delay compare, aur rank karega (`>= 3` feasible options jab constraints permit karein; infeasible options ko fabricate nahi karega). |
| **P1 (Enabling)** | **PostgreSQL Persistence** | Relational schema, constraints, Alembic/versioned migrations, aur transactional `Replace` / `Update` writes. |
| **P1 (Enabling)** | **CSV / `.xlsx` Import Workflow** | Template parsing → normalization → blocking vs warning validation → preview → user-selected `Replace` (explicit scope + confirmation + rollback) ya `Update` (upsert by stable ID) → import history → NetworkX graph refresh. |
| **P1 (Integration)** | **FastAPI + Next.js UI + Graph Refresh** | Mock contracts Day 1–2 se freeze karke parallel frontend/backend integration. |
| **P1 (Quality)** | **QA & Regression** | Day 1 se unit/integration/E2E tests aur Sprint 2 benchmark regression protection. |

### Out of Scope (Sprint 3 mein NAHI Banana Hai)
- Enterprise ERP / WMS / TMS real-time integration
- Full fleet / vehicle route optimization
- Neo4j ya Microservices architecture
- AI-based arbitrary/dynamic Excel column guessing (strict predefined templates use honge)
- CSV aur `.xlsx` ke alawa koi file format
- Multi-tenant RBAC / enterprise governance beyond MVP safeguards

---

## PART B: 4 COLLABORATIVE GROUPS & DEPENDENCY FLOW

### Feature Groups
| Group | Focus | Members |
|---|---|---|
| **Team 1 — Supply Network & Data Foundation** | PostgreSQL, CSV/XLSX Parser, Validation, NetworkX Refresh | **Soumya** (DB), **Divyanshu** (Parser), **Aadee** (Validation + Graph) |
| **Team 2 — Recovery & Optimization (`P0`)** | OR-Tools Model, Feasibility Rules, Ranking/Comparison | **Mishti** (OR-Tools), **Kanak** (Feasibility), **Sonal** (Ranking) |
| **Team 3 — Backend APIs & Frontend** | FastAPI Orchestration, Recovery UI, Import UI | **Ansh** (Backend APIs), **Preetam** (Recovery UI), **Deep** (Import UI) |
| **Team 4 — QA, Testing & Delivery** | Recovery QA, Import QA, E2E & Release Sign-Off | **Anushka** (Recovery QA), **Shanu** (Import/DB QA), **Sumit** (E2E + Release) |

### Visual Dependency DAG (Kaun Kisse Dependent Hai)

```text
═══════════════════════════════════════════════════════════════════════════════
WORKSTREAM 1: DATA IMPORT -> POSTGRESQL -> NETWORKX GRAPH
═══════════════════════════════════════════════════════════════════════════════
  [Day 1-2 Contract Freeze: Entities, Sheets, Headers, Stable Keys, API Schemas]
         │
         ├──► DIVYANSHU (CSV/XLSX Parser & Normalizer)
         │          │  (normalized records + parse errors)
         │          ▼
         ├──► AADEE (Validator + Preview Rules) ◄──── KANAK (business rule input)
         │          │  (valid rows, blocking errors, warnings)
         │          ▼
         ├──► SOUMYA (PostgreSQL Schema, Migrations, Transactions, Replace/Update)
         │          │  (committed relational records + import_history)
         │          ▼
         ├──► AADEE (NetworkX Graph Refresh ONLY after DB commit)
         │          │
         ▼          ▼
       ANSH (FastAPI /api/import/* Orchestration)
         │          │
         │          └──► DEEP (Import UI: Upload, Preview, Replace/Update, History)
         │
         └──► SHANU (Parser, Validation, Replace Rollback, Update Upsert & DB Tests)

═══════════════════════════════════════════════════════════════════════════════
WORKSTREAM 2: RECOVERY ACTION ENGINE (P0 PRIORITY)
═══════════════════════════════════════════════════════════════════════════════
  [Sprint 2 Simulation Output + Graph + Dataset/DB]
         │
         ├──► KANAK (Feasibility Rules: material, capacity, lead-time, deadlines)
         │          │
         ▼          ▼
       MISHTI (OR-Tools Recovery Optimizer & Candidate Generator)
         │  (candidate options: alternate sourcing, express freight, order priority)
         ▼
       SONAL (Cost/Delay Impact Calculator, Weighted Ranking & Rationale)
         │
         ▼
       ANSH (FastAPI /api/recovery/* Endpoints & Service Orchestration)
         │          │
         │          └──► PREETAM (Recovery Dashboard, Option Comparison & Ranking UI)
         │
         └──► ANUSHKA (Recovery Integration Tests REC-01..09 + Sprint 2 Regression)

═══════════════════════════════════════════════════════════════════════════════
FINAL INTEGRATION & E2E SIGN-OFF (TEAM 4)
═══════════════════════════════════════════════════════════════════════════════
  [Import Flow + Graph Refresh + Simulation + Recovery Flow]
         └──► SUMIT (Full E2E Suite, Release Checklist, Demo Readiness & Docs)
```

### Critical Handoff & Blocker Mitigation Table

| Upstream → Downstream | Required Hand-off | Agar Delay Ho Toh Unblock Kaise Karein (Mock Strategy) |
|---|---|---|
| **Soumya + Divyanshu + Aadee + Ansh → Everyone** | Entity columns, CSV/XLSX sheet headers, stable IDs, API payloads frozen by **Day 2** | Sample CSV/XLSX fixtures aur JSON schema mocks Day 2 par lock karein. |
| **Divyanshu → Aadee** | Normalized record dicts + parser error shape | Aadee sample fixture JSON par validation rules Day 3 se likhega. |
| **Soumya → Ansh** | SQLAlchemy/DB session + repository methods + migrations | Ansh repository interface/mock se API endpoints Day 3–4 mein start karega. |
| **Aadee + Soumya → Graph** | Committed DB transaction ke baad canonical dataset | Existing `scenario_dataset.json` + known-good fixture se graph test chalega; uncommitted rows kabhi graph mein nahi jaayengi. |
| **Kanak + Mishti → Sonal** | Feasibility status + reason codes + candidate options | Sonal mock option list par cost/delay comparison aur ranking weights Day 4 se implement karegi. |
| **Ansh → Preetam & Deep** | `/api/recovery/*` aur `/api/import/*` Pydantic schemas | Preetam aur Deep Day 3–8 tak mock JSON responses par full UI build karenge, Day 9–10 live API connect karenge. |
| **All → Anushka, Shanu, Sumit** | Testable modules + fixtures | QA Day 1 se test matrix aur fixtures banayegi; har module pehle unit-level par test hoga. |

---

## PART C: MEMBER-BY-MEMBER WORK & EXACT FILE MAP (`EPAM-SPRINTS`)

Neeche har member ke liye **existing repo structure** ke hisaab se exact **New Files to Create** aur **Existing Files to Modify** mapped hain.

---

### 1. SOUMYA — PostgreSQL & SQL Implementation (`Team 1`)
- **Primary Role:** Database schema, keys, constraints, migrations, transactional `Replace` / `Update`, aur import history persistence.
- **Depends On:** Ansh (API/session boundary), Divyanshu & Aadee (approved MVP entities & stable business IDs).
- **Outputs To:** Ansh (DB session/repositories), Aadee (committed records for graph refresh), Shanu (DB/transaction tests).

**New Files to Create:**
- `backend/app/db/__init__.py` — DB package exports
- `backend/app/db/session.py` — Environment-based PostgreSQL engine, session factory, `get_db()` dependency (no hardcoded secrets)
- `backend/app/db/models.py` — SQLAlchemy ORM tables (`suppliers`, `parts`/`materials`, `products`, `bom_items`, `warehouses`, `inventory`, `customers`, `orders`, `order_lines`, `production_units`, `import_jobs`, `import_errors`, `recovery_plans`/`options`)
- `backend/app/db/repositories.py` — Parameterized CRUD, `Replace` (scoped delete + insert inside single transaction), `Update` (upsert on stable business keys), import history tracking
- `backend/app/db/migrations/` (e.g. `alembic.ini` + `env.py` + `versions/001_initial_schema.py`) — Versioned migrations + rollback support
- `.env.example` — Root env template (`DATABASE_URL=postgresql+psycopg://...`)
- `docs/DATABASE_SETUP.md` — Migration apply/rollback instructions

**Existing Files to Modify:**
- `requirements.txt` — Add `sqlalchemy>=2.0.0`, `alembic>=1.13.0`, `psycopg[binary]>=3.1.0`
- `backend/app/core/config.py` — Add `database_url` setting from `DATABASE_URL` env var

---

### 2. DIVYANSHU — CSV / `.xlsx` Parsing & Normalization (`Team 1`)
- **Primary Role:** File type/size validation, predefined CSV/XLSX template enforcement, sheet/header parsing, whitespace/date/number normalization.
- **Depends On:** Day 1–2 agreed template headers (with Soumya, Aadee, Ansh).
- **Outputs To:** Aadee (normalized records + parse errors), Soumya (upserted entity shapes), Shanu (sample valid/malformed test files).

**New Files to Create:**
- `backend/app/importing/__init__.py` — Import module init
- `backend/app/importing/templates.py` — Required sheets (`Suppliers`, `Materials`, `Products`, `BOM`, `Inventory`, `Customers`, `Orders`, `Order_Lines`, `Warehouses`, `Production_Units`), expected headers, type specs
- `backend/app/importing/parser.py` — Strict `.csv` and `.xlsx` reader (Pandas/OpenPyXL/stdlib CSV), missing-sheet/missing-header/corrupt-file error generation
- `backend/app/importing/normalizer.py` — Trim strings, normalize IDs, parse dates/floats/ints, handle optional blanks
- `backend/app/data/templates/` — Official sample `.csv` files + `.xlsx` workbook template

**Existing Files to Modify:**
- `requirements.txt` — Add `openpyxl>=3.1.0` (and `pandas>=2.2.0` if used)

---

### 3. AADEE — Data Validation & NetworkX Graph Integration (`Team 1`)
- **Primary Role:** Field, uniqueness, foreign-key, cross-file & business-rule validation; preview diff/counts; committed DB/import data se NetworkX graph refresh.
- **Depends On:** Divyanshu (normalized records), Soumya (committed DB state), Kanak (business validation rules).
- **Outputs To:** Ansh (validation/preview results & graph refresh hook), Deep (preview errors/warnings), Mishti/Simulation (refreshed `nx.DiGraph`).

**New Files to Create:**
- `backend/app/models/importing.py` — Pydantic models (`ImportValidationError`, `ImportPreviewSummary`, `ImportExecutionResult`, `ImportMode`)
- `backend/app/importing/validator.py` — Blocking errors vs non-blocking warnings (`file`, `field`, `uniqueness`, `relationship`, `cross-file`, `business_rule`)
- `backend/app/graph/db_loader.py` — Convert committed PostgreSQL / validated import entities into `nx.DiGraph` nodes & edges

**Existing Files to Modify:**
- `backend/app/graph/builder.py` — Keep synthetic JSON builder + support building from normalized relational records
- `backend/app/services/graph_service.py` — Add `refresh_from_committed_data()` (never update active graph on failed/uncommitted imports; keep Sprint 2 `scenario_dataset.json` baseline intact)

---

### 4. MISHTI — OR-Tools Recovery Action Engine (`Team 2 — P0 Primary`)
- **Primary Role:** OR-Tools constraint/optimization model banana aur candidate recovery actions generate karna (`alternate sourcing`, `express freight`, `order prioritization`).
- **Depends On:** Sprint 2 simulation output (`engine.py`), Kanak (feasibility constraints & cost/capacity data), Aadee (validated graph).
- **Outputs To:** Kanak (candidate verification), Sonal (structured candidate options for ranking), Ansh (recovery service integration).

**New Files to Create:**
- `backend/app/models/recovery.py` — Pydantic models (`RecoveryLever`, `RecoveryOption`, `RecoveryProblemInput`, `RecoveryPlanResponse`, `FeasibilityStatus`)
- `backend/app/recovery/__init__.py` — Recovery engine package init
- `backend/app/recovery/optimizer.py` — Google OR-Tools solver model (decision variables, supplier/material/freight/priority constraints, infeasible/no-solution handling without fabricating fake options)
- `backend/app/recovery/engine.py` — `generate_recovery_plan()` orchestrating optimizer + feasibility + ranking

**Existing Files to Modify:**
- `requirements.txt` — Add `ortools>=9.9`

---

### 5. KANAK — Recovery Feasibility & Business-Rule Validation (`Team 2 — P0`)
- **Primary Role:** Hard constraints check karna (material availability, alternate supplier capacity, recovery lead time, order delivery deadlines) aur clear reason codes dena.
- **Depends On:** Aadee (graph/data fields), Mishti (recovery option contract).
- **Outputs To:** Mishti (feasibility constraints/validator), Sonal (feasible vs infeasible flags + reason codes), Anushka (feasibility edge cases).

**New Files to Create:**
- `backend/app/recovery/feasibility.py` — `validate_option_feasibility()` checking material stock, supplier capacity, lead time, order deadlines, missing-data policy, and standardized reason codes

**Existing Files to Modify:**
- `backend/app/data/datasets/scenario_dataset.json` — Add alternate sourcing, express freight options, unit recovery cost, and capacity parameters (bina Sprint 2 `SUP-01` 8h benchmark values ko change kiye!)
- `backend/app/data/loader.py` — Load recovery lever metadata cleanly with safe defaults

---

### 6. SONAL — Recovery Option Ranking & Comparison (`Team 2 — P0`)
- **Primary Role:** Estimated cost aur delivery delay/impact compute karke feasible options ko rank karna, ties handle karna, aur human-readable rationale generate karna.
- **Depends On:** Mishti (candidate options), Kanak (feasibility pass/fail + reason codes).
- **Outputs To:** Ansh (ranked response payload), Preetam (UI comparison & rationale fields).

**New Files to Create:**
- `backend/app/recovery/ranking.py` — Cost/delay normalization, configurable weighted scoring, deterministic tie-breaking, feasible-only recommendation filter, aur explainable rationale builder

---

### 7. ANSH — Backend API Development & Service Orchestration (`Team 3`)
- **Primary Role:** FastAPI endpoints, Pydantic request/response schemas, DB + import + recovery service orchestration, structured errors & logging.
- **Depends On:** Soumya (DB), Divyanshu/Aadee (import parser/validator), Mishti/Kanak/Sonal (recovery engine).
- **Outputs To:** Preetam (Recovery APIs), Deep (Import APIs), Anushka & Shanu (API test targets).

**New Files to Create:**
- `backend/app/schemas/importing.py` — Request/response Pydantic schemas for upload, validate, preview, execute (`Replace` / `Update`), history, errors
- `backend/app/schemas/recovery.py` — Request/response Pydantic schemas for `/api/recovery/*`
- `backend/app/services/import_service.py` — Staging, parse → validate → preview → transactional DB execute → history → graph refresh
- `backend/app/services/recovery_service.py` — Connects `SimulationService` + `GraphService` + `recovery.engine`
- `backend/app/api/routes/imports.py` — `POST /api/import/upload`, `POST /api/import/validate`, `GET /api/import/{id}/preview`, `POST /api/import/{id}/execute`, `GET /api/import/history`, `GET /api/import/{id}/errors`
- `backend/app/api/routes/recovery.py` — `POST /api/recovery/recommend` (or `/generate`), `GET /api/recovery/{plan_id}` / comparison endpoints

**Existing Files to Modify:**
- `backend/app/api/routes/__init__.py` — Export `imports_router` & `recovery_router`
- `backend/app/api/__init__.py` — Mount import & recovery routers on `api_router`
- `backend/app/main.py` — App DB init/session wiring + static HTML/RSC routes for `/import` and `/recovery` (if added to Next.js export)

---

### 8. PREETAM — Recovery Frontend Development (`Team 3`)
- **Primary Role:** Next.js Recovery Dashboard UI — ranked recovery options, feasibility badges, cost vs delivery-impact comparison, ranking rationale, aur empty/no-feasible-option states.
- **Depends On:** Ansh (`POST/GET /api/recovery/*` contract), Sonal (ranking/rationale fields), existing Simulation state.
- **Outputs To:** Sumit (E2E recovery UI demo), Anushka (UI integration verification).

**New Files to Create:**
- `frontend/src/app/recovery/page.tsx` — Next.js App Router route (`/recovery`)
- `frontend/src/features/shared/types/recovery.ts` — TypeScript contracts matching `schemas/recovery.py`
- `frontend/src/features/recovery/services/recoveryApi.ts` — Axios calls via `axiosInstance`
- `frontend/src/features/recovery/slices/recoverySlice.ts` — Redux state (`loading`, `options`, `selectedOption`, `error`)
- `frontend/src/features/recovery/components/RecoveryComparisonCards.tsx` — Best option highlight, cost vs delay trade-off summary, no-feasible-option empty state
- `frontend/src/features/recovery/components/RecoveryOptionsTable.tsx` — Ranked options list with feasibility status, cost, delivery impact, and rationale breakdown
- `frontend/src/features/recovery/pages/RecoveryPage.tsx` — Full Recovery Command View

**Existing Files to Modify:**
- `frontend/src/store.ts` — Register `recoveryReducer`
- `frontend/src/AppRoutes.tsx` — Add `/recovery` route fallback
- `frontend/src/features/shared/components/Sidebar.tsx` — Add **Recovery Engine** nav item
- `frontend/src/features/shared/components/TopNav.tsx` — Add `/recovery` breadcrumb & title
- `frontend/src/features/simulation/pages/SimulationPage.tsx` — Add **"Generate Recovery Plan"** CTA button passing disruption/simulation context to `/recovery`

---

### 9. DEEP — File-Import Frontend & Integration (`Team 3`)
- **Primary Role:** CSV/XLSX upload workflow, template guidance, validation preview (counts + blocking errors + warnings), `Replace` vs `Update` selection + explicit `Replace` confirmation modal, import history, aur backend-graph sync after import.
- **Depends On:** Ansh (`/api/import/*` contracts), Divyanshu (templates), Aadee (preview error/warning shape), Shanu (QA edge cases).
- **Outputs To:** Sumit (E2E import UI demo), Shanu (UI QA checks).

**New Files to Create:**
- `frontend/src/app/import/page.tsx` — Next.js App Router route (`/import`)
- `frontend/src/features/shared/types/importing.ts` — TypeScript types for upload, preview, execute, history
- `frontend/src/features/importing/services/importApi.ts` — Multipart file upload + validate + preview + execute + history Axios client
- `frontend/src/features/importing/slices/importSlice.ts` — Redux state (`uploadState`, `stagedImportId`, `preview`, `selectedMode`, `history`, `error`)
- `frontend/src/features/importing/components/FileUploadDropzone.tsx` — `.csv` / `.xlsx` client extension & file-size guard + template download links
- `frontend/src/features/importing/components/ImportPreviewTable.tsx` — Valid vs invalid row counts, blocking errors vs warnings breakdown
- `frontend/src/features/importing/components/ImportModeModal.tsx` — `Replace` vs `Update` selector, scope explanation, and explicit confirmation gate before `Replace`
- `frontend/src/features/importing/components/ImportHistoryTable.tsx` — Past imports table with mode, status, counts, timestamp, and expandable error summary
- `frontend/src/features/importing/pages/ImportPage.tsx` — Full Step-by-Step Import Console (triggers `fetchSupplyChainGraphThunk` + `fetchBackendHealthThunk` after commit so Overview graph updates immediately)

**Existing Files to Modify:**
- `frontend/src/store.ts` — Register `importReducer`
- `frontend/src/AppRoutes.tsx` — Add `/import` route fallback
- `frontend/src/features/shared/components/Sidebar.tsx` — Add **Data Import** nav item
- `frontend/src/features/shared/components/TopNav.tsx` — Add `/import` breadcrumb & title

---

### 10. ANUSHKA — Recovery Integration Testing & Acceptance Verification (`Team 4`)
- **Primary Role:** `REC-01` to `REC-09` automated tests + Sprint 2 `SUP-01` 8h benchmark regression verification.
- **Depends On:** Mishti (optimizer), Kanak (feasibility), Sonal (ranking), Ansh (`/api/recovery/*`).
- **Outputs To:** Sumit (`REC-01..09` pass evidence & defect reports).

**New Files to Create:**
- `backend/tests/fixtures/recovery_scenarios.json` — Deterministic alternate sourcing, express freight, insufficient-data & infeasible scenarios
- `backend/tests/unit/test_recovery_feasibility.py` — Hard-constraint rejection & missing-data boundary tests
- `backend/tests/unit/test_recovery_ranking.py` — Cost/delay trade-off ranking, tie-breaking, infeasible exclusion tests
- `backend/tests/integration/test_recovery_api.py` — End-to-end API tests covering `REC-01` through `REC-09` + Sprint 2 `SUP-01` regression check

---

### 11. SHANU — File-Import, Validation & Persistence Testing (`Team 4`)
- **Primary Role:** `IMP-01` to `IMP-12` automated tests — valid/corrupt CSV & XLSX, field/uniqueness/FK/cross-file validation, `Replace` rollback, `Update` upsert, import history, and graph-protection checks.
- **Depends On:** Divyanshu (parser), Aadee (validator), Soumya (DB/transactions), Ansh (`/api/import/*`).
- **Outputs To:** Sumit (`IMP-01..12` pass evidence).

**New Files to Create:**
- `backend/tests/fixtures/import_samples/` — Valid CSVs, valid `.xlsx`, bad headers, corrupt file, duplicate IDs, broken FK/cross-file datasets
- `backend/tests/unit/test_import_parser.py` — CSV/XLSX parsing, normalization, corrupt file error tests (`IMP-02`, `IMP-03`, `IMP-04`)
- `backend/tests/unit/test_import_validator.py` — Field, uniqueness, FK, cross-file & blocking vs warning tests (`IMP-05`, `IMP-06`)
- `backend/tests/integration/test_import_persistence.py` — PostgreSQL transactions, `Replace` scope & rollback, `Update` upsert, import history, and failed-import graph protection (`IMP-01`, `IMP-07`–`IMP-12`)

---

### 12. SUMIT — End-to-End Testing, Regression & Release Verification (`Team 4`)
- **Primary Role:** Full integrated E2E tests (`Upload → Validate → Preview → Execute → DB → Graph Refresh → Simulation → Recovery`), release checklist, final docs & demo coordination.
- **Depends On:** All 11 members (integrated backend + frontend + QA suites).
- **Outputs To:** Project Mentor & Evaluators (Final Release Sign-Off).

**New Files to Create:**
- `backend/tests/integration/test_sprint3_e2e.py` — Full system workflow test from file import through graph refresh, simulation, and ranked recovery response + Sprint 2 `SUP-01` regression check
- `docs/SPRINT3_EVIDENCE.md` — Verified `REC-01..09` & `IMP-01..12` pytest results & regression proof
- `docs/SPRINT3_RELEASE_CHECKLIST.md` — Final Sprint 3 closure & demo readiness sign-off

**Existing Files to Modify:**
- `README.md` — Update with Sprint 3 PostgreSQL setup, migrations, CSV/XLSX import flow, and OR-Tools recovery endpoints
- `frontend/README.md` — Document `/import` and `/recovery` frontend features
- `render.yaml` / `Dockerfile` *(if PostgreSQL service / migration step is added for Sprint 3 deployment)*

---

## PART D: 14-DAY EXECUTION TIMELINE (Kaise Execute Karna Hai)

| Phase | Days | Focus & Milestone |
|---|---|---|
| **Phase 1: Contract Freeze & Foundations** | **Days 1–2** | Freeze PostgreSQL ERD, CSV/XLSX sheet headers & stable IDs, `/api/import/*` & `/api/recovery/*` Pydantic contracts, and QA test matrices/fixtures. |
| **Phase 2: Parallel Module Build** | **Days 3–6** | Soumya builds DB/migrations; Divyanshu builds parser; Aadee builds validator; Kanak + Mishti + Sonal build feasibility/OR-Tools/ranking on fixtures; Preetam + Deep build Next.js UIs on mock JSON; Anushka + Shanu write unit tests. |
| **Phase 3: Core Service Integration** | **Days 7–10** | Ansh wires PostgreSQL + Import + Recovery services into FastAPI; Aadee connects committed DB → NetworkX graph refresh; Preetam & Deep switch UI from mocks to live FastAPI endpoints. |
| **Phase 4: E2E, Regression & Bug Fixes** | **Days 11–13** | Run full `IMP-01..12`, `REC-01..09`, `test_sprint3_e2e.py`, and **Sprint 2 `SUP-01` benchmark regression** (`PART-05`, `8.0h`, `ORD-01/02`, `ΔT=+3.0h`); fix Critical/High defects. |
| **Phase 5: Closure & Demo** | **Day 14** | Final docs (`SPRINT3_EVIDENCE.md`, `README.md`), release checklist sign-off, and live demo (`Upload → Preview → Replace/Update → Graph Refresh → Simulate → Ranked Recovery Options`). |

---

## PART E: ACCEPTANCE CRITERIA TRACKING CHECKLIST

### Recovery Action Engine (`REC-01` to `REC-09` — P0)
- [ ] **REC-01:** Recovery service accepts agreed disruption/simulation input contract *(Mishti / Anushka)*
- [ ] **REC-02:** Generates candidate options for alternate sourcing, express freight & order prioritization *(Mishti)*
- [ ] **REC-03:** Checks material availability, supplier capacity, lead time & order deadlines *(Kanak)*
- [ ] **REC-04:** Hard-constraint violations excluded or explicitly marked infeasible *(Kanak / Anushka)*
- [ ] **REC-05:** Feasible options expose comparable cost & delivery-impact metrics *(Sonal)*
- [ ] **REC-06:** Options ranked using documented scoring/priority rules + rationale *(Sonal)*
- [ ] **REC-07:** Handles no-feasible-option / insufficient-data cleanly without fabricating options *(Mishti / Anushka)*
- [ ] **REC-08:** Exposed via FastAPI (`/api/recovery/*`) and displayed in Next.js `/recovery` UI *(Ansh / Preetam)*
- [ ] **REC-09:** Returns `>= 3` feasible options when scenario & constraints permit *(Mishti / Anushka)*

### PostgreSQL & CSV/XLSX Import (`IMP-01` to `IMP-12` — P1)
- [ ] **IMP-01:** PostgreSQL schema & migrations initialize cleanly from documented steps *(Soumya)*
- [ ] **IMP-02:** Approved-template CSV files upload & parse cleanly *(Divyanshu / Shanu)*
- [ ] **IMP-03:** Approved-structure `.xlsx` workbooks upload & parse cleanly *(Divyanshu / Shanu)*
- [ ] **IMP-04:** Unsupported, corrupt, or missing-header/sheet files rejected cleanly *(Divyanshu / Shanu)*
- [ ] **IMP-05:** Field, uniqueness, FK & cross-file validations enforced *(Aadee / Shanu)*
- [ ] **IMP-06:** Preview displays row counts, blocking errors, warnings & proposed impact *(Deep / Shanu)*
- [ ] **IMP-07:** `Replace` targets only selected scope & requires explicit user confirmation *(Soumya / Shanu)*
- [ ] **IMP-08:** `Update` inserts new rows & updates matching rows via stable business IDs *(Soumya / Shanu)*
- [ ] **IMP-09:** Import execution is transactional (all-or-nothing rollback on failure) *(Soumya / Shanu)*
- [ ] **IMP-10:** Import history logs mode, status, timestamp & error/row counts *(Ansh / Shanu)*
- [ ] **IMP-11:** NetworkX graph refreshes ONLY from successfully committed, validated data *(Aadee)*
- [ ] **IMP-12:** Imported PostgreSQL data & existing Sprint 2 `SUP-01` synthetic benchmark coexist cleanly *(Soumya / Sumit)*
