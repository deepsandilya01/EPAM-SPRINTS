# Test Report: RE:Flow (Team PHOTON) Backend

**Project:** EPAM-SPRINTS (`feat-aadee` branch)  
**Scope:** Backend API and services (FastAPI, NetworkX, OR-Tools)  
**Test run date:** 13 December 2026  
**Test file added:** `backend/tests/test_qa_extended_cases.py`

## 1. Summary

| Measure | Before | After |
|---|---|---|
| Automated tests passing | 212 | 306 |
| Expected failures (confirmed defects) | 0 | 2 |
| Unexpected failures | 0 | 0 |
| Statement coverage (`backend/app`) | 80.8% (2,972 / 3,680) | 82.9% (3,049 / 3,680) |

I added **81 test cases** (96 executions once parametrised) in 8 groups. All pass except two that are deliberately marked as expected failures because they demonstrate real defects (section 4). The full suite was run three times in a row with identical results (306 passed, 2 xfailed), so the new tests are not order-dependent or flaky.

**Headline findings**

1. **DEF-01 (Medium):** the import validator does not enforce required columns. A suppliers file with only `supplier_id,name` validates as OK and commits a supplier with no lead time and an empty location.
2. **DEF-02 (Low):** `/api/health` reports version `1.0.0` while `/health` and the FastAPI app report `2.0.0`.
3. **Setup issue:** `python-multipart` (needed for the file upload routes) is not in `requirements.txt`, and without it the app fails at import time. `render.yaml` uses Docker, but the Dockerfile was not in the zip, so I could not check whether deployment installs it another way.

## 2. Test environment

| Item | Value |
|---|---|
| OS | Ubuntu 24 (Linux container) |
| Python | 3.12.3 |
| Test runner | pytest with pytest-cov |
| Extra package installed | `python-multipart` (missing from `requirements.txt`) |
| Data | Built-in `scenario_dataset.json` (19 nodes, 21 edges) |
| How tests call the API | FastAPI `TestClient`, in-process (no live server, no browser) |

Note: the zip contained `__pycache__` files compiled by a different Python version (`cpython-315`), so the code was not run on the exact interpreter the team used.

## 3. Results by group

### TRV: Traversal API

| ID | What it checks | Result |
|---|---|---|
| TC-TRV-01 | GET /api/downstream/SUP-01 returns the 10 known descendants. | PASS |
| TC-TRV-02 | Result never contains the root node or any supplier node. | PASS |
| TC-TRV-03 | A leaf (customer order) has zero downstream nodes, not an error. | PASS |
| TC-TRV-04 | Unknown node id returns a JSON 404 with an error message. | PASS |
| TC-TRV-05 | GET /api/impact/SUP-01 returns 200 with node details. | PASS |
| TC-TRV-06 | Impact lookup of an unknown node returns 404. | PASS |
| TC-TRV-07 | POST /api/traversal accepts node_id and start_node_id identically. | PASS |
| TC-TRV-08 | Empty JSON body and no body both return 400 with a clear message. | PASS |
| TC-TRV-09 | POST traversal with an unknown node returns 404. | PASS |
| TC-TRV-10 | Whitespace, numeric and injection-style ids are handled (404), never 500. (4 inputs) | PASS |

### BFS: Traversal helpers (unit)

| ID | What it checks | Result |
|---|---|---|
| TC-BFS-01 | bfs_downstream_traversal on unknown root returns the empty structure. | PASS |
| TC-BFS-02 | BFS result set equals nx.descendants (independent oracle). | PASS |
| TC-BFS-03 | Every node is visited once and the root is not reported. | PASS |
| TC-BFS-04 | Each path starts at the root, ends at its node, and uses real edges. | PASS |
| TC-BFS-05 | max_depth=1 limits results to immediate successors. | PASS |
| TC-BFS-06 | max_depth=0 visits no downstream nodes. | PASS |
| TC-BFS-07 | get_downstream returns an empty set for an unknown node. | PASS |
| TC-BFS-08 | trace_downstream_with_metrics raises TypeError for non-graph input. | PASS |
| TC-BFS-09 | Unknown source reports source_exists=False with zero visited nodes. | PASS |
| TC-BFS-10 | A generous threshold passes and an impossible (negative) one fails. | PASS |

### DIS: Disruption simulation API

| ID | What it checks | Result |
|---|---|---|
| TC-DIS-01 | Valid request returns 200 with status=success and the echoed event. | PASS |
| TC-DIS-02 | Omitting delay_duration_hours defaults to 8h. | PASS |
| TC-DIS-03 | /api/disruptions is a working alias of /api/v1/simulation/disrupt. | PASS |
| TC-DIS-04 | Unknown supplier id returns 422 with a readable message. | PASS |
| TC-DIS-05 | Zero, negative, non-numeric and null delay values return 422. (5 inputs) | PASS |
| TC-DIS-06 | A broken JSON body is rejected cleanly, not with a 500. | PASS |
| TC-DIS-07 | GET on the POST-only endpoint returns the JSON 405 handler response. | PASS |
| TC-DIS-08 | Two identical requests produce two distinct event ids. | PASS |
| TC-DIS-09 | Running a simulation leaves the live graph untouched (19 nodes / 21 edges). | PASS |
| TC-DIS-10 | An extreme delay (100000h) is processed without crashing. | PASS |
| TC-DIS-11 | Both benchmark routes return the canonical SUP-01 / 8h scenario. | PASS |
| TC-DIS-12 | Impact on the critical part is monotonic: 24h delay is no better than 8h. | PASS |

### REC: Recovery engine API

| ID | What it checks | Result |
|---|---|---|
| TC-REC-01 | GET and compare of an unknown plan id both return 404. | PASS |
| TC-REC-02 | Simulation shortcut with an unknown supplier returns 422. | PASS |
| TC-REC-03 | Out-of-range request fields are rejected with 422. (9 inputs) | PASS |
| TC-REC-04 | Options are ranked 1..n and sorted by ascending penalty score. | PASS |
| TC-REC-05 | top_k=1 returns one option while total_feasible_options still reports all. | PASS |
| TC-REC-06 | cost_weight=1 / delay_weight=0 ranks the cheapest option first. | PASS |
| TC-REC-07 | cost_weight=0 / delay_weight=1 ranks the earliest-arriving option first. | PASS |
| TC-REC-08 | The disrupted supplier is excluded even if supplied as an option. | PASS |
| TC-REC-09 | Infeasible candidates yield NO_FEASIBLE_SOLUTION with explanatory reason codes. | PASS |
| TC-REC-10 | If the only option is the disrupted supplier, status is INSUFFICIENT_DATA. | PASS |
| TC-REC-11 | A stored plan can be fetched and its compare view matches option costs. | PASS |
| TC-REC-12 | Identical requests get different plan ids (no overwrite of stored plans). | PASS |
| TC-REC-13 | An empty request is handled gracefully with INSUFFICIENT_DATA. | PASS |
| TC-REC-14 | /generate returns the same ranking as /recommend for the same input. | PASS |
| TC-REC-15 | supplier_id shortcut resolves PART-05 and returns a valid status + explanation. | PASS |

### IMP: Data import API

| ID | What it checks | Result |
|---|---|---|
| TC-IMP-01 | Upload with no file part is rejected. | PASS |
| TC-IMP-02 | .txt uploads are rejected with a clear message. | PASS |
| TC-IMP-03 | Zero-byte upload is rejected. | PASS |
| TC-IMP-04 | A non-zip file named .xlsx is reported as corrupt (no 500). | PASS |
| TC-IMP-05 | A CSV whose name and headers match no entity is rejected. | PASS |
| TC-IMP-06 | entity_type form field lets an oddly named file import as suppliers. | PASS |
| TC-IMP-07 | Uploading the same file twice stages two separate jobs. | PASS |
| TC-IMP-08 | Validate without an id (body or query) returns 422. | PASS |
| TC-IMP-09 | Validate (body + query), preview, errors and execute all 404 on unknown id. | PASS |
| TC-IMP-10 | Duplicate ids inside one file produce DUPLICATE_ID and block execution. | PASS |
| TC-IMP-11 | A negative recovery_lead_time_hours is a NEGATIVE_VALUE blocking error. | PASS |
| TC-IMP-12 | An order pointing at a non-existent product is a FOREIGN_KEY_VIOLATION. | PASS |
| TC-IMP-13 | Zero-stock is only a warning, but strict_warnings=true makes it non-executable. | PASS |
| TC-IMP-14 | REPLACE without confirm_replace=true is refused and changes nothing. | PASS |
| TC-IMP-15 | An unknown execution mode fails schema validation. | PASS |
| TC-IMP-16 | Re-executing the same job updates (not duplicates) the supplier node. | PASS |
| TC-IMP-17 | Skipping /validate does not bypass blocking checks on execute. | PASS |
| TC-IMP-18 | History grows by one entry per job and lists the newest commit first. | PASS |
| TC-IMP-19 | A header-only file is accepted and reports 0 rows (documented behaviour). | PASS |
| TC-IMP-20 | An .xlsx workbook with two sheets is staged as two entities. | PASS |

### GRP: Graph mutation endpoints

| ID | What it checks | Result |
|---|---|---|
| TC-GRP-01 | Deleting PART-01 cascades to dependents; undo restores 19 nodes / 21 edges. | PASS |
| TC-GRP-02 | Unknown node and a second delete of the same node both return 404. | PASS |
| TC-GRP-03 | Undo with nothing to undo returns 400 'Nothing to undo'. | PASS |
| TC-GRP-04 | Reset returns to the baseline graph after several deletions. | PASS |
| TC-GRP-05 | /api/validation reports the baseline graph as valid with the right counts. | PASS |
| TC-GRP-06 | A garbage photon_history cookie is ignored and the graph still loads. | PASS |

### SYS: Cross-cutting behaviour

| ID | What it checks | Result |
|---|---|---|
| TC-SYS-01 | Unknown API routes return the JSON 404 body, not HTML. | PASS |
| TC-SYS-02 | Unsupported method returns the JSON 405 body. | PASS |
| TC-SYS-03 | localhost:3000 gets CORS headers; an unknown origin does not. | PASS |
| TC-SYS-04 | PUT is not an allowed CORS method. | PASS |
| TC-SYS-05 | With no exported frontend, page routes return a helpful JSON 404. | PASS |
| TC-SYS-06 | /api/benchmarks traversal of SUP-01 meets its latency threshold. | PASS |

### DEF: Confirmed defects

| ID | What it checks | Result |
|---|---|---|
| TC-DEF-01 | A suppliers file without location / recovery_lead_time_hours should be invalid. | XFAIL (defect) |
| TC-DEF-02 | /api/health and /health should agree on the service version. | XFAIL (defect) |

## 4. Defects found

### DEF-01: Required columns are not enforced on import (Medium)

- **Test:** TC-DEF-01
- **Steps:** `POST /api/import/upload` with a file named `suppliers.csv` containing only `supplier_id,name` and one row (`SUP-08,A`). Then `POST /api/import/validate`, then `POST /api/import/{id}/execute` with mode UPDATE.
- **Expected:** validation fails because `location` and `recovery_lead_time_hours` are missing.
- **Actual:** `is_valid: true`, `can_execute: true`. Execute returns 200 COMMITTED and the graph gains a `SUP-08` node with `location: ''` and no `recovery_lead_time_hours`.
- **Why it matters:** recovery and simulation read the supplier lead time. I did not test what a lead-time-less supplier does downstream, so the real impact is unconfirmed.
- **Suggested fix:** add a required-columns check per entity type in `backend/app/importing/validator.py` (where `ENTITY_KEY_FIELDS` is defined) that emits a blocking error such as `MISSING_REQUIRED_FIELD`.

### DEF-02: Health endpoints disagree on version (Low)

- **Test:** TC-DEF-02
- **Actual:** `GET /api/health` returns `"version": "1.0.0"`; `GET /health` and the app metadata return `2.0.0`.
- **Suggested fix:** read the version from one shared constant.

Both tests use `xfail(strict=True)`. They keep the suite green today, and they will turn red the moment the bug is fixed, which is the prompt to delete the marker.

## 5. Observations (not counted as defects)

These behaviours are tested and pass, but the team may want to confirm they are intended.

- `POST /api/v1/simulation/disrupt` with no `supplier_id` silently defaults to `SUP-01`.
- There is no upper limit on `delay_duration_hours`; 100,000 hours is accepted (TC-DIS-10).
- `POST /api/recovery/recommend` with an empty body returns 200 with status `INSUFFICIENT_DATA` and `part_id: "UNKNOWN_PART"` rather than a 422.
- `cost_weight` and `delay_weight` are not required to sum to 1 (both can be 0, or both 1).
- With the built-in dataset, `supplier_id: SUP-01` currently yields `NO_FEASIBLE_SOLUTION` (the only alternate, SUP-02, arrives after the stockout). The explanation is returned in `rejected_candidates`, so the engine behaves correctly, but the demo scenario will not show a recommended option unless supplier options are supplied.
- A header-only CSV is accepted and staged with 0 rows (TC-IMP-19).
- Import history lists staged jobs as well as committed ones, and `reset_committed_store()` does not clear staged jobs, which matters for test isolation.
- The zip includes `.coverage` and `__pycache__` folders that should be git-ignored.

## 6. Coverage

Modules where coverage changed:

| Module | Before | After |
|---|---|---|
| `graph/traversal.py` | 47.7% | 100.0% |
| `api/routes/traversal.py` | 65.7% | 100.0% |
| `api/routes/recovery.py` | 77.4% | 90.3% |
| `api/routes/imports.py` | 62.7% | 74.6% |
| `recovery/engine.py` | 87.5% | 92.9% |
| `main.py` | 82.5% | 86.5% |
| `services/import_service.py` | 68.1% | 71.8% |
| `services/graph_service.py` | 93.5% | 94.8% |
| `services/recovery_service.py` | 63.2% | 63.6% |

Still weak after this round:

| Module | Coverage | Statements |
|---|---|---|
| `benchmarks/benchmark_graph.py` | 0.0% | 23 |
| `benchmarks/benchmark_results.py` | 0.0% | 38 |
| `benchmarks/benchmark_traversal.py` | 0.0% | 83 |
| `services/recovery_service.py` | 63.6% | 228 |
| `validation/edges.py` | 70.0% | 90 |
| `services/import_service.py` | 71.8% | 511 |
| `graph/operations.py` | 71.9% | 32 |
| `api/routes/imports.py` | 74.6% | 67 |

The `benchmarks/` modules are standalone benchmark tooling and are not exercised by the API tests. The largest real gaps are `import_service.py` (the REPLACE path and XLSX edge cases) and `recovery_service.py` (the simulation-driven path and internal helpers).

## 7. Not covered

- **Frontend:** `frontend/` (Next.js) and `simple-ui/` have no tests and no test script in `package.json`. Nothing in this report says anything about the UI.
- **Live deployment:** no tests against a running server or the Render deployment.
- **Performance and load:** only the existing benchmark checks; no concurrency testing. The service keeps global in-memory state (`GRAPH`, `UNDO_STACK`, import and recovery stores), so concurrent users are untested.
- **Security:** CORS behaviour was tested; authentication was not, because the API has none.

## 8. How to reproduce

```bash
pip install -r requirements.txt python-multipart pytest-cov
# from the repository root
python -m pytest backend/tests -o addopts="" --cov=backend/app
# only the new cases
python -m pytest backend/tests/test_qa_extended_cases.py -o addopts=""
```

`-o addopts=""` is used because `pytest.ini` sets `--strict-markers` and the run is started from the repo root.