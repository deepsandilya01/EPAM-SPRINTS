# RE:Flow — Supply Chain Graph & Disruption Simulation Engine

**RE:Flow** (Team PHOTON — EPAM Sprints) is a multi-tier supply chain dependency mapping and temporal disruption simulation platform. It models multi-tier supply chain topologies as a Directed Acyclic Graph (DAG) in NetworkX, propagates downstream disruption ripples, simulates hourly component inventory depletion, identifies breached customer order commitments, and computes the remaining intervention window ($\Delta T$).

---

## 1. Technology Stack

- **Backend API**: Python 3.11+ with **FastAPI** and **Uvicorn** (`backend/app/main.py`)
- **Graph Engine**: NetworkX (`DiGraph`, 19 nodes / 21 edges canonical baseline)
- **Domain & API Contracts**: Dataclasses (`backend/app/models/nodes.py`, `edges.py`) + Pydantic v2 (`backend/app/models/`, `backend/app/schemas/`)
- **Frontend UI**: Separate **Next.js 15** (App Router) + **React 19** + **TypeScript** + **Tailwind CSS** + **Redux Toolkit** + **D3.js v7** application (`frontend/`)
- **Deployment**: Dual-service **Render** blueprint (`render.yaml`) — `reflow-backend` (FastAPI) and `reflow-frontend` (Next.js)
- **Reference Materials & Sprint Artifacts**: [Team PHOTON Shared Google Drive](https://drive.google.com/drive/folders/1gePW7NwoHvVhRy15C3S5FoWbPdze2F4Z?usp=sharing) | [Sprint 2 Evidence](docs/SPRINT2_EVIDENCE.md) | [SLA Benchmark Report](docs/reports/simulation_report.md)

---

## 2. Sprint 2 Simulation Capabilities & Endpoints

When a Tier-1 supplier experiences a disruption (canonical benchmark: `SUP-01`, `SUPPLIER_DELAY`, `8.0` hours), the backend executes a 5-stage pipeline (`backend/app/simulation/engine.py`) against a read-only copy of the canonical 4-tier supply chain graph:

1. **Disruption Validation** (`events.py`): Validates supplier IDs against the scenario dataset and delay inputs via Pydantic.
2. **Ripple Propagation** (`ripple.py`): Cycle-safe BFS identifying downstream affected parts, finished products, and orders.
3. **Inventory Depletion** (`inventory.py`): Discrete 73-step (`hour 0..72`) hourly burn calculation on the critical component (`PART-05`, `stockout_hour = 8.0`).
4. **Stockout & Order Breach Prediction** (`stockout.py`): Matches affected orders against recovery availability (`ORD-01`, `ORD-02` breached in benchmark).
5. **Intervention Window** (`intervention.py`): Computes $\Delta T = T_{\text{stockout}} - T_{\text{current}} - t_{\text{recovery}} = +3.0\text{h}$ (`FEASIBLE`).

### Primary Sprint 2 Simulation Endpoints

| Method | Endpoint | Alias | Description |
|---|---|---|---|
| `POST` | `/api/v1/simulation/disrupt` | `/api/disruptions` | Executes the 5-stage disruption simulation pipeline for a supplier delay request and returns event, ripple impact, 73-hour depletion timeline, stockout prediction, intervention window, and execution latency. |
| `GET` | `/api/v1/simulation/benchmark` | `/api/disruptions/benchmark` | Runs the canonical 8-hour `SUP-01` benchmark scenario and returns the deterministic oracle response. |

### Existing Graph, Traversal, Validation & Telemetry Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | API service metadata and documentation links. |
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

## 3. Repository Layout

```text
EPAM-SPRINTS/
├── .github/
│   └── workflows/
│       └── ci.yml                          # GitHub Actions CI (Python 3.11, ruff, pytest)
├── backend/
│   ├── app/
│   │   ├── main.py                         # FastAPI entrypoint, CORS middleware & error handlers
│   │   ├── api/
│   │   │   ├── __init__.py                 # /api router aggregation
│   │   │   └── routes/                     # benchmarks, disruptions, graph, health, traversal, validation
│   │   ├── benchmarks/                     # Graph construction & traversal benchmark helpers
│   │   ├── core/                           # Config, constants, domain exceptions
│   │   ├── data/
│   │   │   ├── loader.py                   # Canonical scenario dataset loader
│   │   │   ├── datasets/
│   │   │   │   └── scenario_dataset.json   # Canonical 19-node, 21-edge dataset & simulation config
│   │   │   └── schemas/graph_schema.json   # JSON Schema definition
│   │   ├── graph/                          # NetworkX builder, operations, BFS traversal
│   │   ├── models/                         # Domain dataclasses & Pydantic v2 simulation models
│   │   ├── schemas/                        # Request/response Pydantic schemas
│   │   ├── services/                       # GraphService, SimulationService, ValidationService, BenchmarkService
│   │   ├── simulation/                     # events, ripple, inventory, stockout, intervention, engine
│   │   └── validation/                     # DAG acyclicity, node/edge validation & reporting
│   ├── benchmarks/
│   │   ├── __init__.py
│   │   └── benchmark_simulation.py         # 1,000-run Sprint 2 simulation pipeline SLA benchmark
│   ├── reports/                            # Saved JSON validation & benchmark reports
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── test_simulation_engine.py       # AC-01..AC-10 acceptance tests
│   │   ├── test_benchmark_8hr.py           # 8-hour oracle & supplier isolation integration tests
│   │   ├── fixtures/                       # sample_scenario.json, photon_sprint1_graph_data.json
│   │   ├── integration/test_api.py         # FastAPI graph & endpoint integration tests
│   │   └── unit/                           # Domain models, schemas, simulation stage unit tests
│   └── pytest.ini
├── docs/
│   ├── SPRINT2_EVIDENCE.md                 # AC-01..AC-10 test & benchmark evidence
│   ├── TEAM_PHOTON_SPRINT_2_TEAM_RESPONSIBILITIES.md
│   ├── archive/team-responsibilities.md    # Archived Sprint 1 allocation guide
│   └── reports/simulation_report.md        # Sprint 2 SLA performance report
├── frontend/                               # Standalone Next.js + TypeScript + D3.js UI
│   ├── src/
│   │   ├── app/                            # Next.js App Router & /api proxy route
│   │   └── features/                       # dashboard, simulation, settings, shared
│   └── package.json
├── scripts/
│   ├── demo_simulation.py                  # CLI demo running 8h SUP-01 simulation via engine
│   ├── run_benchmarks.py                   # Sprint 1 graph traversal benchmark CLI
│   ├── run_local.py                        # Local server helper
│   └── validate_graph.py                   # Standalone DAG & baseline count validator CLI
├── pyproject.toml                          # Packaging, pytest & ruff configuration
├── render.yaml                             # Two-service Render deployment blueprint
└── requirements.txt                        # Python runtime, pytest & ruff dependencies
```

---

## 4. Running Locally (Windows PowerShell & Linux/macOS)

### Prerequisites

- Python `3.11+`
- Node.js `20+` and `npm` (for `frontend/`)

### Setup Virtual Environment

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
```

**Linux / macOS (bash):**
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### Run Backend API (FastAPI on Port 5001)

**Windows (PowerShell):**
```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 5001 --reload
```

**Linux / macOS (bash):**
```bash
.venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 5001 --reload
```

API endpoints & interactive docs:
- Swagger UI: `http://127.0.0.1:5001/docs`
- Health check: `http://127.0.0.1:5001/api/health`
- Simulation benchmark: `http://127.0.0.1:5001/api/v1/simulation/benchmark`

### Run Frontend UI (Next.js on Port 3000)

Copy `frontend/.env.local.example` to `frontend/.env.local` (sets `NEXT_PUBLIC_API_BASE_URL=http://localhost:5001`).

**Windows (PowerShell) & Linux / macOS (bash):**
```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

---

## 5. Testing, Validation & Benchmarking

**Windows (PowerShell):**
```powershell
# Run full pytest test suite
.\.venv\Scripts\python.exe -m pytest backend/tests -q

# Validate canonical DAG structure & baseline counts
.\.venv\Scripts\python.exe scripts/validate_graph.py

# Run 1,000-iteration Sprint 2 simulation SLA benchmark (< 25 ms target)
.\.venv\Scripts\python.exe backend/benchmarks/benchmark_simulation.py

# Run Sprint 1 graph traversal benchmark & Sprint 2 simulation demo
.\.venv\Scripts\python.exe scripts/run_benchmarks.py --iterations 100 --warmup 10
.\.venv\Scripts\python.exe scripts/demo_simulation.py

# Lint check
.\.venv\Scripts\python.exe -m ruff check backend scripts
```

**Linux / macOS (bash):**
```bash
# Run full pytest test suite
.venv/bin/python -m pytest backend/tests -q

# Validate canonical DAG structure & baseline counts
.venv/bin/python scripts/validate_graph.py

# Run 1,000-iteration Sprint 2 simulation SLA benchmark (< 25 ms target)
.venv/bin/python backend/benchmarks/benchmark_simulation.py

# Run Sprint 1 graph traversal benchmark & Sprint 2 simulation demo
.venv/bin/python scripts/run_benchmarks.py --iterations 100 --warmup 10
.venv/bin/python scripts/demo_simulation.py

# Lint check
.venv/bin/python -m ruff check backend scripts
```
