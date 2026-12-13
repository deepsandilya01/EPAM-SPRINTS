# RE:Flow — Supply Chain Graph, Disruption Simulation & Recovery Engine

**RE:Flow** (Team PHOTON — EPAM Sprints) is a multi-tier supply chain dependency mapping, temporal disruption simulation, recovery optimization, and relational data-import platform. It models multi-tier supply chains as a Directed Acyclic Graph (DAG) in NetworkX, propagates downstream disruption ripples, simulates 73-hour inventory depletion, optimizes recovery actions using Google OR-Tools CP-SAT, and supports transactional CSV/XLSX imports backed by PostgreSQL + Alembic.

---

## 1. Technology Stack & Production Architecture

```text
Users (Browser)
  │
  ├──► Unified Deployment: FastAPI serves exported Next.js SPA (`frontend/out`) + `/api/v1/*`
  │      OR
  └──► Multi-Container Compose / Cloud: Next.js Server (`:3000`) ──[internal rewrite /api/*]──► FastAPI (`:5001`)
                                                                                                    │
                                                                                                    ▼
                                                                                      Managed PostgreSQL / Supabase
                                                                                   (or explicit JSON fallback locally)
```

- **Backend API**: Python 3.11+, FastAPI, Uvicorn (`backend/app/main.py`)
- **Graph Engine**: NetworkX `DiGraph` (`19` nodes / `21` edges canonical baseline)
- **Simulation & Recovery**: 5-stage temporal simulation pipeline + Google OR-Tools CP-SAT optimizer
- **Database & Migrations**: SQLAlchemy 2.x + Psycopg 3 (`backend/app/database/`) + Alembic (`alembic.ini`, `alembic/`)
- **Frontend UI**: Next.js 15 (App Router) + React 19 + TypeScript + Tailwind CSS + Redux Toolkit + D3.js v7 (`frontend/`)

---

## 2. API Endpoints (`/api/v1` + backward-compatible `/api`)

| Method | Endpoint (`/api/v1`) | Purpose |
|---|---|---|
| `GET` | `/health` | Root cloud probe (`status`, `node_count`, `edge_count`, `data_source`, `database_backed`) |
| `GET` | `/api/v1/health` | Detailed service health and storage mode (`postgresql`, `json_fallback`, `json_file`, `in_memory_import`) |
| `GET` | `/api/v1/health/db` | Live PostgreSQL connectivity check (`200` healthy or `503` unhealthy) |
| `GET` | `/api/v1/health/ready` | Production readiness check (checks DB connectivity when `DATABASE_URL` is configured) |
| `GET` | `/api/v1/graph` | Active NetworkX graph (`nodes`, `edges`, `links`) |
| `GET` | `/api/v1/downstream/{node_id}` | Downstream reachable node IDs via BFS |
| `GET` | `/api/v1/impact/{node_id}` | Blast-radius preview for a target node |
| `POST` | `/api/v1/traversal` | JSON payload downstream trace |
| `DELETE` | `/api/v1/node/{node_id}` | Cascading node deletion from active graph |
| `POST` | `/api/v1/undo` | Restore previous graph snapshot |
| `POST` | `/api/v1/reset` | Reset graph to committed PostgreSQL state or canonical baseline JSON |
| `GET` | `/api/v1/validation` | DAG structural validation (`mode=baseline` or `mode=integrity`) |
| `GET` | `/api/v1/benchmark/tracing` | BFS traversal latency benchmark against 10 ms SLA |
| `POST` | `/api/v1/simulation/disrupt` | 5-stage disruption simulation (`SUP-01`, `8.0h` benchmark: `PART-05` stockout `8.0h`, $\Delta T = +3.0\text{h}$) |
| `GET` | `/api/v1/simulation/benchmark` | Canonical 8-hour benchmark scenario |
| `POST` | `/api/v1/recovery/recommend` | Generate & rank OR-Tools feasible recovery options |
| `GET` | `/api/v1/recovery/{plan_id}` | Retrieve recovery plan (and `/{plan_id}/compare`) |
| `POST` | `/api/v1/import/upload` | Stage `.csv` or `.xlsx` upload (streaming 10 MB cap) |
| `POST` | `/api/v1/import/validate` | Run blocking & warning validation checks |
| `GET` | `/api/v1/import/{id}/preview` | Preview insert/update/delete impact before commit |
| `POST` | `/api/v1/import/{id}/execute` | Transactional `UPDATE` or confirmed `REPLACE` commit + graph refresh |
| `GET` | `/api/v1/import/history` | Import execution audit trail (session + PostgreSQL `import_jobs`) |
| `GET/POST/PUT/DELETE` | `/api/v1/warehouses` | PostgreSQL-backed warehouse CRUD |

---

## 3. Repository Structure

```text
EPAM-SPRINTS/
├── alembic.ini                             # Root Alembic config (no hardcoded credentials)
├── alembic/                                # Migration env.py + versions/ (0001, 0002 -> head 0002)
├── backend/
│   ├── app/
│   │   ├── main.py                         # FastAPI app, lifespan, security middleware & SPA serving
│   │   ├── api/v1/                         # Versioned /api/v1 router & endpoints/ (+ /api aliases)
│   │   ├── core/                           # Config, constants, domain exceptions
│   │   ├── data/                           # Canonical JSON dataset, schema & loader
│   │   ├── database/                       # Engine, session, ORM models/, repositories/, seeds/, persistence
│   │   ├── domain/                         # Domain packages: graph/, validation/, simulation/, recovery/, importing/
│   │   ├── models/                         # Domain dataclasses & Pydantic v2 runtime models
│   │   ├── schemas/                        # Request/response Pydantic API contracts
│   │   └── services/                       # Graph, GraphData, Simulation, Recovery, Import, Validation, Benchmark
│   └── tests/                              # Unit, integration & production-hardening test suites
├── frontend/                               # Next.js 15 App Router UI + server API proxy rewrites
├── .github/workflows/ci.yml                # GitHub Actions CI (Ruff, Pytest, Alembic, Next.js, Docker)
├── Dockerfile                              # Multi-stage builds: backend, frontend, unified
├── docker-compose.yml                      # Local production Compose (+ optional postgres & migrate profiles)
├── render.yaml                             # Unified Render Docker blueprint
└── PRODUCTION_*.md                         # Production readiness, deployment, env & test documentation
```

---

## 4. Local Development Setup

### Prerequisites
- Python **3.11+** (declared production runtime; code also verified locally on `.venv` Python 3.9.6)
- Node.js **20+** and npm
- Optional: Docker Desktop / Docker Engine + Compose v2, PostgreSQL 16 (or Supabase/managed Postgres)

### Backend
```bash
cp .env.example .env
pip install -r requirements.txt
pip install -e ".[dev]"
uvicorn backend.app.main:app --host 127.0.0.1 --port 5001 --reload
```

### Frontend
```bash
cd frontend
cp .env.local.example .env.local
npm ci
npm run dev
```

---

## 5. Database & Alembic Migrations

Never auto-run schema migrations across multiple application workers on startup. Run migrations as an explicit release step before starting or rolling out workers:

```bash
export DATABASE_URL="postgresql+psycopg://postgres:PASSWORD@HOST:5432/reflow?sslmode=require"
alembic upgrade head
```

For Supabase targets, `alembic/env.py` requires explicit `-x target=supabase` (or `ALEMBIC_TARGET=supabase`) and blocks destructive downgrades:
```bash
export SUPABASE_DATABASE_URL="postgresql+psycopg://postgres.ref:PASSWORD@aws-0-region.pooler.supabase.com:5432/postgres"
alembic -x target=supabase upgrade head
```

---

## 6. Docker & Production Deployment

### Option A: Two-Container Stack (Next.js Server + FastAPI Backend)
```bash
# With managed external PostgreSQL:
DATABASE_URL="postgresql+psycopg://user:pass@db-host:5432/reflow?sslmode=require" docker compose run --rm migrate
DATABASE_URL="postgresql+psycopg://user:pass@db-host:5432/reflow?sslmode=require" docker compose up -d --build

# Or with local PostgreSQL test profile:
DATABASE_URL="postgresql+psycopg://reflow:reflow_local_dev@postgres:5432/reflow" docker compose --profile local-db up -d postgres
DATABASE_URL="postgresql+psycopg://reflow:reflow_local_dev@postgres:5432/reflow" docker compose --profile migrate run --rm migrate
DATABASE_URL="postgresql+psycopg://reflow:reflow_local_dev@postgres:5432/reflow" docker compose --profile local-db up -d --build
```

### Option B: Unified Single Container (Render / Fly.io / Cloud Run)
```bash
docker build --target unified -t reflow:prod .
docker run -d -p 10000:10000 -e ENVIRONMENT=production -e DATABASE_URL="..." reflow:prod
```

---

## 7. Verification Commands

```bash
# Backend lint, compilation, Alembic offline SQL, and pytest
ruff check backend/ scripts/ alembic/
python -m compileall -q backend/app backend/benchmarks backend/tests scripts alembic
alembic heads
pytest -q

# Frontend checks & builds
cd frontend
npm run typecheck
npm run lint
BACKEND_INTERNAL_URL="http://backend:5001" NEXT_PUBLIC_API_BASE_URL="" npm run build
NEXT_EXPORT=true NEXT_PUBLIC_API_BASE_URL="" npm run build
```

See [PRODUCTION_READINESS_REPORT.md](file:///Users/deepsandilya01/Projects/EPAM-SPRINTS/PRODUCTION_READINESS_REPORT.md), [PRODUCTION_DEPLOYMENT_GUIDE.md](file:///Users/deepsandilya01/Projects/EPAM-SPRINTS/PRODUCTION_DEPLOYMENT_GUIDE.md), [PRODUCTION_ENV_VARIABLES.md](file:///Users/deepsandilya01/Projects/EPAM-SPRINTS/PRODUCTION_ENV_VARIABLES.md), and [PRODUCTION_TEST_REPORT.md](file:///Users/deepsandilya01/Projects/EPAM-SPRINTS/PRODUCTION_TEST_REPORT.md) for complete deployment checklists and verified test outputs.
