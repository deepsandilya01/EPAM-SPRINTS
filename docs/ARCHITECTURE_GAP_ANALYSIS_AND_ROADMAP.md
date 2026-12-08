# TEAM PHOTON — RE:FLOW
## ARCHITECTURE IMPLEMENTATION GAP ANALYSIS & FUTURE DESIGN ROADMAP
**Document Type:** Software Architecture Audit & Implementation Gap Analysis  
**Baseline Reference:** Architecture Design Document Version 1.0 (Approved and Frozen)  
**System Name:** RE:Flow — Proactive Supply-Chain Decision, Ripple & Recovery Intelligence System  
**Evaluation Scope:** Codebase State (Sprint 1 & Sprint 2 Implementation) vs. Architecture Baseline V1.0  
**Compliance Directive:** Zero code changes and strict directory structure preservation enforced.

---

## 1. Executive Summary

An architectural audit of the current codebase (`EPAM-SPRINTS`) against the **Team Photon Architecture Design Document Version 1.0** was conducted.

### Current Implementation State (Sprint 1 & Sprint 2):
The existing codebase implements a **high-performance, in-memory algorithmic decision intelligence prototype**:
- Core graph construction and Breadth-First Search (BFS) reachability traversal using **NetworkX**.
- A 5-stage temporal disruption simulation pipeline ($< 0.3\text{ ms}$ latency): Disruption Event creation $\to$ Ripple propagation $\to$ Hourly inventory depletion $\to$ Stockout prediction $\to$ Intervention window ($\Delta T$) calculation.
- Decoupled **FastAPI** backend with REST endpoints, session cookie state persistence, and full test coverage (180 passing pytest items, 95% simulation coverage).
- Decoupled **Next.js 15 (React 19 + TypeScript + Tailwind CSS + D3.js)** frontend with an interactive dashboard, D3 force graph preview, timeline scrubber, and intervention window gauge.

### Future Architecture Scope (Stage 10+ Production Readiness):
The Architecture V1.0 baseline specifies a **Modular Monolith enterprise platform** backed by **PostgreSQL**, formal relational domain entities, multi-warehouse inventory transfer lifecycles, **Google OR-Tools** optimization, **centralized LLM adapter** integration, **human-in-the-loop governance (M10)**, and **Docker Compose** containerization. These capabilities represent the future engineering phases.

---

## 2. Complete Architecture Gap Matrix: M1 through M10

The Architecture Design Document defines **10 logical business modules** grouped under Operational Foundation, Disruption & Intelligence, and Governance. The table below details what is currently completed versus what remains to be designed and built.

| Module ID & Name | What is Completed (Current Codebase) | What is Yet to be Designed & Implemented (Future Work) |
|---|---|---|
| **M1: Supply Network & Master Data** | • Canonical JSON dataset (`scenario_dataset.json`) defining Suppliers (`SUP-01`, `SUP-02`) and Parts (`PART-01` to `PART-05`).<br>• In-memory dataclass models (`SupplierNode`, `BOMPartNode`, `SuppliesEdge`).<br>• JSON Schema validation (`backend/app/data/schemas/graph_schema.json`). | • PostgreSQL relational tables (`suppliers`, `materials`, `supplier_materials`).<br>• CRUD REST endpoints for dynamic supplier/material onboarding (`/api/v1/suppliers`, `/api/v1/materials`).<br>• Lead time, minimum order quantities (MOQ), and unit contract cost modeling.<br>• Data ingestion pipelines for enterprise ERP master data files. |
| **M2: Product & Manufacturing** | • In-memory Finished Product nodes (`PROD-01`, `PROD-02`) and `USED_IN` edges representing single-level BOM relationships.<br>• Domain models in `backend/app/models/nodes.py`. | • Multi-tier Bill of Materials (BOM) versioning and sub-assembly hierarchies.<br>• **Production Units** entities (facilities, plants, lines).<br>• **Work Orders / Production Orders** and Production Unit Assignments.<br>• Production line capacity tracking and feasible production line transfer rules. |
| **M3: Order & Commitment Management** | • Customer Order nodes (`ORD-01` to `ORD-10`) with fixed delivery deadlines and quantities in JSON dataset.<br>• Downstream order reachability and breach identification. | • Relational `customers`, `customer_orders`, and `order_lines` tables.<br>• Order lifecycle state machine (`PENDING`, `CONFIRMED`, `IN_PRODUCTION`, `SHIPPED`, `DELIVERED`).<br>• Partial order fulfillment rules, priority ranking, and customer SLA penalty tracking. |
| **M4: Inventory & Warehouse Management** | • Discrete-time hourly inventory depletion simulation (`inventory.py`) tracking single-part burn over a 72h horizon.<br>• `supply_blocked` hourly flags and `stockout_hour` calculation. | • Relational `warehouses` and `inventory` tables.<br>• Multi-warehouse inventory visibility across physical, reserved, and damaged stock:$$\text{Available} = \text{Physical} - \text{Reserved} - \text{Damaged}$$• **Inventory Transfer Lifecycle** state machine (`CREATED` $\to$ `DISPATCHED` $\to$ `IN_TRANSIT` $\to$ `RECEIVED`) preventing in-transit double counting.<br>• Warehouse stock movements audit log. |
| **M5: Shipment & Fulfillment Management** | • Conceptually fulfilled via `FULFILLS` edges from Finished Products to Orders. | • Dedicated `shipments` and `shipment_allocations` domain models.<br>• Dispatch, in-transit tracking, carrier milestones, and estimated vs. actual arrival.<br>• Delivery delay detection alerting upstream ripple modules.<br>• Consolidated shipments across multiple customer orders. |
| **M6: Disruption & Event Management** | • `DisruptionEvent` Pydantic model and factory (`events.py`) supporting `SUPPLIER_DELAY`, `CAPACITY_DROP`, `FORCE_MAJEURE`.<br>• Parameterized disruption generation via `POST /api/v1/simulation/disrupt`. | • Persistent disruption event registry in PostgreSQL (`disruption_events`).<br>• Automated disruption detection triggers based on delayed shipments or sensor telemetry.<br>• Disruption lifecycle tracking (`DETECTED`, `ASSESSING`, `RECOVERING`, `RESOLVED`, `CLOSED`).<br>• Historical disruption timeline logging. |
| **M7: Graph & Ripple Intelligence** | • **NetworkX DiGraph** in-memory graph representation.<br>• High-performance BFS downstream traversal (`ripple.py`).<br>• Multi-parent / cycle protection via visited set.<br>• Entity categorization (`affected_parts`, `affected_products`, `affected_orders`). | • Graph synchronization engine keeping in-memory NetworkX synchronized with PostgreSQL transactional changes.<br>• Incremental graph updating (subgraph invalidation) without full rebuilds.<br>• Graph path explainability detailing exact multi-tier failure paths.<br>• Evaluated transition to persistent graph databases (Neo4j) for Phase 2. |
| **M8: Impact & Risk Assessment** | • Critical part identification (first to reach stockout).<br>• Customer order breach prediction based on recovery threshold:$$\text{Threshold} = T_{\text{stockout}} + t_{\text{recovery}}$$<br>• Intervention window calculation ($\Delta T = T_{\text{stockout}} - T_{\text{current}} - t_{\text{recovery}}$).<br>• Status classification (`FEASIBLE`, `CRITICAL`, `BREACHED`). | • Multi-dimensional financial risk scoring (lost revenue, late-delivery penalties, idle factory overhead).<br>• Cumulative customer commitment risk scores.<br>• Historical impact assessment snapshot storage in PostgreSQL (`impact_assessments`, `impact_details`).<br>• Machine Learning based risk forecasting (planned for Phase 2). |
| **M9: Recovery Planning & Optimization** | • Baseline recovery status classification based on intervention window sign. | • **Google OR-Tools** linear/constraint optimization engine.<br>• Multiple recovery strategy generators:<br>  1. Alternate supplier expedited sourcing.<br>  2. Inventory re-allocation / inter-warehouse transfer.<br>  3. Production unit reassignment.<br>  4. Customer order rescheduling.<br>• **Centralized AI / LLM Adapter** (Gemini/Claude) for heuristic recovery generation.<br>• **Deterministic Feasibility Validator** rejecting AI suggestions that violate physical lead times, capacities, or stock limits.<br>• What-If scenario evaluation and side-by-side cost/time tradeoff matrices. |
| **M10: Governance & Recovery Verification** | • Verification test suites (AC-01 through AC-10).<br>• Graph validation policy and integrity checks. | • Formal **Human-in-the-Loop Approval Workflows** (`PENDING_APPROVAL`, `APPROVED`, `REJECTED`).<br>• Role-Based Access Control (RBAC): Planner submits, Director approves.<br>• Immutable Audit Trail (`audit_records`) capturing timestamp, actor, action, and rationale.<br>• Post-execution verification tracking expected vs. actual recovery outcomes.<br>• Operational execution status consumption from M2, M4, and M5. |

---

## 3. High-Level System Architecture Comparison

```
+----------------------------------------------------------------------------------------------------+
|                                    HIGH-LEVEL ARCHITECTURE                                         |
+----------------------------------------------------------------------------------------------------+
|                                                                                                    |
|  FRONTEND LAYER                                                                                    |
|  [ COMPLETED ]: Next.js 15, TypeScript, Tailwind CSS, Redux Toolkit, D3.js Charts, Lucide Icons    |
|  [ FUTURE ]:    React Flow (interactive node graph), Plotly.js analytics, shadcn/ui forms         |
|                                                                                                    |
|                                            ▲                                                       |
|                                            │ REST / JSON (HTTP)                                    |
|                                            ▼                                                       |
|                                                                                                    |
|  API LAYER                                                                                         |
|  [ COMPLETED ]: FastAPI, Pydantic v2 schemas, /api/v1/simulation/*, CORS middleware, Cookie sync   |
|  [ FUTURE ]:    JWT Authentication, RBAC middleware, API Rate Limiting, Asynchronous Polling Jobs  |
|                                                                                                    |
|                                            ▲                                                       |
|                                            │ In-Process Calls                                      |
|                                            ▼                                                       |
|                                                                                                    |
|  APPLICATION & WORKFLOW LAYER                                                                      |
|  [ COMPLETED ]: SimulationService, GraphService, In-memory BFS Orchestrator                        |
|  [ FUTURE ]:    Central Workflow Orchestrator (Detect -> Map -> Predict -> Intervene -> Approve)   |
|                                                                                                    |
|                                            ▲                                                       |
|                                            │ Modular Monolith Contracts                            |
|                                            ▼                                                       |
|                                                                                                    |
|  BUSINESS & INTELLIGENCE MODULES (M1 - M10)                                                        |
|  [ COMPLETED ]: In-memory M6 (Events), M7 (Ripple BFS), M4 (Depletion), M8 (Stockout & Window)     |
|  [ FUTURE ]:    M1, M2, M3, M5, M9 (OR-Tools + LLM Adapter), M10 (Approval & Audit Records)        |
|                                                                                                    |
|                                            ▲                                                       |
|                                            │ Repositories / Read Services                          |
|                                            ▼                                                       |
|                                                                                                    |
|  DATA & PERSISTENCE LAYER                                                                          |
|  [ COMPLETED ]: In-Memory NetworkX DiGraph, Static scenario_dataset.json, Session Cookies          |
|  [ FUTURE ]:    PostgreSQL (Permanent Source of Truth), SQLAlchemy 2.x, Alembic Migrations        |
|                                                                                                    |
+----------------------------------------------------------------------------------------------------+
```

---

## 4. Detailed Component Breakdown

### 4.1 Data & Storage Architecture

#### Completed:
- Canonical dataset loaded from `backend/app/data/datasets/scenario_dataset.json` containing 19 nodes and 21 edges.
- NetworkX `DiGraph` constructed in memory via `backend/app/graph/builder.py`.
- Session state persistence serialized to base64 client-side cookies (`STATE_COOKIE`).

#### To Be Designed & Implemented in Future Stages:
1. **PostgreSQL Relational Schema:**
   - Operational tables: `suppliers`, `materials`, `products`, `production_units`, `production_orders`, `warehouses`, `inventory_items`, `stock_transfers`, `customer_orders`, `order_lines`, `shipments`.
   - Intelligence & Governance tables: `disruption_events`, `impact_assessments`, `impact_details`, `recovery_plans`, `recovery_actions`, `approval_records`, `audit_records`.
2. **Object-Relational Mapping (ORM):**
   - Implement **SQLAlchemy 2.0** declarative models with logical module partitioning.
   - Implement **Alembic** migration scripts for schema version control.
3. **Database-to-Graph Hydration Pipeline:**
   - Graph engine (M7) must query PostgreSQL read services to build and update the NetworkX graph in memory, eliminating reliance on local JSON files.

---

### 4.2 Intelligence, Optimization & AI Layer

#### Completed:
- Deterministic Breadth-First Search downstream ripple traversal (`backend/app/simulation/ripple.py`).
- Deterministic hourly stock burn algorithm:
  $$\text{Stock}(h) = \max(0, \text{Stock}(h-1) - \text{consumption})$$
- Deterministic stockout hour prediction and customer order deadline breach detection (`backend/app/simulation/stockout.py`).
- Linear intervention window calculation ($\Delta T = T_{\text{stockout}} - T_{\text{current}} - t_{\text{recovery}}$).

#### To Be Designed & Implemented in Future Stages:
1. **Centralized LLM / AI Adapter:**
   - Dedicated provider-agnostic adapter (`backend/app/intelligence/llm_adapter.py`) interfacing with Gemini / Claude / OpenAI.
   - Formulates natural language explanations of downstream risks and proposes heuristic recovery actions.
2. **Deterministic Feasibility Validator:**
   - A rule-enforcement barrier that inspects every AI-suggested recovery plan against real physical constraints (supplier lead times, warehouse capacities, line changeover times, available inventory). Any infeasible plan is rejected or penalized before reaching the planner.
3. **Google OR-Tools Mathematical Optimization:**
   - Linear Programming / Mixed-Integer Programming (MIP) solver to compute mathematically optimal recovery plans minimizing:
     $$\text{Objective} = \min \left( w_1 \cdot \text{Cost} + w_2 \cdot \text{Delay Hours} + w_3 \cdot \text{Customer Penalty} \right)$$
4. **What-If Scenario Sandbox:**
   - Isolated simulation sandbox allowing planners to compare multiple candidate recovery plans side-by-side without mutating operational data.

---

### 4.3 Governance, Security & Cross-Cutting Capabilities

#### Completed:
- Input validation using **Pydantic v2** models (`DisruptionRequest`, `SimulationResponse`, etc.).
- Unit, integration, and SLA benchmark test suites using **pytest**.
- CORS middleware with configurable origin whitelists.

#### To Be Designed & Implemented in Future Stages:
1. **Authentication & Authorization:**
   - JWT (JSON Web Token) authentication endpoints (`/api/v1/auth/login`, `/api/v1/auth/refresh`).
   - Role-Based Access Control (RBAC) supporting three defined roles:
     - **Planner:** Disruption intake, impact review, scenario generation.
     - **Director:** Approval or rejection of recovery plans.
     - **Admin:** Master data configuration, user management, audit review.
2. **Human-in-the-Loop Governance Workflow (M10):**
   - Execution lock: Approved plans cannot execute automatically without recorded director authorization.
   - Immutable audit logging tracking every state transition with timestamp, actor ID, and justification.
3. **Observability & Health Monitoring:**
   - Structured JSON logging with request correlation IDs (`X-Request-ID`).
   - OpenTelemetry integration, Prometheus metrics scrape endpoints, and latency monitoring.

---

### 4.4 Frontend Architecture & User Interface

#### Completed:
- Next.js 15 App Router architecture with TypeScript (`strict: true`).
- Redux Toolkit store managing simulation parameters, timeline states, and API responses.
- Tailwind CSS enterprise dark-mode theme.
- Responsive D3.js force-directed supply chain graph rendering.
- Interactive timeline scrubber (Hour 0 to Hour 72) and dynamic intervention gauge.

#### To Be Designed & Implemented in Future Stages:
1. **React Flow Integration:**
   - Upgrade the graph visualization to **React Flow** for multi-tier hierarchical DAG layout, draggable nodes, edge labeling, and interactive collapse/expand tiers.
2. **Plotly.js Analytical Charts:**
   - Multi-metric recovery comparison charts (Cost vs. Recovery Time tradeoffs).
3. **Enterprise UI Primitives (shadcn/ui):**
   - Modal approval dialogs, multi-step recovery wizard, data tables with server-side pagination, sorting, and filtering.
4. **What-If Scenario Comparison View:**
   - Split-screen visual diff tool comparing baseline disruption consequences against proposed recovery alternatives.

---

### 4.5 Deployment & DevOps Architecture

#### Completed:
- Local developer runtime via `uvicorn` and `next dev`.
- Render deployment blueprint specification (`render.yaml`).
- Git repository cleanliness and pre-commit verification.

#### To Be Designed & Implemented in Future Stages:
1. **Docker & Docker Compose Deployment:**
   - `frontend.Dockerfile`: Multi-stage Next.js production build container.
   - `backend.Dockerfile`: Hardened Python 3.11+ FastAPI runtime container.
   - `docker-compose.yml`: Local orchestrator provisioning frontend, backend, and PostgreSQL database containers.
2. **CI/CD Pipeline (GitHub Actions):**
   - Automated linting (`ruff`, `eslint`), type checking (`pyright`, `tsc`), automated test execution (`pytest`), and container image scanning.
3. **Future Scaling Infrastructure (Phase 2 & Phase 3 Roadmap):**
   - Redis & Celery for asynchronous long-running optimization tasks.
   - RabbitMQ for decoupled event-driven module communication.
   - Kubernetes manifests (Helm charts) for container replication and horizontal pod autoscaling.

---

## 5. Phased Roadmap to Architecture V1.0 Completion

| Phase | Milestone Name | Scope & Planned Deliverables |
|---|---|---|
| **Phase 1 (Completed)** | **Algorithmic Simulation & UI Prototype** | • In-memory NetworkX DiGraph & canonical 19-node dataset.<br>• 5-stage simulation pipeline ($< 0.3\text{ms}$ latency).<br>• FastAPI REST API & Next.js 15 D3.js UI.<br>• 180 Pytest items passing (95% simulation module coverage). |
| **Phase 2 (Stage 10 - Next)** | **PostgreSQL Persistence & Core Master Data** | • PostgreSQL schema provisioning with SQLAlchemy 2.0 & Alembic migrations.<br>• M1 Master Data CRUD & M4 Multi-Warehouse inventory tracking.<br>• Inventory transfer lifecycle (`CREATED` $\to$ `DISPATCHED` $\to$ `IN_TRANSIT` $\to$ `RECEIVED`).<br>• Docker Compose local deployment (frontend, backend, db). |
| **Phase 3** | **Optimization, AI & Governance** | • Google OR-Tools optimization engine for multi-action recovery plans.<br>• Centralized LLM adapter with deterministic feasibility barrier.<br>• M10 Human-in-the-loop approval workflows & immutable audit trails.<br>• JWT authentication & Role-Based Access Control (RBAC). |
| **Phase 4** | **Enterprise Scale & Integration** | • React Flow interactive graph canvas & Plotly.js tradeoff charts.<br>• Redis & Celery asynchronous background jobs for heavy simulations.<br>• External ERP/WMS file ingestion and event-driven messaging.<br>• Kubernetes (K8s) deployment and Prometheus/Grafana observability. |

---

## 6. Architecture Compliance Attestation

1. **Codebase Preservation:** No production code, unit tests, configuration files, or scripts were altered or overwritten during this analysis.
2. **Directory Structure Preservation:** The existing repository layout (`backend/`, `frontend/`, `tests/`, `docs/`, `scripts/`) remains unaltered and intact.
3. **Execution Readiness:** The active FastAPI backend server (`port 5050`) and Next.js frontend server (`port 3000`) remain live and fully functional.
