# RE:Flow — Pre-Phase 6 UX Simplification & Visual Interaction Report

**Status:** Checkpoint Complete — Awaiting User Review Before Phase 6  
**Theme:** ElevenLabs-Inspired Monochromatic Enterprise (`#FDFCFC` / `#FFFFFF` / `#F5F3F1` / `#000000` / `#777169` / `rgba(0,0,0,0.08)`) · Single-Font `Inter`

---

## 1. Global UX Problems Found Across the Application

1. **Duplicate Titles**: `TopNav` rendered an `<h1>` showing the active page title directly above `PageHeader`'s own `<h1>`, repeating page identity on every route.
2. **Documentation-Heavy Prose**: Permanent subtitle paragraphs lived beneath page headings (`PageHeader`), card titles (`CardHeader`), form fields (`FormField`, `Checkbox`), empty states (`EmptyState`), and strategy radio cards.
3. **Developer & Implementation Jargon on User Screens**: Strings referencing `FastAPI v2.0.0`, `json_fallback`, `OR-Tools`, raw simulation UUIDs (`event_id` / `plan_id`), pipeline SLA millisecond counters, and raw API paths appeared in main operational workflows.
4. **Duplicate Primary Actions**: Pages displayed redundant workflow buttons (e.g., overlapping `Run Benchmark` / `Continue to Recovery` / `Network Explorer` CTAs across banners and footers).
5. **Text-Heavy Metrics & Cluttered Workspaces**: Large card stacks above the Network Explorer DAG and multi-sentence simulation/import guidance pushed interactive visualizations below the fold.

---

## 2. Pages and Components Reviewed

All frontend layouts, shared UI primitives, and 6 feature routes were inspected and updated:

- **Shared Shell & Primitives**: [TopNav.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/TopNav.tsx), [PageHeader.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/PageHeader.tsx), [Tooltip.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/Tooltip.tsx), [Card.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/Card.tsx), [EmptyState.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/EmptyState.tsx), [FormControls.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/FormControls.tsx).
- **Dashboard & Network Explorer**: [DashboardPage.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/features/dashboard/pages/DashboardPage.tsx), [OverviewPage.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/features/dashboard/pages/OverviewPage.tsx), [SupplyChainGraph.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/features/dashboard/components/SupplyChainGraph.tsx).
- **Disruption Simulation**: [DisruptionForm.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/features/simulation/components/DisruptionForm.tsx), [InventoryDepletionChart.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/features/simulation/components/InventoryDepletionChart.tsx), [TimelineScrubber.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/features/simulation/components/TimelineScrubber.tsx), [InterventionGauge.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/features/simulation/components/InterventionGauge.tsx), [AffectedOrdersTable.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/features/simulation/components/AffectedOrdersTable.tsx), [SimulationPage.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/features/simulation/pages/SimulationPage.tsx).
- **Recovery Engine**: [RecoveryPage.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/features/recovery/pages/RecoveryPage.tsx), [RecoveryComparisonCards.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/features/recovery/components/RecoveryComparisonCards.tsx), [RecoveryOptionsTable.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/features/recovery/components/RecoveryOptionsTable.tsx).
- **Data Import & Settings**: [FileUploadDropzone.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/features/importing/components/FileUploadDropzone.tsx), [ImportPreviewTable.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/features/importing/components/ImportPreviewTable.tsx), [ImportModeModal.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/features/importing/components/ImportModeModal.tsx), [ImportHistoryTable.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/features/importing/components/ImportHistoryTable.tsx), [ImportPage.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/features/importing/pages/ImportPage.tsx), [SettingsPage.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/features/settings/pages/SettingsPage.tsx).

---

## 3. Unnecessary Text Removed or Rewritten

| Component / Area | Removed / Simplified | Replacement |
|---|---|---|
| `PageHeader`, `CardHeader`, `EmptyState`, `FormField`, `Checkbox` | Removed `eyebrow`, `description`, `subtitle`, `hint` permanent paragraph props across all UI wrappers | Concise 1–3 word labels + optional interactive `?` `HelpTip` on non-obvious fields |
| `DashboardPage` | Removed multi-sentence overview prose, redundant KPI subtitles, and verbose alert paragraphs | Crisp scannable rows (`PART-05 · Stockout 8.0h`), KPI strip, single-line links |
| `OverviewPage` & `SupplyChainGraph` | Removed zoom/drag instructions, 4 standalone tier-summary cards, and graph intro paragraphs | Graph-first workspace with inline tier counts and hover tooltips on floating controls |
| `DisruptionForm` & `SimulationPage` | Removed 5-stage pipeline prose, helper sentences under inputs, and benchmark footer copy | Compact configuration bar (`Type` icon selector, synced `1–72h` slider + numeric input, collapsible notes) |
| `RecoveryPage` & `RecoveryOptionsTable` | Removed verbose optimization radio-card prose and empty-state instructions | Visual segmented strategy bar (`Cost` / `Balanced` / `Speed`) + single-action empty state |
| `FileUploadDropzone` & `ImportPage` | Removed permanent template/entity/strict-mode paragraphs and verbose dropzone copy | Minimal dropzone (`Drop CSV or XLSX · CSV or XLSX · Max 10 MB`) + collapsible `Templates & Options` |
| `SettingsPage` | Removed permanent environment variable prose, duplicate URL boxes, and Redux explanations | Concise 4-metric status strip, single `API URL` field, 1-line `Session Cache` rows |

---

## 4. Repeated Headings Eliminated

- Removed the duplicate `<h1>` page title inside `TopNav` (`frontend/src/shared/components/TopNav.tsx`), leaving breadcrumb context + live connection status + compact network count (`19N · 21E`) while `PageHeader` provides the single semantic `<h1>` per route.
- Consolidated duplicate `Supply Chain Overview` / `Network Explorer` headings on `/overview`.

---

## 5. Technical / Developer Jargon Removed or Relocated

- Removed visible references to `FastAPI`, `Redux`, `OR-Tools`, `json_fallback`, `NEXT_PUBLIC_API_BASE_URL`, raw simulation/recovery UUID headers, `Execution Time` ms SLA cards/badges, and `(client-side sync, zero extra API calls)` subtitles from primary screens.
- Relocated legitimate technical diagnostics (effective URL, build-time URL, service/data source string, last sync timestamp, graph undo snapshot depth, and core REST endpoint paths) into a collapsed **Advanced / Debug** disclosure on `/settings` ([SettingsPage.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/features/settings/pages/SettingsPage.tsx)).
- Static grep scan across `frontend/src/**/*.tsx` confirmed zero remaining `subtitle=`, `eyebrow=`, `hint=`, `FastAPI`, `OR-Tools`, `json_fallback`, or `NEXT_PUBLIC_API_BASE_URL` occurrences (`layout.tsx` SEO metadata and `providers.tsx` `react-redux` import remain purely internal).

---

## 6. Duplicate Primary Actions Removed

- **Dashboard**: Single `Run Benchmark` (or `Restore Baseline Graph` when 0 suppliers) action without competing hero/card duplicates.
- **Disruption Simulation**: Consolidated duplicate post-simulation recovery banners into a single `Optimize Recovery` CTA.
- **Recovery Engine**: Single `Generate Plan` trigger paired with single `Run Simulation` CTA in empty state.
- **Data Import**: Single primary button per phase (`Upload & Validate` during staging -> `Commit Import` / `Replace & Commit` when validated).

---

## 7. Visualizations Introduced (Using Only Verified Backend / Redux Data)

- **Dashboard**: Horizontal **Intervention Window Timeline** comparing recovery lead time vs stockout horizon, plus stacked **Impact Distribution** bars (`Parts`, `Products`, `Orders`).
- **Network Explorer**: Expanded 4-tier D3 DAG canvas occupying the primary viewport with inside-canvas floating toolbar (`ZoomIn`, `ZoomOut`, `Fit`, `Reset View`, `Undo`, `Reset`) and inline tier filter pills showing live node counts.
- **Disruption Simulation**: **Blast Radius** segmented bars & entity pills, synced **Delay Slider (`1–72h`)** paired with numeric input, visual `InterventionGauge` (`+3.0h Buffer · Feasible` proportion bar), and D3 **Inventory Depletion Curve** synced with the timeline scrubber.
- **Recovery Optimization**: **Cost ↔ Speed** balance indicator with segmented selector (`Cost` / `Balanced` / `Speed`), multi-option **Cost & Arrival Comparison** bars, and **Cost Score** / **Speed Score** bars inside option rationale.
- **Data Import**: Visual `1 Upload -> 2 Validate -> 3 Commit` status stepper and proportional **Row Integrity** valid-vs-invalid bar.

---

## 8. Functionality Preserved

- All 7 routes (`/`, `/dashboard`, `/overview`, `/simulation`, `/recovery`, `/import`, `/settings`), Redux slices/selectors, and Axios REST endpoints remain intact with zero unexposed endpoints introduced (`never calls /impact`, `/recovery/{id}/compare`, `/warehouses`, `/health/db`, `/health/ready`, `/validation`, or `/benchmark/tracing`).
- Downstream BFS inspector, cascade node delete with pre-delete `Dialog` confirmation, backend `Undo`/`Reset`, 0–72h client timeline scrubbing, OR-Tools strategy presets, CSV/XLSX staging + strict-mode revalidation + atomic `UPDATE`/`REPLACE` with `confirm_replace` modal + history inspector, runtime API URL override + validation, and `Reset` session cache controls are all preserved.

---

## 9. Responsive Behavior Summary

- Mobile drawer navigation (`< 1024px`) + collapsible desktop sidebar (`>= 1024px`) preserved via `AppShell`.
- Scenario controls on `/simulation` wrap cleanly on narrow viewports without overlapping labels; graph inspector slides over as a `Drawer` below `1280px`; tables use keyboard-focusable horizontal scroll `TableContainer`.

---

## 10. Known Remaining Issues / Deferred Scope

- **Backend items intentionally untouched**: `DEF-01` (optional partial database rollback / edge handling noted in Phase 1 audit) and `engine.py:180` lead-time mismatch remain out of scope for frontend redesign phases.
- **Live Browser DOM Runtime**: Interactive Chrome DevTools verification was not run in this environment; responsive visuals and interactive mouse/keyboard DOM behaviors should be exercised in Phase 6 alongside automated unit/component test coverage (`Vitest` + `React Testing Library`).
- **Next.js Workspace OneDrive Lock**: Rotating `frontend/.next` to `%TEMP%` before `next build` avoids transient OneDrive file locks on `.next/cache`.

---

## 11. Build and Test Verification Results

All checks below ran cleanly after the final source code edits:

1. **TypeScript (`cd frontend; npm run typecheck`)**: `tsc --noEmit` exited `0` (0 errors).
2. **ESLint (`cd frontend; npm run lint`)**: `next lint` exited `0` (`No ESLint warnings or errors`).
3. **Standard Server Build (`BACKEND_INTERNAL_URL=http://backend:5001 npm run build`)**: Exited `0` after rotating `.next`; all 10/10 routes built.
4. **Static Export Build (`NEXT_EXPORT=true npm run build`)**: Exited `0`; all 10/10 pages exported cleanly into `frontend/out/` (`/`, `/_not-found`, `/dashboard`, `/import`, `/overview`, `/recovery`, `/settings`, `/simulation`).
5. **Backend Integration API Suite (`DATABASE_URL="" pytest backend/tests/integration/test_api.py -q`)**: **27 passed in 0.49s** (`test_import_parser.py` not run because local Python 3.14 host lacks `alembic` / `psycopg`).
6. **Unified FastAPI Static Hosting Smoke Check (`TestClient(app)`)**: All 16 tested GET routes returned `HTTP 200` (`/`, `/dashboard`, `/overview`, `/simulation`, `/recovery`, `/import`, `/settings`, their 6 `.txt` RSC payloads, plus `/api/v1/health`, `/api/v1/graph`, `/api/v1/simulation/benchmark`).
