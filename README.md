# RE:Flow — Supply Chain Graph & Disruption Simulation Engine

**RE:Flow** (Team PHOTON — EPAM Sprints) is a multi-tier supply chain dependency mapping and temporal disruption simulation platform. It models multi-tier supply chain topologies as a Directed Acyclic Graph (DAG) in NetworkX, propagates downstream disruption ripples, simulates hourly component inventory depletion, identifies breached customer order commitments, and computes the remaining intervention window ($\Delta T$).

---

## 1. Technology Stack

- **Backend API**: Python 3.11+ with **FastAPI** and **Uvicorn** (`backend/app/main.py`)
- **Graph Engine**: NetworkX (`DiGraph`, 19 nodes / 21 edges canonical baseline)
- **Domain & API Contracts**: Dataclasses (`backend/app/models/nodes.py`, `edges.py`) + Pydantic v2 (`backend/app/models/`, `backend/app/schemas/`)
- **Frontend UI**: Dedicated **Next.js 15** (App Router) + **React 19** + **TypeScript** + **Tailwind CSS** + **Redux Toolkit** + **D3.js v7** application (`frontend/`)
- **Deployment**: Unified single-service **Render** Docker blueprint (`Dockerfile` + `render.yaml`) serving both the exported Next.js frontend (`frontend/out/`) and FastAPI from one URL

---

## 2. Sprint 2 Simulation Capabilities & Endpoints

When a Tier-1 supplier experiences a disruption (canonical benchmark: `SUP-01`, `SUPPLIER_DELAY`, `8.0` hours), the backend executes a 5-stage pipeline (`backend/app/simulation/engine.py`) against the canonical 4-tier supply chain graph:

1. **Disruption Validation** (`events.py`): Validates supplier IDs and positive delay durations via Pydantic.
2. **Ripple Propagation** (`ripple.py`): Cycle-safe BFS identifying downstream affected parts, finished products, and orders.
3. **Inventory Depletion** (`inventory.py`): Discrete 73-step (`hour 0..72`) hourly burn calculation on the critical component (`PART-05`, `stockout_hour = 8.0`).
4. **Stockout & Order Breach Prediction** (`stockout.py`): Matches affected orders against recovery availability (`ORD-01`, `ORD-02` breached in benchmark).
5. **Intervention Window** (`intervention.py`): Computes $\Delta T = T_{\text{stockout}} - T_{\text{current}} - t_{\text{recovery}} = +3.0\text{h}$ (`FEASIBLE`).

### Primary Sprint 2 Simulation Endpoints

| Method | Endpoint | Alias | Description |
|---|---|---|---|
| `POST` | `/api/v1/simulation/disrupt` | `/api/disruptions` | Executes the 5-stage disruption simulation pipeline and returns event, ripple impact, 73-hour depletion timeline, stockout prediction, intervention window, and execution latency. |
| `GET` | `/api/v1/simulation/benchmark` | `/api/disruptions/benchmark` | Runs the canonical 8-hour `SUP-01` benchmark scenario and returns the oracle response. |

### Graph, Traversal, Validation & Telemetry Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Serves the unified Next.js UI when `frontend/out/` is built, or API service metadata JSON otherwise. |
| `GET` | `/health` | Root health check probe for cloud deployments (`node_count`, `edge_count`). |
| `GET` | `/docs` | Interactive OpenAPI (Swagger UI) documentation. |
| `GET` | `/api/health` | Detailed API health status and live graph entity counts. |
| `GET` | `/api/graph` | Active NetworkX graph (`nodes`, `edges`, `links`) for visualization. |
| `GET` | `/api/downstream/{node_id}` | Downstream reachable node IDs via BFS traversal. |
| `GET` | `/api/impact/{node_id}` | Blast-radius summary for a target node. |
| `POST` | `/api/traversal` | JSON payload-driven downstream traversal. |
| `DELETE` | `/api/node/{node_id}` | Cascading node deletion from active graph state. |
| `POST` | `/api/undo` | Restores previous graph snapshot from undo stack. |
| `POST` | `/api/reset` | Resets graph back to canonical 19-node baseline. |
| `GET` | `/api/validation` | Runs baseline or integrity DAG validation (`mode=baseline` or `mode=integrity`). |
| `GET` | `/api/benchmark/tracing` | Benchmarks downstream BFS traversal latency against 10 ms SLA (`/api/benchmarks` alias). |

---

## 3. Repository Structure

```text
EPAM-SPRINTS/
├── .github/
│   └── workflows/
│       └── ci.yml                          # GitHub Actions CI (Python 3.11, ruff, pytest)
├── backend/
│   ├── app/
│   │   ├── main.py                         # FastAPI entrypoint, CORS middleware & unified static export serving
│   │   ├── api/                            # /api router aggregation & endpoint modules
│   │   ├── benchmarks/                     # Graph & traversal benchmark helpers
│   │   ├── core/                           # Config, constants, domain exceptions
│   │   ├── data/                           # Loader & calibrated scenario_dataset.json
│   │   ├── graph/                          # NetworkX builder, operations, BFS traversal
│   │   ├── models/                         # Domain dataclasses & Pydantic v2 simulation models
│   │   ├── schemas/                        # Request/response Pydantic schemas
│   │   ├── services/                       # GraphService, SimulationService, ValidationService, BenchmarkService
│   │   ├── simulation/                     # events, ripple, inventory, stockout, intervention, engine
│   │   └── validation/                     # DAG acyclicity, node/edge validation & reporting
│   ├── reports/                            # Benchmark & validation report outputs
│   └── tests/
│       ├── conftest.py                     # Pytest fixtures
│       ├── test.py                         # Sprint 1 audit script
│       ├── test_benchmark_8hr.py           # Canonical 8-hour SLA benchmark tests
│       ├── test_engine.py                  # Standalone Sprint 2 engine verification script
│       ├── test_simulation_engine.py       # Sprint 2 AC-01..AC-10 engine verification suite
│       ├── integration/test_api.py         # End-to-end FastAPI integration tests
│       └── unit/                           # Unit tests (intervention, engine, inventory, stockout, ripple)
├── frontend/
│   ├── src/
│   │   ├── AppRoutes.tsx                   # Central route mapping (/, /dashboard, /simulation, /overview, /settings)
│   │   ├── store.ts                        # Redux Toolkit store & typed hooks
│   │   ├── app/                            # Next.js App Router shell (layout, globals, providers, page.tsx)
│   │   └── features/                       # Feature-based modules (dashboard, simulation, settings, shared)
│   ├── .env.local.example
│   ├── next.config.ts
│   └── package.json
├── docs/                                   # Sprint planning and responsibility docs
├── scripts/                                # CLI helpers (run_local.py, validate_graph.py, run_benchmarks.py)
├── Dockerfile                              # Multi-stage build (Node 20 Next.js export + Python 3.11 FastAPI)
├── .dockerignore                           # Docker build context exclusions
├── render.yaml                             # Single-service Render Docker deployment configuration
├── requirements.txt
└── pyproject.toml
```

---

## 4. Running Locally (Windows PowerShell & Linux/macOS)

### Prerequisites
- Python 3.11+
- Node.js 20+ and npm

### 1. Start the FastAPI Backend

```bash
pip install -r requirements.txt
python3 backend/app/main.py
```

Backend runs on `http://localhost:5001` (Swagger docs at `http://localhost:5001/docs`).

### 2. Start the Next.js Frontend

```bash
cd frontend
cp .env.local.example .env.local
npm install
npm run dev
```

Frontend runs on `http://localhost:3000`.

---

## 5. Testing & Quality Verification

```bash
# Backend test suite (191 tests)
python3 -m pytest backend/tests -q

# Backend linter (matches CI)
python3 -m ruff check backend scripts

# Frontend typecheck, lint & production export build
cd frontend
npm run typecheck
npm run lint
NEXT_EXPORT=true npm run build
```

---

## 6. Unified Render Deployment (Single Docker Web Service)

The root [Dockerfile](Dockerfile) and [render.yaml](render.yaml) build and serve both the Next.js frontend and FastAPI backend from **one Render Web Service**:

- **Stage 1 (`node:20-alpine`):** Installs frontend dependencies and exports static UI into `frontend/out/`.
- **Stage 2 (`python:3.11-slim`):** Installs `requirements.txt`, copies `backend/` and `frontend/out/`, and starts `uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-10000}`.
- **Health Check Path:** `/health`
- **Environment Variables:** `ENVIRONMENT=production`
