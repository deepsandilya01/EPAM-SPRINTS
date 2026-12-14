# FINAL TEST REPORT — PHOTON / RE:Flow

**Test Execution Date:** 2026-12-14  
**Host Runtime:** macOS `.venv` Python `3.9.6` (`pyproject.toml` targets `>=3.11`; CI validates Python `3.11` on Linux), Node `v24.22.1`

---

## 1. Summary Matrix

| Suite / Gate | Command | Result | Exact Counts / Outcome |
|---|---|---|---|
| **Ruff Lint** | `.venv/bin/ruff check backend/ scripts/ alembic/` | **PASS** | `All checks passed!` (0 errors) |
| **Python Bytecode Compile** | `.venv/bin/python -m compileall -q backend/app backend/benchmarks backend/tests scripts alembic` | **PASS** | Exit code `0` |
| **Full Backend Pytest (Offline JSON + SQLite DB suites)** | `TEST_DATABASE_URL="" .venv/bin/pytest -q` | **PASS (with 3 PG skips, 1 expected xfail)** | **661 passed, 3 skipped, 1 xfailed** (1 deprecation warning from Starlette testclient per-request cookie fixture) |
| **Alembic Heads & Offline PostgreSQL SQL** | `DATABASE_URL="" .venv/bin/alembic heads` & `DATABASE_URL="postgresql+psycopg://ci:ci@localhost:5432/ci" .venv/bin/alembic upgrade head --sql` | **PASS** | Single head `0002 (head)`; **15 `CREATE TABLE`** statements generated (`0001` -> `0002`) |
| **Alembic + Idempotent Seeder (SQLite E2E)** | Ephemeral `tempfile` SQLite upgrade + `run_scenario_seed` x2 + `GraphService(use_database=True)` | **PASS** | 15 tables created (`alembic_version` + 14 ORM models); Run 1: `49 inserted`; Run 2: `49 skipped`; `database_backed=True`, `19` nodes, `21` edges |
| **CLI Validation, Simulation & Benchmarks** | `DATABASE_URL="" .venv/bin/python scripts/validate_graph.py && scripts/demo_simulation.py && scripts/run_benchmarks.py` | **PASS** | All 3 exited `0`; `PART-05` stockout `8.0h`, breached `ORD-01`, `ORD-02`, pipeline `0.1361 ms` (`<25 ms` SLA) |
| **Live Uvicorn HTTP E2E (Unified Static UI + APIs)** | Live `uvicorn backend.app.main:app --port 5059` (`DATABASE_URL=""`) + `httpx` | **PASS** | 7 frontend HTML routes & 7 `.txt` RSC payloads returned `200`; `/health` & `/api/v1/health/ready` `200`; Graph `19/21`; Traversal `10` downstream; Sim `8.0h`/`+3.0h` (`<25 ms`); Recovery `>=3` feasible options; Integrated XLSX `SUP-04 -> PART-05` upload -> validate -> preview -> execute (`20` nodes) -> simulation -> recovery -> history -> reset |
| **Frontend TypeScript & ESLint** | `cd frontend && npm run typecheck && npm run lint` | **PASS** | `tsc --noEmit` exit `0`; `next lint` `No ESLint warnings or errors` |
| **Frontend Container Build (`next build`)** | `BACKEND_INTERNAL_URL="http://backend:5001" NEXT_PUBLIC_API_BASE_URL="" npm run build` | **PASS** | Compiled in `1.7s`, `10/10` static pages generated; Tailwind classes (`w-64`, `lg:flex`) verified in `.next/static/css/*.css` |
| **Frontend Static Export (`NEXT_EXPORT=true`)** | `NEXT_EXPORT=true NEXT_PUBLIC_API_BASE_URL="" npm run build` | **PASS** | Compiled in `2.5s`, `10/10` static pages generated, `Exporting (2/2)` |
| **Live Chrome Browser UI Inspection** | Chrome DevTools MCP (`browser` subagent) | **BLOCKED LOCALLY** | macOS blocked reading `/Users/deepsandilya01/Library/Application Support/Google/Chrome/DevToolsActivePort` (`EPERM: operation not permitted`) |
| **Live PostgreSQL Server Tests** | `test_db_graph_runtime_integration.py`, `test_migrations.py`, `test_phase8_db_e2e.py` | **SKIPPED / BLOCKED LOCALLY** | `psql` and `docker` are not installed on this macOS host (`TEST_DATABASE_URL` unset during offline run; `.env` local PG port 5432 offline) |
| **Docker Engine Build & Compose Smoke** | Local Docker build / compose run | **BLOCKED LOCALLY** | `docker` CLI not installed on this macOS host; configured in `.github/workflows/ci.yml` `docker` job |

---

## 2. Pytest Skipped & Expected-Failure Breakdown

- **Skipped (`3` tests — live PostgreSQL URL absent/skipped when `TEST_DATABASE_URL=""`):**
  1. `backend/tests/integration/test_db_graph_runtime_integration.py:244` — `TEST_DATABASE_URL is not configured.`
  2. `backend/tests/integration/test_migrations.py:133` — `TEST_DATABASE_URL is not set (remote Supabase is intentionally excluded).`
  3. `backend/tests/integration/test_phase8_db_e2e.py:546` — `TEST_DATABASE_URL is not set (remote Supabase is never modified).`
- **Expected Failure (`1` test — QA baseline tracker):**
  - `backend/tests/test_qa_extended_cases.py::TestConfirmedDefects::test_def_01_missing_required_columns_should_block_import` (`DEF-01` tracked via `xfail`)

---

## 3. New Regression Coverage Added

1. `backend/tests/unit/test_production_hardening.py::test_import_rollback_history_sanitizes_internal_exception_message` — verifies `ImportService` rollback history entries never leak raw internal exception details or credentials.
2. `backend/tests/integration/test_sprint3_routes.py::test_imported_alternate_supplier_flows_into_simulation_and_recovery` — verifies end-to-end Sprint 3 XLSX import (`SUP-04` + `SUPPLIES SUP-04 -> PART-05`) refreshes the NetworkX graph and feeds directly into Sprint 2 simulation and Sprint 3 OR-Tools recovery optimization.

---

## 4. Historical Baseline Preserved from Prior Report (`HEAD fa73cc4`)

*(Historical reference recorded prior to the current stabilization/closure edits; not re-executed separately as a standalone subset after the latest edits.)*

- **Full Backend Pytest at `fa73cc4`:** `DATABASE_URL="" TEST_DATABASE_URL="" .venv/bin/pytest -rsx -q` — `659 passed, 3 skipped, 1 xfailed` (increased from `658` to `659 passed` after adding `test_import_execute_error_does_not_leak_internal_exceptions`).
- **Targeted DB & Hardening Suites at `fa73cc4`:** `DATABASE_URL="" TEST_DATABASE_URL="" .venv/bin/pytest <8 DB unit/integration modules> -q` — `46 passed in 1.03s`.
- **Live Uvicorn HTTP E2E at `fa73cc4`:** Traversal `0.012 ms`, Simulation `0.828 ms` (`8.0h` / `3.0h`), Recovery `3` feasible options (`SUP-03-STANDARD`), CSV upload/validate/preview/execute/history + XLSX `201` + invalid extension `400`.
