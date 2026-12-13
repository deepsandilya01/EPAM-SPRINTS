# Team Photon — Sprint 2 End-to-End Workflow & Execution Sequence

**Project:** RE:Flow — Temporal Disruption Simulation & Intervention Window Engine  
**Branch:** `ansh`  
**Related Documents:**
- [TEAM_PHOTON_SPRINT_2_TEAM_RESPONSIBILITIES.md](../sprints/sprint-2/TEAM_PHOTON_SPRINT_2_TEAM_RESPONSIBILITIES.md)
- [TEAM_PHOTON_SPRINT_3_EXECUTION_PLAN.md](../sprints/sprint-3/TEAM_PHOTON_SPRINT_3_EXECUTION_PLAN.md)
- [SPRINT2_EVIDENCE.md](../sprints/sprint-2/SPRINT2_EVIDENCE.md)
- [simulation_report.md](../reports/simulation_report.md)

---

## 1. Sprint 2 Overview & Canonical Benchmark Oracle

Sprint 2 transforms the Sprint 1 static supply-chain graph into an interactive temporal simulation engine capable of predicting inventory depletion, customer order breaches, and intervention feasibility windows in **under 25.0 ms**.

| Parameter / Metric | Benchmark Value (`SUP-01`, 8.0h delay) | Source File |
|---|---|---|
| Disrupted Supplier | `SUP-01` (`recovery_lead_time_hours: 5.0`) | `backend/app/data/datasets/scenario_dataset.json` |
| Critical Part | `PART-05` (`initial_stock_units: 10.0`, `hourly_consumption_units: 1.25`) | `backend/app/simulation/engine.py` |
| Depletion Horizon | 73 hourly points (`h = 0..72`) | `backend/app/simulation/inventory.py` |
| Stockout Hour (`t_stockout`) | `8.0` hours | `backend/app/simulation/stockout.py` |
| Downstream Orders Evaluated | `ORD-01` .. `ORD-06` | `backend/app/data/datasets/scenario_dataset.json` |
| Recovery Threshold | `8.0 + 5.0 = 13.0` hours | `backend/app/simulation/stockout.py` |
| Breached Orders (`total_breached = 2`) | `ORD-01` (`10.0h`), `ORD-02` (`12.0h`) | `backend/app/simulation/stockout.py` |
| Intervention Window (`ΔT`) | `8.0 - 0.0 - 5.0 = +3.0` hours (`FEASIBLE`, `is_feasible = True`) | `backend/app/simulation/intervention.py` |
| Pipeline Latency SLA | `< 25.0 ms` (`1000/1000` runs under 25ms; P50 `0.1516 ms`, P95 `0.316545 ms`, P99 `0.556793 ms`, Max `1.1341 ms`) | `backend/reports/simulation_benchmark_report.json` |

---

## 2. Build Order & Team Dependency Workflow (Tiers 1–6)

Development in Sprint 2 follows a strict 6-tier dependency chain across all 12 Team Photon members so downstream modules always receive finalized upstream models and datasets.

```mermaid
flowchart TD
    T1A["Tier 1 (Days 1-2): Kanak — Scenario Dataset & Loader"]
    T1B["Tier 1 (Days 1-2): Divyanshu — Disruption Event Model & Factory"]
    T2A["Tier 2 (Days 3-4): Aadee — Ripple BFS Propagator"]
    T2B["Tier 2 (Days 3-4): Sonal — Hourly Inventory Depletion"]
    T3A["Tier 3 (Days 5-6): Anushka — Stockout & Order Breach Predictor"]
    T3B["Tier 3 (Days 5-6): Mishti — Intervention Window (Delta T)"]
    T4A["Tier 4 (Days 7-8): Ansh — Engine Pipeline & SimulationService"]
    T4B["Tier 4 (Days 7-8): Preetam — FastAPI Schemas & Routes"]
    T5A["Tier 5 (Days 9-10): Deep — Next.js Simulation UI & Proxy"]
    T5B["Tier 5 (Days 9-10): Soumya — Engine & Benchmark Tests"]
    T5C["Tier 5 (Days 9-10): Shanu — Latency Benchmarks & Reports"]
    T6["Tier 6 (Days 11-12): Sumit — CI Gate, README & Sprint Evidence"]

    T1A --> T1B
    T1A --> T2B
    T1B --> T2A
    T2A --> T2B
    T2A --> T3A
    T2B --> T3A
    T3A --> T3B
    T1B --> T4A
    T2A --> T4A
    T2B --> T4A
    T3A --> T4A
    T3B --> T4A
    T4A --> T4B
    T4B --> T5A
    T4A --> T5B
    T4B --> T5B
    T4A --> T5C
    T5A --> T6
    T5B --> T6
    T5C --> T6
```

### Complete Member-to-File Ownership & Dependency Matrix

| Tier (Days) | Member | Role | Depends On | Files Owned (Actual Repo Paths) | Key Symbols / Artifacts |
|---|---|---|---|---|---|
| **Tier 1 (1–2)** | **Kanak** | Scenario Data Architect | Sprint 1 Graph & Loader | `backend/app/data/datasets/scenario_dataset.json`, `backend/app/data/loader.py` | `load_scenario_dataset()` |
| **Tier 1 (1–2)** | **Divyanshu** | Disruption Event & Validation Lead | Kanak (`load_scenario_dataset`) | `backend/app/models/disruption.py`, `backend/app/simulation/__init__.py`, `backend/app/simulation/events.py` | `DisruptionEvent`, `_load_valid_supplier_ids()`, `create_disruption_event()` |
| **Tier 2 (3–4)** | **Aadee** | Ripple Propagation Engineer | Divyanshu (`DisruptionEvent`), Sprint 1 Graph | `backend/app/models/impact.py`, `backend/app/simulation/ripple.py` | `propagate_ripple_effect()` |
| **Tier 2 (3–4)** | **Sonal** | Inventory Depletion Modeler | Kanak (parts/stock), Aadee (impacted nodes) | `backend/app/models/inventory.py`, `backend/app/simulation/inventory.py` | `HourlyStockPoint`, `simulate_inventory_depletion()` |
| **Tier 3 (5–6)** | **Anushka** | Stockout & Order Impact Analyst | Aadee (impacted orders), Sonal (hourly curve) | `backend/app/models/stockout.py`, `backend/app/simulation/stockout.py` | `predict_stockout_and_orders()` |
| **Tier 3 (5–6)** | **Mishti** | Intervention Window Calculator | Anushka (`t_stockout`), Kanak (`recovery_lead_time_hours`) | `backend/app/models/intervention.py`, `backend/app/simulation/intervention.py` | `calculate_intervention_window()` |
| **Tier 4 (7–8)** | **Ansh** | Engine Pipeline & Service Lead | Divyanshu, Aadee, Sonal, Anushka, Mishti | `backend/app/simulation/engine.py`, `backend/app/services/simulation_service.py`, `backend/app/main.py` | `run_disruption_simulation()`, `SimulationService`, FastAPI bootstrap |
| **Tier 4 (7–8)** | **Preetam** | FastAPI Schemas & Simulation Routes | Ansh (`SimulationService`) | `backend/app/schemas/disruption.py`, `backend/app/api/routes/disruptions.py`, `backend/app/api/__init__.py` | `DisruptionRequest`, `SimulationResponse`, `/api/v1/simulation/*` |
| **Tier 5 (9–10)** | **Deep** | Frontend Simulation UI Lead | Preetam (API contract) | `frontend/src/features/simulation/**`, `frontend/src/app/api/[...path]/route.ts` | `SimulationPage`, D3 charts, Redux slice, API proxy |
| **Tier 5 (9–10)** | **Soumya** | Simulation Unit & Oracle QA | Ansh (engine), Preetam (routes) | `backend/tests/test_simulation_engine.py`, `backend/tests/test_benchmark_8hr.py`, `backend/tests/unit/test_engine_unit.py` | Automated pytest & 8hr oracle suite |
| **Tier 5 (9–10)** | **Shanu** | Latency Performance Engineer | Ansh (`run_disruption_simulation`) | `backend/benchmarks/benchmark_simulation.py`, `backend/reports/simulation_benchmark_report.json`, `docs/reports/simulation_report.md` | 1,000-run benchmark & percentile report |
| **Tier 6 (11–12)** | **Sumit** | CI Gatekeeper & Release Doc Lead | Deep, Soumya, Shanu | `.github/workflows/ci.yml`, `README.md`, `docs/SPRINT2_EVIDENCE.md` | CI workflow, release sign-off evidence |

---

## 3. Runtime Order of Events & File Execution Sequence

At runtime, Sprint 2 executes across three distinct phases: **Phase A (Server Bootstrap)**, **Phase B (Live Simulation Request)**, and **Phase C (Offline Verification & Benchmarking)**.

```mermaid
sequenceDiagram
    actor User
    participant UI as "SimulationPage & API Client (Deep)"
    participant Proxy as "Next.js API Proxy (Deep)"
    participant Route as "disruptions.py (Preetam)"
    participant Svc as "SimulationService (Ansh)"
    participant Events as "events.py (Divyanshu)"
    participant Engine as "engine.py (Ansh)"
    participant Ripple as "ripple.py (Aadee)"
    participant Inv as "inventory.py (Sonal)"
    participant Stock as "stockout.py (Anushka)"
    participant Intv as "intervention.py (Mishti)"

    User->>UI: Submit supplier_id + delay_hours (or click Benchmark)
    UI->>Proxy: POST /api/v1/simulation/disrupt
    Proxy->>Route: Forward JSON DisruptionRequest
    Route->>Svc: simulate_from_params(...)
    Svc->>Events: create_disruption_event(...)
    Events-->>Svc: Validated DisruptionEvent
    Svc->>Engine: run_disruption_simulation(event, cached graph, cached scenario)
    Engine->>Ripple: 1. propagate_ripple_effect(graph, event)
    Ripple-->>Engine: Affected nodes + cascade depths
    Engine->>Inv: 2. simulate_inventory_depletion(...) [73 hourly points]
    Inv-->>Engine: HourlyStockPoint curve (h=0..72)
    Engine->>Stock: 3. predict_stockout_and_orders(...)
    Stock-->>Engine: stockout_hour + breached orders
    Engine->>Intv: 4. calculate_intervention_window(...)
    Intv-->>Engine: delta_t + status + is_feasible
    Engine-->>Svc: Unified result dict + timing (< 25ms)
    Svc-->>Route: SimulationResponse payload
    Route-->>Proxy: HTTP 200 JSON
    Proxy-->>UI: Typed response -> Redux state -> D3/gauge/table render
```

### Phase A: Server Startup & Graph/Dataset Warmup (Once at Boot)

1. **`backend/app/main.py` (Ansh)** initializes the FastAPI application, configures `CORSMiddleware`, registers exception handlers, mounts `/`, `/health`, and `api_router`, and eagerly imports `simulation_service`.
2. **`backend/app/api/__init__.py` (Preetam)** mounts `graph_router`, `traversal_router`, `validation_router`, `benchmarks_router`, `health_router`, and `disruptions_router` under `APIRouter(prefix="/api")`.
3. **`backend/app/services/simulation_service.py` (Ansh)** instantiates `SimulationService`, caching:
   - `self._graph = graph or service_instance.get_graph()` (from Sprint 1 `backend/app/services/graph_service.py`)
   - `self._scenario = scenario or load_scenario_dataset()`
4. **`backend/app/data/loader.py` (Kanak)** reads `backend/app/data/datasets/scenario_dataset.json` via `load_scenario_dataset()`, supplying valid supplier IDs, part stock/burn rates, `recovery_lead_time_hours`, and `ORD-01..ORD-06` deadlines. Keeping the graph and dataset warm in memory avoids disk/graph rebuild I/O on each request and keeps runtime execution sub-millisecond.

### Phase B: Live Simulation Request Execution Sequence (Step-by-Step)

When a user triggers a custom simulation or the canonical 8-hour benchmark from the UI or REST API, files execute in the exact order below:

1. **UI Trigger & Redux Dispatch — Deep**
   - `frontend/src/features/simulation/pages/SimulationPage.tsx` and `DisruptionForm.tsx` capture the selected supplier and delay parameters (or trigger the canonical benchmark preset).
   - `frontend/src/features/simulation/slices/simulationSlice.ts` dispatches the async thunk backed by `frontend/src/features/simulation/services/simulationApi.ts` (`runDisruptionSimulation()` or `runBenchmarkSimulation()`).
2. **Next.js API Proxy — Deep**
   - Requests to `/api/v1/simulation/disrupt` or `/api/v1/simulation/benchmark` pass through `frontend/src/app/api/[...path]/route.ts`, which forwards the call to `BACKEND_HOST`.
3. **API Schema Validation & Routing — Preetam**
   - `backend/app/schemas/disruption.py` validates the incoming JSON payload against `DisruptionRequest` (or skips body parsing on the benchmark GET route).
   - `backend/app/api/routes/disruptions.py` handles:
     - `POST /v1/simulation/disrupt` (alias `/disruptions`) -> calls `simulation_service.simulate_from_params(...)`
     - `GET /v1/simulation/benchmark` (alias `/disruptions/benchmark`) -> calls `simulation_service.simulate_benchmark()`
4. **Service Lock & Event Construction — Ansh -> Divyanshu**
   - `backend/app/services/simulation_service.py` acquires `_SIM_LOCK` inside `simulate_from_params()` / `simulate_benchmark()` and delegates event creation before calling `simulate()`.
   - `backend/app/simulation/events.py` loads allowed supplier IDs via `_load_valid_supplier_ids()` (using Kanak's `load_scenario_dataset()`) and validates/instantiates `DisruptionEvent` (`backend/app/models/disruption.py`) via `create_disruption_event()`.
5. **Orchestration Pipeline Entry — Ansh**
   - `backend/app/simulation/engine.py` invokes `run_disruption_simulation(event, graph, scenario, *, simulation_horizon_hours=None)` and starts per-stage timing telemetry (`timing`, `under_25ms`).
6. **Stage 1: Ripple BFS Traversal — Aadee**
   - `backend/app/simulation/ripple.py` runs `propagate_ripple_effect(graph, event)` using cycle-safe BFS (`visited: Set[str] = set()`) starting at the disrupted supplier node, populating `backend/app/models/impact.py` with impacted downstream parts/orders and hop depths.
7. **Stage 2: Critical Part Lookup & 73-Hour Inventory Depletion — Ansh -> Sonal**
   - `backend/app/simulation/engine.py` filters affected parts via `_extract_parts_for_supplier(...)` and selects the bottleneck part via `_find_critical_part(...)` (for `SUP-01`, `PART-05`).
   - `backend/app/simulation/inventory.py` runs `simulate_inventory_depletion(...)`, computing **73 hourly `HourlyStockPoint` entries** (`h = 0..72`, `backend/app/models/inventory.py`).
8. **Stage 3: Stockout & Order Breach Prediction — Ansh -> Anushka**
   - `backend/app/simulation/engine.py` extracts order deadlines (`_extract_order_deadlines`) and recovery lead time (`_get_recovery_lead_time`).
   - `backend/app/simulation/stockout.py` runs `predict_stockout_and_orders(depletion, impact, order_deadlines, recovery_lead_time_hours=5.0)`, returning `stockout_hour` (`8.0` on benchmark) and evaluating breached orders (`ORD-01` at `10.0h`, `ORD-02` at `12.0h`) into `backend/app/models/stockout.py`.
9. **Stage 4: Intervention Window Calculation — Mishti**
   - `backend/app/simulation/intervention.py` runs `calculate_intervention_window()`, computing:
     $$\Delta T = t_{\text{stockout}} - \text{current\_hour} - \text{recovery\_lead\_time\_hours}$$
     For the benchmark oracle: `ΔT = 8.0 - 0.0 - 5.0 = +3.0 hours`, `status = "FEASIBLE"`, `is_feasible = True` (`backend/app/models/intervention.py`).
10. **Response Assembly & Frontend Render — Ansh -> Preetam -> Deep**
    - `backend/app/simulation/engine.py` packages the unified dictionary (`timing`, `under_25ms`) back through `simulation_service.py` -> `backend/app/api/routes/disruptions.py` -> `SimulationResponse` (`backend/app/schemas/disruption.py`).
    - On the client, `frontend/src/features/simulation/simulationSchema.ts` validates the response, `simulationSlice.ts` + `simulationSelectors.ts` update Redux state, and UI components render:
      - `InventoryDepletionChart.tsx` (73-hour depletion trajectory + stockout line)
      - `TimelineScrubber.tsx` (interactive hourly inspection)
      - `InterventionGauge.tsx` (`ΔT` feasibility indicator)
      - `AffectedOrdersTable.tsx` (`ORD-01..ORD-06` breach status)

### Phase C: Offline Verification, Benchmarking & CI Gate Sequence

1. **Automated Unit & Oracle Tests — Soumya**
   - `backend/tests/unit/test_engine_unit.py` validates unit helpers and simulation stages.
   - `backend/tests/test_simulation_engine.py` tests edge cases, cycle safety, and endpoint contracts.
   - `backend/tests/test_benchmark_8hr.py` asserts exact Sprint 2 benchmark numbers (`PART-05` stockout at `8.0h`, `ORD-01` & `ORD-02` breached, `ΔT = +3.0h` `FEASIBLE`, `< 25.0 ms`).
2. **Performance Profiling — Shanu**
   - `backend/benchmarks/benchmark_simulation.py` executes 1,000 timed runs of `run_disruption_simulation()`.
   - Results are written to `backend/reports/simulation_benchmark_report.json` (`1000/1000` under `25.0 ms`; P50 `0.1516 ms`, P95 `0.316545 ms`, P99 `0.556793 ms`, Max `1.1341 ms`) and summarized in `docs/reports/simulation_report.md`.
3. **CI Pipeline & Sprint Evidence — Sumit**
   - `.github/workflows/ci.yml` gates merges on backend tests, lint/type checks, and frontend verification.
   - `README.md` and `docs/SPRINT2_EVIDENCE.md` document verified Sprint 2 deliverables and acceptance criteria (`AC-01`..`AC-10`).

---

## 4. Acceptance Criteria Verification Map

| Acceptance ID | Criterion | Runtime / Test File | Owner(s) |
|---|---|---|---|
| **AC-01** | Validated `DisruptionEvent` creation & invalid supplier rejection | `backend/app/simulation/events.py` | Divyanshu, Kanak |
| **AC-02** | Cycle-safe BFS downstream ripple propagation | `backend/app/simulation/ripple.py` | Aadee |
| **AC-03** | 73-hour inventory depletion curve (`h = 0..72`) | `backend/app/simulation/inventory.py` | Sonal |
| **AC-04** | Stockout hour & breached customer orders (`ORD-01`, `ORD-02`) | `backend/app/simulation/stockout.py` | Anushka |
| **AC-05** | Intervention window `ΔT` & `FEASIBLE` classification (`+3.0h`) | `backend/app/simulation/intervention.py` | Mishti |
| **AC-06** | End-to-end orchestration under `25.0 ms` SLA | `backend/app/simulation/engine.py`, `backend/app/services/simulation_service.py` | Ansh |
| **AC-07** | Typed REST endpoints (`/api/v1/simulation/disrupt`, `/benchmark`) | `backend/app/api/routes/disruptions.py`, `backend/app/schemas/disruption.py` | Preetam |
| **AC-08** | Interactive frontend simulation views & proxy | `frontend/src/features/simulation/**`, `frontend/src/app/api/[...path]/route.ts` | Deep |
| **AC-09** | Canonical 8-hour benchmark oracle & unit/integration pytest pass | `backend/tests/test_benchmark_8hr.py`, `test_simulation_engine.py`, `unit/test_engine_unit.py` | Soumya |
| **AC-10** | 1,000-run benchmark report & CI/evidence sign-off | `backend/benchmarks/benchmark_simulation.py`, `docs/SPRINT2_EVIDENCE.md`, `.github/workflows/ci.yml` | Shanu, Sumit |

---

## 5. Planning Spec vs. Actual Repository Implementation Notes

When reconciling the original Sprint 2 planning specification with the implemented codebase on branch `ansh`, note three structural improvements made during execution:

1. **Frontend Architecture (Deep):** Instead of standalone HTML/vanilla JS (`sprint-2-demo.html` + `js/*.js`), Sprint 2 shipped inside the production Next.js App Router + TypeScript + Redux Toolkit + D3.js architecture under `frontend/src/features/simulation/` and `frontend/src/app/api/[...path]/route.ts`.
2. **Router Prefix Layout (Preetam):** Rather than putting the full `/api/v1/simulation` prefix directly on `disruptions.py`, `backend/app/api/__init__.py` centralizes the `/api` prefix and `backend/app/api/routes/disruptions.py` registers `/v1/simulation/disrupt` (alias `/disruptions`) and `/v1/simulation/benchmark` (alias `/disruptions/benchmark`).
3. **Dataset Part IDs & Test Layout (Kanak / Soumya):** `scenario_dataset.json` uses `PART-01`..`PART-05` (`PART-05` is the critical benchmark bottleneck with `10.0` initial stock and `1.25/hr` burn) rather than `P-01`, and engine unit tests are organized at `backend/tests/unit/test_engine_unit.py` alongside `backend/tests/test_simulation_engine.py` and `backend/tests/test_benchmark_8hr.py`.
