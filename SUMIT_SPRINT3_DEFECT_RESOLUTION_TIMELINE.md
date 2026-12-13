# RE:Flow — Sprint 3 Defect Resolution Timeline

> **Project:** EPAM RE:Flow  
> **Scope:** Chronological record of Sprint 3 defect identification, assignment, fixes, retesting, and remaining open issues.  
> **Baseline Commits:** `3b505a3` → `838b65d` (PR #43) → `ee8e394`  

---

## Chronological Timeline

### 1. `2026-12-11` — Initial Sprint 3 QA Execution (`main` @ `3b505a3`)
- **Tester:** Sumit (`TC-E2E-001` – `TC-E2E-010`)
- **Result:** `4 / 10` Passed (`40.0%`), `6 / 10` Failed.
- **Defects Identified:**
  - `DEF-S3-001` (`TC-E2E-001`, `TC-E2E-003`): `POST /api/recovery/recommend` crashed with HTTP `500` (`AttributeError: 'str' object has no attribute 'get'` at `recovery_service.py:431`). Assigned to **Ansh & Kanak**.
  - `DEF-S3-002` (`TC-E2E-002`): Committed `UPDATE` import of `SUP-01` (`recovery_lead_time_hours=3.0`) did not propagate to `SimulationService` (`delta_t_hours` stayed `3.0`). Assigned to **Ansh & Aadee**.
  - `DEF-S3-003` (`TC-E2E-004`): `/recovery` presets failed without fallback, stale preview cards persisted under error banner, and table subtitle contradicted descending score sort. Assigned to **Preetam** *(+ Ansh/Kanak/Sonal)*.
  - `DEF-S3-004` (`TC-E2E-009`): `ruff check backend/ scripts/` failed with `5` errors (`loader.py:123`, `ranking.py:11,186,187`, `graph_service.py:242`). Assigned to **Kanak, Sonal, Aadee**.
  - `DEF-S3-005` (`TC-E2E-010`): Windows Application Control (`WinError 4551`) blocked `ortools` (`2` collection errors) and `psycopg_binary` (`1` failure); `requirements.txt` omitted `ortools`. Assigned to **Mishti, Soumya**.

### 2. `2026-12-11` — PR #43 Merged & Retest 1 (`main` @ `838b65d`)
- **Fixes Landed in `838b65d`:**
  - `recovery_service.py:429-436` fixed `DEF-S3-001` dict/list handling.
  - `graph_service.py`, `import_service.py`, `simulation_service.py` fixed `DEF-S3-002` import-to-simulation propagation.
  - `graph_service.py:242` (`I001`) fixed (reducing Ruff errors from `5` to `4`).
- **Retest Result (Sumit):** `7 / 10` Passed (`70.0%`), `3 / 10` Partially Passed (`TC-E2E-004`, `TC-E2E-009`, `TC-E2E-010`), `0` Failed.
  - `DEF-S3-001` & `DEF-S3-002`: **RESOLVED**.
  - `DEF-S3-003` (table subtitle), `DEF-S3-004` (`4` Ruff errors), `DEF-S3-005` (`pq.pyd` Windows DLL block): **PARTIALLY RESOLVED**.
  - `requirements.txt` consistency verified & marked `PASS` by Sumit.

### 3. `2026-12-12` — Stabilization, `soumya` Merge & Final Verification (`main` @ `ee8e394`)
- **Fixes Landed in `ee8e394`:**
  - `RecoveryOptionsTable.tsx:55-68` updated subtitle logic (`usesWeightedScore`) to match descending `final_score` (**Preetam**, resolving `DEF-S3-003`).
  - `loader.py:123` (`product_id`) and `ranking.py:11,186-187` (`I001`, `by_id`/`ranked_order` cleanup) fixed (**Kanak & Sonal**, resolving `DEF-S3-004`).
  - `warehouses` CRUD router, PostgreSQL verification (`240` pytest passed on Soumya's host), and OneDrive `.next` `EPERM` build fix (`ENV-01` resolved by **Soumya**).
- **Final Verification Result (Sumit):**
  - `ruff check backend/ scripts/` → `All checks passed!` (exit `0`).
  - Frontend `tsc --noEmit` & `next lint` → `0` errors.
  - `DEF-S3-001` & `DEF-S3-002` regression → `PASS`.
  - `DEF-S3-005` / `TC-E2E-010` → Local Windows `pq.pyd` still blocked by Application Control; marked **PASS (User-Verified)** per Sumit's external/CI confirmation (`10/10` Passed in Sumit's scope).

### 4. `2026-12-13` (Consolidated Reports Received) — Anushka & 5-Area QA Delivery
- **Anushka (`test_recovery_pipeline.py`):** Reported `DEF-01` (`python-multipart` missing from `requirements.txt`), `DEF-02` (HTTP `500` in recovery endpoints — resolved in `838b65d`), `DEF-03` (`KeyError: 'detail'` in error JSON — **still OPEN**), and `DEF-04` (`KeyError: 'under_25ms'` in `/api/v1/simulation/benchmark` — **still OPEN**).
- **5-Area QA Package (`test_qa_extended_cases.py`, Import QA `B1`–`B3`, Ranking `C`, DB `D`, Adapters `E`):** Delivered `244` new test functions (`306` pytest items): `300` passed, `6` `xfail(strict=True)` representing `5` open defects (`QA-D-01`..`QA-D-05`), `0` unexpected failures. *(Test files from this QA ZIP are not yet committed into `ee8e394`.)*
