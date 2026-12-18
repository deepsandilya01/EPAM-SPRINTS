# RE:Flow — Sprint 3 Import & Validation QA Test Report

**Project:** EPAM-SPRINTS (Team PHOTON) · **Scope:** `IMP-01` – `IMP-12` (CSV/XLSX import, validation, Replace/Update, rollback, history, graph protection)
**Date:** 13 Dec 2026 · **Environment:** Python 3.12.3, Linux, pytest 8, in-memory committed store (no PostgreSQL available)

---

## 1. Summary

| Metric | Before | After | Change |
|---|---|---|---|
| Tests passed | 256 | **360** | +104 |
| Expected failures (documented defects) | 0 | 3 | +3 |
| Skipped | 2 | 2 | – |
| Failed | 0 | **0** | – |
| Overall line coverage (`backend/app`) | 81% | **83%** | +2 pts |
| `importing/validator.py` coverage | 80% | **97%** | +17 pts |
| `services/import_service.py` coverage | 68% | **77%** | +9 pts |

The suite is green and stable across repeated runs. Three real defects were found and are captured as
`xfail(strict=True)` tests, so the suite stays green today and turns red the moment a defect is fixed
(prompting removal of the marker).

## 2. New test files

| File | Tests | Covers |
|---|---|---|
| `backend/tests/unit/test_import_parser.py` | 36 + 1 xfail | CSV/XLSX parsing, normalization, rejection (`IMP-02/03/04`) |
| `backend/tests/unit/test_import_validator.py` | 41 + 1 xfail | Field, uniqueness, FK, cross-file, DAG, warnings, preview (`IMP-05/06`) |
| `backend/tests/integration/test_import_workflow.py` | 27 + 1 xfail | HTTP contract, Replace/Update, rollback, history, graph protection, Sprint 2 regression (`IMP-06`–`IMP-12`) |

Run:

```bash
pip install -r requirements.txt python-multipart ortools pytest-cov
python -m pytest backend/tests/unit/test_import_parser.py \
                 backend/tests/unit/test_import_validator.py \
                 backend/tests/integration/test_import_workflow.py -q
python -m pytest backend/tests -q --cov=backend/app      # full suite
```

## 3. Acceptance-criteria traceability

| ID | Criterion | Result | Evidence |
|---|---|---|---|
| IMP-01 | PostgreSQL schema & migrations initialize cleanly | **Not verified** | Existing `test_migrations.py` is skipped (`TEST_DATABASE_URL` not set). Needs a local PostgreSQL run. |
| IMP-02 | Template CSVs upload & parse | Pass | `TestCsvParsing` (13 tests) |
| IMP-03 | Template `.xlsx` upload & parse | Pass | `TestXlsxParsing` (7 tests) |
| IMP-04 | Unsupported / corrupt / missing-header files rejected | **Partial** | Extension, empty, size, encoding, corrupt XLSX, no-sheet all rejected. **DEF-01, DEF-02** open. |
| IMP-05 | Field, uniqueness, FK, cross-file validation | Pass | `TestFieldAndUniqueness`, `TestRelationships` |
| IMP-06 | Preview shows counts, errors, warnings, impact | Pass | `TestBlockingVsWarning`, `TestBlockingGate`, `/preview` + `/errors` tests |
| IMP-07 | Replace is scoped and needs explicit confirmation | Pass | `TestReplaceMode` (4 tests) |
| IMP-08 | Update inserts new / updates matching by stable ID | Pass | `TestUpdateMode` (3 tests, incl. idempotency) |
| IMP-09 | Execution is all-or-nothing | Pass | `TestRollback` — store and graph restored after forced failure |
| IMP-10 | History logs mode, status, timestamp, counts | **Partial** | `TestHistory` passes; **DEF-03** open. |
| IMP-11 | Graph refreshes only from committed, validated data | Pass | Invalid import never calls refresh; node count unchanged |
| IMP-12 | Import coexists with Sprint 2 `SUP-01` benchmark | Pass | PART-05 stockout 8.0 h, ORD-01/02 breached, ΔT = +3.0 h (FEASIBLE) unchanged at baseline, after an Update import, and after a rejected import |

## 4. Defects found

| ID | Severity | Summary | Where | Test |
|---|---|---|---|---|
| **DEF-02** | **High** | A CSV missing a required header (e.g. suppliers without `name`) validates as clean. `MISSING_REQUIRED_HEADER` exists only in the fallback `_validate_record()`; the delegated `validator.py` is always used and never checks required columns. Violates IMP-04. | `import_service.py` ~L571 / `importing/validator.py` | `test_missing_required_header_is_rejected` |
| **DEF-01** | Medium | A CSV with a single field > 128 KB raises raw `_csv.Error`, which is not a `ValueError`, so `POST /api/import/upload` returns **500** instead of **400**. | `_parse_csv_bytes` | `test_csv_with_oversized_field_is_rejected_as_value_error` |
| **DEF-03** | Medium | A `COMMITTED` import can be executed again, even in a different mode; its history row is then overwritten (REPLACE → UPDATE), losing the audit trail. | `execute_import` | `test_committed_import_cannot_be_executed_twice` |

**Suggested fixes:** (02) add a required-header check to `validate_import_sheets` using the existing `REQUIRED_COLUMNS` table;
(01) wrap `csv.reader` iteration in `try/except csv.Error → ValueError`;
(03) reject `execute_import` when `record.status == COMMITTED` (HTTP 409).

### Other observations (not asserted by tests)

- **Dependencies missing from `requirements.txt`:** `python-multipart` (the app fails to import without it) and `ortools` (two recovery test modules fail at collection). A clean install from `requirements.txt` cannot run the suite.
- **In-memory Replace has no FK-restrict guard.** Replacing `suppliers` with a single new row dropped the graph from 19 → 18 nodes and 21 → 15 edges. The SQL path has a restrict test (`test_replace_restricted_when_children_depend_on_master_scope`); the in-memory path does not appear to. Worth confirming that this is intended, since it would remove `SUP-01` and break the benchmark scenario.
- `valid_rows` in the preview is `total_rows − len(errors)`, which counts issues, not rows, so a row with two errors is subtracted twice.
- FK checks are skipped when the referenced set is empty (`known_products and …`), so orders imported with no products anywhere are not flagged.

## 5. Gaps and next steps

1. Run `IMP-01` and the two skipped PostgreSQL tests against a local database (`TEST_DATABASE_URL`).
2. Fix DEF-01/02/03, then delete the `xfail` markers.
3. Not covered here: recovery feasibility (`recovery/feasibility.py` is still at 0% coverage) and `recovery_service.py` (57%).
4. Add sample fixture files under `backend/tests/fixtures/import_samples/` if the team wants file-based (rather than in-memory) test data.
