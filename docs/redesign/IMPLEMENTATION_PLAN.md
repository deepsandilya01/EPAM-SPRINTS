# RE:Flow — Implementation Plan (Phases 2–6)

**Baseline:** Branch `main` @ `c2beac9acd729b12d9854ee66c42c5301d24f1ba`  
**Constraint:** Phase 1 is complete; **do not start Phase 2 without explicit user approval**. All subsequent phases must preserve 100% of features documented in [FEATURE_PARITY_MATRIX.md](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/docs/redesign/FEATURE_PARITY_MATRIX.md) and maintain both `next build` (server mode) and `NEXT_EXPORT=true npm run build` (FastAPI unified static export).

---

## 1. Phase Sequence & Dependencies

```mermaid
flowchart LR
    P1[Phase 1: Audit & Baseline] --> P2[Phase 2: Design System & App Shell]
    P2 --> P3[Phase 3: Command Center & Network Explorer]
    P2 --> P4[Phase 4: Simulation Lab & Recovery Engine]
    P2 --> P5[Phase 5: Data Import & Settings/Diagnostics]
    P3 --> P6[Phase 6: Polish, A11y, Parity & Full Verification]
    P4 --> P6
    P5 --> P6
```

### Phase 2 — Design Tokens, Typography, Primitives & Editorial Shell
- **Scope**:
  - Update [tailwind.config.ts](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/tailwind.config.ts) and [globals.css](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/app/globals.css) with warm neutral editorial tokens (`#F7F5F0` canvas, `#F1EFE9` rail, `#1C1B18` ink, semantic `#B45309` critical amber).
  - Configure self-hosted / `next/font` typography cleanly for static export compatibility (verify offline build works without external font fetch failures).
  - Refactor shared primitives (`Card`, `Badge`, `EmptyState`, `ErrorBoundary`, plus new editorial primitives such as `MetricStrip`, `PageHeader`, `ConfirmDialog`, `DataTable` wrapper).
  - Redesign `AppShell`, light-first grouped `Sidebar`, and streamlined `TopNav`.
- **Prerequisites**: Approved `DESIGN_SYSTEM.md`.
- **Regression Gate**: `npm run typecheck`, `npm run lint`, `npm run build`, and `NEXT_EXPORT=true npm run build` pass.

### Phase 3 — Dashboard (`/`, `/dashboard`) & Supply Chain Network Explorer (`/overview`)
- **Workstream 3A — Dashboard / Command Center**:
  - Replace 7 fragmented KPI cards + duplicate hero badges with an editorial `PageHeader`, unified KPI `MetricStrip`, balanced `Simulation Overview` + `InterventionGauge` split, and clean `Session Simulation Activity` table.
  - Preserve `Run Benchmark`, `Restore Baseline Graph` (0-supplier state), and quick links to `/simulation` and `/recovery`.
- **Workstream 3B — Network Explorer (`OverviewPage` + `SupplyChainGraph`)**:
  - Unify tier filter & search bar so it highlights/filters **both** the D3 DAG and the entity table.
  - Add `d3.zoom` + pan controls (`Fit`, `+`, `-`, `Reset`) and keyboard accessibility (`tabindex`, `Enter`/`Space` node selection) to `SupplyChainGraph`.
  - Add pre-delete blast-radius confirmation dialog (optionally backed by existing `GET /api/v1/impact/{node_id}` with fallback to `/downstream/{node_id}`).
  - Preserve `Undo`, `Reset`, simulation red/amber overlay, and node inspector panel.
- **Dependencies**: Phase 2 shell & primitives.

### Phase 4 — Disruption Simulation (`/simulation`) & Recovery Optimization (`/recovery`)
- **Workstream 4A — Disruption Simulation**:
  - Refine `DisruptionForm` layout, inline Zod error presentation, and contextual `Restore Baseline Graph` recovery action.
  - Restyle `InventoryDepletionChart` (warm editorial palette, legible axis ticks, keyboard/hover marker clarity) synchronized with `TimelineScrubber`.
  - Refine `InterventionGauge` (introducing warm amber for `CRITICAL` instead of monochrome gray) and `AffectedOrdersTable` (`ALL` / `FAILED` / `SAFE` / `UNKNOWN` tabs).
  - Keep `Recovery` handoff banner prominent when simulation completes.
- **Workstream 4B — Recovery Optimization**:
  - Streamline `RecoveryPage` context header (`Live Simulation Context` vs `Direct Backend Lookup`, `Balanced` / `Cost Priority` / `Speed Priority` weight presets).
  - Upgrade `RecoveryComparisonCards` (`IDLE`, `INSUFFICIENT_DATA`, `NO_FEASIBLE_SOLUTION`, and 4 metric cards) and `RecoveryOptionsTable` (accessible row selection, `Ranking Rationale` detail panel, collapsible `Excluded Infeasible Candidates`).
  - Optionally wire `recoveryApi.compareRecoveryPlan` (`GET /api/v1/recovery/{plan_id}/compare`) for side-by-side min/max trade-off summary or remove dead export if redundant after team decision.
- **Dependencies**: Phase 2 primitives; shares `InterventionGauge` with Phase 3.

### Phase 5 — Data Import (`/import`) & Settings/Diagnostics (`/settings`)
- **Workstream 5A — Data Import**:
  - Present the 4-step workflow (`FileUploadDropzone` -> `ImportPreviewTable` -> `ImportModeModal` -> `ImportHistoryTable`) with clear progressive step indicators.
  - Improve template download discoverability (group the 6 CSV templates cleanly; clarify 11 supported `entity_type` hints).
  - Polish `ImportPreviewTable` (`inserts`/`updates`/`deletes_on_replace`, `Blocking Errors` vs `Warnings` vs `Sample Rows`) and destructive `REPLACE` confirmation dialog.
- **Workstream 5B — Settings & Diagnostics**:
  - Keep `API Base URL` configuration + validation + connection test, plus Redux `Reset Simulation State` / `Reset Recovery State` controls.
  - Surface existing backend diagnostics (`GET /api/v1/health/db`, `GET /api/v1/health/ready`, `GET /api/v1/validation`, `GET /api/v1/benchmark/tracing`) cleanly as read-only diagnostic cards if approved by team.
  - Clarify session-only client persistence (`customBaseUrl`, `sessionRuns`).
- **Dependencies**: Phase 2 primitives (`ConfirmDialog`, `DataTable`, `PageHeader`).

### Phase 6 — Polish, Accessibility, Parity Verification & Documentation Sync
- **Scope**:
  - Full WCAG AA contrast verification on warm neutral palette (`#1C1B18` / `#57534E` on `#F7F5F0` / `#FFFFFF`), keyboard-only navigation audit across all 7 routes, D3 SVGs, modals, and tables.
  - Responsive testing across `375px` (mobile), `768px` (tablet), `1280px` (desktop), and `1440px` (wide).
  - End-to-end verification against live FastAPI backend (`uvicorn backend.app.main:app`) in both dev mode and unified static export mode (`NEXT_EXPORT=true`).
  - Update stale [frontend/README.md](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/README.md) and verify every line of [FEATURE_PARITY_MATRIX.md](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/docs/redesign/FEATURE_PARITY_MATRIX.md).
  - Add frontend unit/component tests (e.g., Vitest + React Testing Library) if approved by team.

---

## 2. Key Risks & Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| **Static export (`NEXT_EXPORT=true`) breakage** | Unified Docker/Render deployment (`backend/app/main.py` serving `frontend/out/`) breaks if dynamic routes, server actions, or unconfigured `next/font` remote fetches fail. | Run `NEXT_EXPORT=true NEXT_PUBLIC_API_BASE_URL="" npm run build` at the end of **every** phase; avoid dynamic route segments without `generateStaticParams` and keep `backend/app/main.py` route handlers synced if route names change. |
| **D3 SVG state & React lifecycle conflicts** | Redesigning `SupplyChainGraph` or `InventoryDepletionChart` (e.g., adding `d3.zoom`) can cause flicker or stale listeners on Redux updates. | Keep SVG layout math in `useMemo`, separate zoom behavior ref from data-bind effect, and preserve `ResizeObserver` cleanup. |
| **Silent loss of edge-case behaviors** | Complex conditional states (`supplierCount === 0` restore button, `"not found in graph"` sim error restore button, `strictWarnings` auto-revalidation, `REPLACE` checkbox modal) could be overlooked. | Enforce item-by-item sign-off against `FEATURE_PARITY_MATRIX.md` before closing Phase 6. |
| **Zero existing frontend test suite** | Visual or state regressions will not be caught by `tsc` / `next lint` alone. | Test every interactive flow manually against live FastAPI (and introduce lightweight Vitest/RTL checks for Redux slices, schemas, and key UI components in Phase 6 if approved). |
| **Backend minor issues noticed during audit** | `DEF-01` (`suppliers.csv` missing `location`/`recovery_lead_time_hours` passes validation) and `engine.py:180` (`simulate_inventory_depletion` ignoring supplier `recovery_lead_time_hours`) are backend behaviors. | Keep backend untouched during frontend redesign phases unless explicitly scoped as separate backend fixes; document and test against actual backend contracts. |

---

## 3. Regression Requirements (Every Phase Gate)

1. `cd frontend && npm run typecheck` -> exit `0`
2. `cd frontend && npm run lint` -> exit `0`
3. `cd frontend && BACKEND_INTERNAL_URL="http://backend:5001" NEXT_PUBLIC_API_BASE_URL="" npm run build` -> exit `0`
4. `cd frontend && NEXT_EXPORT=true NEXT_PUBLIC_API_BASE_URL="" npm run build` -> exit `0`
5. `ruff check backend/ scripts/ alembic/` -> exit `0`
6. Backend `pytest` suite (full suite in Python 3.11+ env with `alembic` + `psycopg` installed, matching `.github/workflows/ci.yml`)
7. Live FastAPI + Frontend E2E walkthrough covering all entries in `FEATURE_PARITY_MATRIX.md`.
