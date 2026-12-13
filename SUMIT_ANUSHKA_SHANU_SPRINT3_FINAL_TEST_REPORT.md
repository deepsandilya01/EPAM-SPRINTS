# RE:Flow — Combined Sprint 3 Final Testing Report

> **Project:** EPAM RE:Flow  
> **Sprint:** Sprint 3  
> **Author:** Sumit  
> **Report Date:** `13 December 2026`  
> **Overall Pass Rate:** **`97.07%`** (`265 / 273` unique test cases passed; `8` failed)  
> **Repository Baseline:** `main` @ `ee8e394` (Anushka verified on `feature/anushka` / `3b505a3`; Shanu's 5-area QA package executed on standalone QA snapshots)  

---

## A. Testing Team

- **Sumit** — End-to-End Integration (`Import → Graph → Simulation → Recovery`), `/recovery` UI Consistency, Sprint 1 Regression & Release Verification (`TC-E2E-001` – `TC-E2E-010`)
- **Anushka** — Recovery QA (`REC-01` – `REC-09`), Recovery Pipeline Integration & Sprint 2 Regression (`TC-REC-001` – `TC-REC-017`, `ANU-REC-08` – `ANU-REC-09`)
- **Shanu** — Consolidated 5-Area QA Delivery (`244` unique test functions / `306` pytest items across Backend API `A`, Import `B1`–`B3`, Recovery Ranking `C`, Database `D` with Soumya, and Import Adapters `E` with Divyanshu)

---

## B. Final Test Case Matrix

| Test Case ID | Test Scenario | Expected Result | Actual Result | Status | Tested By |
|---|---|---|---|---|---|
| `TC-E2E-001` | Complete E2E pipeline (`Import → Graph Refresh → Simulation → Recovery → Compare`) | Each stage succeeds (`201`→`200`→`200`→`200`→`200`); `20` nodes; ranked plan & `/compare` returned | Initially `FAIL` (`500` `DEF-S3-001` at `3b505a3`); retested `PASS` (`REC-72DE3696` at `838b65d`, `REC-D5EDE105` at `ee8e394`) | **PASS** | Sumit |
| `TC-E2E-002` | Post-import simulation reflects updated `SUP-01` `recovery_lead_time_hours=3.0` without mutating graph | Simulation uses `3.0h` lead time ($\Delta T = +5.0\text{h}$); graph `(19, 21)` unchanged | Initially `FAIL` (`3.0` at `3b505a3`); retested `PASS` (`delta_t_hours=5.0`, graph `19/21` at `838b65d` & `ee8e394`) | **PASS** | Sumit |
| `TC-E2E-003` | Recovery auto-context integration (`supplier_id` + `delay_duration_hours` without `affected_orders`) | HTTP `200`, `PART-05`, `stockout_hour=8.0`, `ORD-01`/`02` in `simulation_summary` | Initially `FAIL` (`500`); retested `PASS` (`REC-091DF8E6` at `838b65d`, `REC-D5EDE105` at `ee8e394`) | **PASS** | Sumit |
| `TC-E2E-004` | Frontend `/recovery` dashboard, presets (`Balanced`, `Cost`, `Speed`), comparison & table subtitle | UI matches backend rank order, `0` console errors, subtitle matches descending sort | Presets `REC-C35DFD67`, `REC-B951015E`, `REC-4E7C5AFC` (`0` console errors); `RecoveryOptionsTable.tsx:55-68` subtitle fixed at `ee8e394`; `tsc`/`lint` `0` err | **PASS** | Sumit |
| `TC-E2E-005` | Simulation → `/recovery` UI handoff preserves disruption context | `RecoveryPage` pre-populates `SUP-01`, `PART-05`, `stockout_hour=8.0` | `SUPPLIER: SUP-01`, `PART: PART-05`, `STOCKOUT: 8H` pre-populated; `0` console errors | **PASS** | Sumit |
| `TC-E2E-006` | Cross-module API error handling (`404` / `422`, no stack traces) | `404` for nonexistent plan/compare; `422` for invalid weight/unknown supplier | `404`/`404`/`422`/`422` returned cleanly; zero stack traces exposed | **PASS** | Sumit |
| `TC-E2E-007` | Sprint 1 graph, downstream traversal, baseline validation & delete/undo/reset regression | `19/21` baseline, `10` downstream nodes for `SUP-01`, delete/undo/reset restores `19/21` | `/api/health` (`19/21`), `/downstream/SUP-01` (`10`), delete (`11`)→undo (`19`)→reset (`19/21`) | **PASS** | Sumit |
| `TC-E2E-008` | Dataset isolation & cleanup across import and Sprint 1/2 suites | `POST /api/reset` restores `19/21` with `baseline_valid=True` | Reset restored `19/21` and `baseline_valid=True`; Sprint 1/2 suites green | **PASS** | Sumit |
| `TC-E2E-009` | Ruff static linting (`backend/ scripts/`) and OpenAPI `/docs` completeness | Ruff `0` errors; `/docs` & `/openapi.json` document Sprint 1–3 routes | `ruff check backend/ scripts/` → `All checks passed!` (exit `0` at `ee8e394`); `/docs` & `/openapi.json` (`41` paths) `200` | **PASS** | Sumit |
| `TC-E2E-010` | Final release verification (`pytest`, frontend `tsc`/`lint`, Sprint 2 benchmark) | All suites pass; benchmark `< 25.0 ms` P99 | `tsc`/`lint` `0` err; benchmark `1000/1000 <25ms` (`P99=0.9515ms`); `255` pytest pass; local Windows `pq.pyd` DLL blocked, **marked PASS (User-Verified)** | **PASS** | Sumit |
| `TC-REC-001` | Recovery request acceptance with explicit `affected_orders` and `supplier_options` | HTTP `200`, `status=SUCCESS`, `REC-*` `plan_id`, non-empty options, `execution_time_ms >= 0` | Verified via `IT-REC-03` & `PERF-REC-01`: HTTP `200`, `status=SUCCESS`, `REC-*`, `execution_time_ms > 0` | **PASS** | Anushka |
| `TC-REC-002` | Exclusion of disrupted `SUP-01` from alternate sourcing | `SUP-01` excluded from `result.options` | Verified via `test_does_not_use_current_supplier_as_alternate` & `REG-REC-02` | **PASS** | Anushka |
| `TC-REC-003` | Generation of `ALTERNATE_SOURCING`, `EXPRESS_FREIGHT`, `ORDER_PRIORITIZATION` & `>= 3` options | `status=SUCCESS`, `len(options) >= 3`, all 3 levers represented | Verified via `test_generates_multiple_options`, `test_generates_express_option`, `IT-REC-02` & `IT-REC-03` | **PASS** | Anushka |
| `TC-REC-004` | Material availability validation (`available_quantity <= 0`) | Rejected into `rejected_candidates` with `NO_AVAILABLE_STOCK` | Verified via `UT-FEAS-01` & `IT-REC-05`: rejected with `NO_AVAILABLE_STOCK` | **PASS** | Anushka |
| `TC-REC-005` | Supplier capacity validation (`0` capacity and partial capacity) | `0` → `NO_SUPPLIER_CAPACITY`; partial → `FEASIBLE_PARTIAL` & `CAPACITY_LIMITED` | Verified via `UT-FEAS-01`, `UT-REC-04` & `test_does_not_claim_unfulfilled_orders_are_saved` | **PASS** | Anushka |
| `TC-REC-006` | Lead-time & stockout boundary validation (`arrival_hour > stockout_hour`) | `arrival > stockout` rejected (`ARRIVAL_AFTER_STOCKOUT`); `<=` passes | Verified via `test_rejects_supplier_arriving_after_stockout` & `UT-FEAS-02` (`8.0h` pass, `8.01h`/`40.0h` rejected) | **PASS** | Anushka |
| `TC-REC-007` | Customer order deadline validation (`arrival_hour > deadline_hours`) | Rejected with `DEADLINE_CONSTRAINT` | Verified via `UT-FEAS-03` & `UT-REC-06` | **PASS** | Anushka |
| `TC-REC-008` | Indivisible order allocation under capacity constraint (`INSUFFICIENT_CAPACITY`) | Optimizer selects `[]`; rejected with `INSUFFICIENT_CAPACITY` | Verified via `UT-REC-02` & `UT-FEAS-04` | **PASS** | Anushka |
| `TC-REC-009` | No-feasible-solution when all candidates fail hard constraints | HTTP `200`, `status=NO_FEASIBLE_SOLUTION`, `options=[]`, `recommended_option_id=None` | Verified via `IT-REC-05`: HTTP `200`, `NO_FEASIBLE_SOLUTION`, all reason codes present | **PASS** | Anushka |
| `TC-REC-010` | Insufficient-data when `affected_orders` or `supplier_options` are empty | HTTP `200`, `status=INSUFFICIENT_DATA`, `options=[]`, `recommended_option_id=None` | Verified via `test_handles_insufficient_input_data` & `IT-REC-06` | **PASS** | Anushka |
| `TC-REC-011` | Cost/delay weights, tie-breaking, infeasible exclusion & rationale | Weights shift `#1`; infeasible excluded; rationale populated | Verified via `test_recovery_ranking.py` (`7/7`), `UT-RANK-01..05` & `IT-REC-09` | **PASS** | Anushka |
| `TC-REC-012` | `/api/recovery/recommend` & `/generate` alias parity + HTTP `422` validation | Valid calls `200`; invalid payloads `422` | Verified via `IT-REC-03`, `IT-REC-06` & `IT-REC-08` | **PASS** | Anushka |
| `TC-REC-013` | Plan retrieval (`GET /{plan_id}`) and comparison (`GET /{plan_id}/compare`) | Valid ID `200` with cost/arrival ranges; unknown ID `404` | Verified via `IT-REC-07` & `IT-REC-09` | **PASS** | Anushka |
| `TC-REC-014` | Pure-Python fallback allocator parity when `ortools` is unavailable | Returns `SUCCESS` matching `RecoveryEngine` priority/deadline selection | Verified via `UT-FBK-01` | **PASS** | Anushka |
| `TC-REC-015` | Standalone `feasibility.py` and `ranking.py` contract check | Both modules present and tested/integrated | Both present (`PR #39`, `PR #38`); `ranking.py` wired; `feasibility.py` passes `9/9` standalone | **PASS** | Anushka |
| `TC-REC-016` | Sprint 2 benchmark oracle regression (`SUP-01` 8h delay, `19/21` graph) | `PART-05` `8.0h`, `ORD-01`/`02` breached, `dT=+3.0h FEASIBLE`, `19/21` intact | Verified via `test_simulation_engine.py` (`15/15`), `test_benchmark_8hr.py` (`4/4`) & `REG-REC-01` | **PASS** | Anushka |
| `TC-REC-017` | Sprint 2 1,000-iteration latency benchmark (`< 25.0 ms` P99 SLA) | `sla_met=True`, `P99 < 25.0 ms`, `Oracle=PASS` | Verified via `benchmark_simulation.py` (`1000/1000 <25ms`, `Mean=0.552ms`, `P99=1.312ms`, `Max=2.803ms`) & `PERF-REC-02` | **PASS** | Anushka |
| `ANU-REC-08` | `test_recovery_error_responses_do_not_leak_internal_exceptions` | Error JSON includes `'detail'` key without internal traceback | `KeyError: 'detail'` (backend returned `'error'`/`'status'` keys) | **FAIL** | Anushka |
| `ANU-REC-09` | `test_sprint2_benchmark_stays_under_25ms_after_recovery` | `GET /api/v1/simulation/benchmark` includes `'under_25ms'` boolean | `KeyError: 'under_25ms'` at `test_recovery_pipeline.py:580` | **FAIL** | Anushka |
| `TC-TRV-01` | `trv_01_downstream_of_supplier_returns_expected_nodes` | `GET /api/downstream/SUP-01` returns the 10 known descendants | Passed (`1` item) | **PASS** | Shanu |
| `TC-TRV-02` | `trv_02_downstream_excludes_root_and_upstream_tiers` | Result never contains root or supplier node | Passed (`1` item) | **PASS** | Shanu |
| `TC-TRV-03` | `trv_03_downstream_of_leaf_order_is_empty` | Leaf customer order has zero downstream nodes | Passed (`1` item) | **PASS** | Shanu |
| `TC-TRV-04` | `trv_04_downstream_unknown_node_returns_404_json` | Unknown node ID returns JSON `404` | Passed (`1` item) | **PASS** | Shanu |
| `TC-TRV-05` | `trv_05_impact_known_node` | `GET /api/impact/SUP-01` returns `200` with node details | Passed (`1` item) | **PASS** | Shanu |
| `TC-TRV-06` | `trv_06_impact_unknown_node_returns_404` | Impact lookup of unknown node returns `404` | Passed (`1` item) | **PASS** | Shanu |
| `TC-TRV-07` | `trv_07_post_traversal_accepts_both_key_names` | `POST /api/traversal` accepts `node_id` and `start_node_id` | Passed (`1` item) | **PASS** | Shanu |
| `TC-TRV-08` | `trv_08_post_traversal_missing_id_returns_400` | Empty/no body returns `400` | Passed (`1` item) | **PASS** | Shanu |
| `TC-TRV-09` | `trv_09_post_traversal_unknown_node_404` | `POST` traversal with unknown node returns `404` | Passed (`1` item) | **PASS** | Shanu |
| `TC-TRV-10` | `trv_10_post_traversal_hostile_ids_never_500` | Hostile/numeric/whitespace IDs return `404`, never `500` | Passed (`4` items) | **PASS** | Shanu |
| `TC-BFS-01` | `bfs_01_missing_root_returns_empty_result` | `bfs_downstream_traversal` on unknown root returns empty structure | Passed (`1` item) | **PASS** | Shanu |
| `TC-BFS-02` | `bfs_02_matches_networkx_descendants` | BFS result set equals `nx.descendants` | Passed (`1` item) | **PASS** | Shanu |
| `TC-BFS-03` | `bfs_03_no_duplicates_and_root_excluded` | Every node visited once; root excluded | Passed (`1` item) | **PASS** | Shanu |
| `TC-BFS-04` | `bfs_04_paths_start_at_root_and_end_at_node` | Paths start at root, end at node, use real edges | Passed (`1` item) | **PASS** | Shanu |
| `TC-BFS-05` | `bfs_05_max_depth_one_returns_only_direct_successors` | `max_depth=1` limits to immediate successors | Passed (`1` item) | **PASS** | Shanu |
| `TC-BFS-06` | `bfs_06_max_depth_zero_returns_nothing` | `max_depth=0` visits no downstream nodes | Passed (`1` item) | **PASS** | Shanu |
| `TC-BFS-07` | `bfs_07_get_downstream_missing_node_is_empty_set` | `get_downstream` returns empty set for unknown node | Passed (`1` item) | **PASS** | Shanu |
| `TC-BFS-08` | `bfs_08_trace_with_metrics_rejects_non_graph` | `trace_downstream_with_metrics` raises `TypeError` for non-graph | Passed (`1` item) | **PASS** | Shanu |
| `TC-BFS-09` | `bfs_09_trace_with_metrics_unknown_source` | Unknown source reports `source_exists=False` | Passed (`1` item) | **PASS** | Shanu |
| `TC-BFS-10` | `bfs_10_trace_with_metrics_threshold_flag` | Generous threshold passes; negative fails | Passed (`1` item) | **PASS** | Shanu |
| `TC-DIS-01` | `dis_01_valid_request_returns_success_envelope` | Valid request returns `200` with `status=success` | Passed (`1` item) | **PASS** | Shanu |
| `TC-DIS-02` | `dis_02_default_delay_is_eight_hours` | Omitting `delay_duration_hours` defaults to `8h` | Passed (`1` item) | **PASS** | Shanu |
| `TC-DIS-03` | `dis_03_alias_endpoint_behaves_the_same` | `/api/disruptions` matches `/api/v1/simulation/disrupt` | Passed (`1` item) | **PASS** | Shanu |
| `TC-DIS-04` | `dis_04_unknown_supplier_returns_422` | Unknown supplier ID returns `422` | Passed (`1` item) | **PASS** | Shanu |
| `TC-DIS-05` | `dis_05_invalid_delay_rejected` | Zero, negative, non-numeric, null delays return `422` | Passed (`5` items) | **PASS** | Shanu |
| `TC-DIS-06` | `dis_06_malformed_json_returns_422` | Broken JSON body returns `422`, not `500` | Passed (`1` item) | **PASS** | Shanu |
| `TC-DIS-07` | `dis_07_wrong_http_method_returns_json_405` | `GET` on `POST`-only endpoint returns JSON `405` | Passed (`1` item) | **PASS** | Shanu |
| `TC-DIS-08` | `dis_08_event_ids_are_unique` | Identical requests produce distinct event IDs | Passed (`1` item) | **PASS** | Shanu |
| `TC-DIS-09` | `dis_09_simulation_does_not_mutate_live_graph` | Simulation leaves live graph untouched (`19`/`21`) | Passed (`1` item) | **PASS** | Shanu |
| `TC-DIS-10` | `dis_10_very_large_delay_is_handled` | Extreme delay (`100000h`) processed without crash | Passed (`1` item) | **PASS** | Shanu |
| `TC-DIS-11` | `dis_11_benchmark_endpoints_and_alias` | Both benchmark routes return canonical `SUP-01`/`8h` scenario | Passed (`1` item) | **PASS** | Shanu |
| `TC-DIS-12` | `dis_12_longer_delay_never_reduces_impact` | Impact monotonic: `24h` delay no better than `8h` | Passed (`1` item) | **PASS** | Shanu |
| `TC-REC-01-QA` | `rec_01_unknown_plan_returns_404` | `GET` and `compare` of unknown plan ID return `404` | Passed (`1` item) | **PASS** | Shanu |
| `TC-REC-02-QA` | `rec_02_unknown_supplier_returns_422` | Simulation shortcut with unknown supplier returns `422` | Passed (`1` item) | **PASS** | Shanu |
| `TC-REC-03-QA` | `rec_03_field_validation_boundaries` | Out-of-range request fields return `422` | Passed (`9` items) | **PASS** | Shanu |
| `TC-REC-04-QA` | `rec_04_ranks_are_sequential_and_scores_non_decreasing` | Options ranked `1..n` and sorted by score | Passed (`1` item) | **PASS** | Shanu |
| `TC-REC-05-QA` | `rec_05_top_k_limits_options_but_not_feasible_total` | `top_k=1` limits options while `total_feasible_options` reports all | Passed (`1` item) | **PASS** | Shanu |
| `TC-REC-06-QA` | `rec_06_cost_weight_one_puts_cheapest_first` | `cost_weight=1` / `delay_weight=0` ranks cheapest first | Passed (`1` item) | **PASS** | Shanu |
| `TC-REC-07-QA` | `rec_07_delay_weight_one_puts_fastest_first` | `cost_weight=0` / `delay_weight=1` ranks fastest first | Passed (`1` item) | **PASS** | Shanu |
| `TC-REC-08-QA` | `rec_08_disrupted_supplier_is_never_recommended` | Disrupted supplier excluded even if supplied | Passed (`1` item) | **PASS** | Shanu |
| `TC-REC-09-QA` | `rec_09_zero_stock_and_late_suppliers_are_rejected_with_reason_codes` | Infeasible candidates yield `NO_FEASIBLE_SOLUTION` with reason codes | Passed (`1` item) | **PASS** | Shanu |
| `TC-REC-10-QA` | `rec_10_only_disrupted_supplier_offered_gives_insufficient_data` | Only disrupted supplier offered yields `INSUFFICIENT_DATA` | Passed (`1` item) | **PASS** | Shanu |
| `TC-REC-11-QA` | `rec_11_plan_roundtrip_and_compare_ranges` | Stored plan fetched; compare matches option costs | Passed (`1` item) | **PASS** | Shanu |
| `TC-REC-12-QA` | `rec_12_plan_ids_are_unique_per_request` | Identical requests get distinct plan IDs | Passed (`1` item) | **PASS** | Shanu |
| `TC-REC-13-QA` | `rec_13_empty_body_returns_insufficient_data_not_error` | Empty request handled gracefully with `INSUFFICIENT_DATA` | Passed (`1` item) | **PASS** | Shanu |
| `TC-REC-14-QA` | `rec_14_generate_alias_matches_recommend` | `/generate` matches `/recommend` ranking | Passed (`1` item) | **PASS** | Shanu |
| `TC-REC-15-QA` | `rec_15_built_in_dataset_shortcut_reports_a_valid_status` | `supplier_id` shortcut resolves `PART-05` & valid status | Passed (`1` item) | **PASS** | Shanu |
| `TC-IMP-01` | `imp_01_upload_without_file_returns_422` | Upload without file returns `422` | Passed (`1` item) | **PASS** | Shanu |
| `TC-IMP-02` | `imp_02_unsupported_extension_returns_400` | `.txt` uploads rejected with `400` | Passed (`1` item) | **PASS** | Shanu |
| `TC-IMP-03` | `imp_03_empty_file_returns_400` | Zero-byte upload rejected with `400` | Passed (`1` item) | **PASS** | Shanu |
| `TC-IMP-04` | `imp_04_corrupt_xlsx_returns_400` | Non-zip `.xlsx` reported corrupt (`400`, no `500`) | Passed (`1` item) | **PASS** | Shanu |
| `TC-IMP-05` | `imp_05_unknown_entity_requires_entity_type` | Unrecognized CSV without `entity_type` rejected | Passed (`1` item) | **PASS** | Shanu |
| `TC-IMP-06` | `imp_06_entity_type_form_field_overrides_detection` | `entity_type` form field overrides filename detection | Passed (`1` item) | **PASS** | Shanu |
| `TC-IMP-07` | `imp_07_import_ids_are_unique` | Uploading same file twice stages two separate jobs | Passed (`1` item) | **PASS** | Shanu |
| `TC-IMP-08` | `imp_08_validate_requires_import_id` | Validate without `import_id` returns `422` | Passed (`1` item) | **PASS** | Shanu |
| `TC-IMP-09` | `imp_09_unknown_import_id_returns_404_everywhere` | Validate, preview, errors, execute return `404` on unknown ID | Passed (`1` item) | **PASS** | Shanu |
| `TC-IMP-10` | `imp_10_duplicate_ids_in_file_are_blocking` | Duplicate IDs produce `DUPLICATE_ID` and block execution | Passed (`1` item) | **PASS** | Shanu |
| `TC-IMP-11` | `imp_11_negative_numeric_is_blocking` | Negative `recovery_lead_time_hours` produces `NEGATIVE_VALUE` | Passed (`1` item) | **PASS** | Shanu |
| `TC-IMP-12` | `imp_12_orders_with_unknown_product_fail_foreign_key_check` | Order with unknown product triggers `FOREIGN_KEY_VIOLATION` | Passed (`1` item) | **PASS** | Shanu |
| `TC-IMP-13` | `imp_13_strict_warnings_blocks_execution_via_body_and_query` | `strict_warnings=true` blocks zero-stock warning | Passed (`1` item) | **PASS** | Shanu |
| `TC-IMP-14` | `imp_14_replace_requires_explicit_confirmation` | `REPLACE` without `confirm_replace=true` refused | Passed (`1` item) | **PASS** | Shanu |
| `TC-IMP-15` | `imp_15_invalid_mode_is_rejected` | Unknown execution mode fails schema validation | Passed (`1` item) | **PASS** | Shanu |
| `TC-IMP-16` | `imp_16_update_is_idempotent_upsert` | Re-executing updates rather than duplicating supplier node | Passed (`1` item) | **PASS** | Shanu |
| `TC-IMP-17` | `imp_17_execute_revalidates_unvalidated_jobs` | Skipping `/validate` does not bypass blocking checks | Passed (`1` item) | **PASS** | Shanu |
| `TC-IMP-18` | `imp_18_history_lists_committed_imports_newest_first` | History grows by one entry and lists newest first | Passed (`1` item) | **PASS** | Shanu |
| `TC-IMP-19` | `imp_19_header_only_csv_stages_with_zero_rows` | Header-only file accepted with `0` rows | Passed (`1` item) | **PASS** | Shanu |
| `TC-IMP-20` | `imp_20_xlsx_multi_sheet_is_detected` | Multi-sheet `.xlsx` staged as two entities | Passed (`1` item) | **PASS** | Shanu |
| `TC-GRP-01` | `grp_01_delete_cascades_then_undo_restores` | Delete `PART-01` cascades; undo restores `19`/`21` | Passed (`1` item) | **PASS** | Shanu |
| `TC-GRP-02` | `grp_02_delete_unknown_and_double_delete_return_404` | Unknown node and double delete return `404` | Passed (`1` item) | **PASS** | Shanu |
| `TC-GRP-03` | `grp_03_undo_with_empty_stack_returns_400` | Undo with empty stack returns `400` | Passed (`1` item) | **PASS** | Shanu |
| `TC-GRP-04` | `grp_04_reset_restores_baseline_after_multiple_deletes` | Reset returns to baseline after multiple deletions | Passed (`1` item) | **PASS** | Shanu |
| `TC-GRP-05` | `grp_05_validation_endpoint_passes_on_baseline` | `/api/validation` passes on baseline graph | Passed (`1` item) | **PASS** | Shanu |
| `TC-GRP-06` | `grp_06_corrupt_state_cookie_does_not_break_api` | Garbage `photon_history` cookie ignored | Passed (`1` item) | **PASS** | Shanu |
| `TC-SYS-01` | `sys_01_unknown_route_returns_json_404` | Unknown API routes return JSON `404` | Passed (`1` item) | **PASS** | Shanu |
| `TC-SYS-02` | `sys_02_put_on_read_only_route_returns_json_405` | Unsupported method returns JSON `405` | Passed (`1` item) | **PASS** | Shanu |
| `TC-SYS-03` | `sys_03_cors_allows_dev_origin_only` | `localhost:3000` gets CORS headers; unknown does not | Passed (`1` item) | **PASS** | Shanu |
| `TC-SYS-04` | `sys_04_cors_rejects_put_preflight` | `PUT` rejected in CORS preflight | Passed (`1` item) | **PASS** | Shanu |
| `TC-SYS-05` | `sys_05_frontend_routes_return_json_404_when_build_missing` | Missing frontend build returns JSON `404` | Passed (`1` item) | **PASS** | Shanu |
| `TC-SYS-06` | `sys_06_benchmark_traversal_is_under_threshold` | `/api/benchmarks` traversal meets latency threshold | Passed (`1` item) | **PASS** | Shanu |
| `TC-DEF-01` | `def_01_missing_required_columns_should_block_import` | Suppliers file missing `location` / `recovery_lead_time_hours` should be invalid | `XFAIL` (`strict=True`): missing required columns accepted (`D-01`) | **FAIL** | Shanu |
| `TC-DEF-02` | `def_02_health_endpoints_report_same_version` | `/api/health` and `/health` should agree on version | `XFAIL` (`strict=True`): `/api/health` `1.0.0` vs `/health` `2.0.0` (`D-04`) | **FAIL** | Shanu |
| `B1-01` | `valid_supplier_csv_is_staged` | Valid supplier CSV is staged | Passed (`1` item) | **PASS** | Shanu |
| `B1-02` | `entity_inferred_from_filename_tokens` | Entity inferred from filename tokens | Passed (`1` item) | **PASS** | Shanu |
| `B1-03` | `entity_inferred_from_headers_when_filename_is_generic` | Entity inferred from headers | Passed (`1` item) | **PASS** | Shanu |
| `B1-04` | `explicit_entity_type_overrides_inference` | Explicit `entity_type` overrides inference | Passed (`1` item) | **PASS** | Shanu |
| `B1-05` | `unknown_entity_is_rejected_with_guidance` | Unknown entity rejected with guidance | Passed (`1` item) | **PASS** | Shanu |
| `B1-06` | `whitespace_is_trimmed_and_blanks_become_none` | Whitespace trimmed and blanks become `None` | Passed (`1` item) | **PASS** | Shanu |
| `B1-07` | `row_numbers_are_one_based_including_header` | Row numbers 1-based including header | Passed (`1` item) | **PASS** | Shanu |
| `B1-08` | `fully_blank_rows_are_skipped` | Fully blank rows skipped | Passed (`1` item) | **PASS** | Shanu |
| `B1-09` | `utf8_bom_is_tolerated` | UTF-8 BOM tolerated | Passed (`1` item) | **PASS** | Shanu |
| `B1-10` | `short_rows_are_padded_with_none` | Short rows padded with `None` | Passed (`1` item) | **PASS** | Shanu |
| `B1-11` | `header_only_csv_stages_zero_rows` | Header-only CSV stages `0` rows | Passed (`1` item) | **PASS** | Shanu |
| `B1-12` | `parsing_does_not_touch_committed_store` | Parsing does not touch committed store | Passed (`1` item) | **PASS** | Shanu |
| `B1-13` | `staged_jobs_appear_newest_first_in_history_order` | Staged jobs appear newest first | Passed (`1` item) | **PASS** | Shanu |
| `B1-14` | `multi_sheet_workbook_is_staged` | Multi-sheet workbook staged | Passed (`1` item) | **PASS** | Shanu |
| `B1-15` | `sheet_aliases_and_case_are_canonicalized` | Sheet aliases and case canonicalized | Passed (`1` item) | **PASS** | Shanu |
| `B1-16` | `original_sheet_name_is_kept_for_display` | Original sheet name kept for display | Passed (`1` item) | **PASS** | Shanu |
| `B1-17` | `unrecognized_sheets_are_ignored_not_fatal` | Unrecognized sheets ignored safely | Passed (`1` item) | **PASS** | Shanu |
| `B1-18` | `numeric_cells_keep_their_numeric_type` | Numeric cells keep numeric type | Passed (`1` item) | **PASS** | Shanu |
| `B1-19` | `blank_rows_in_sheet_are_skipped` | Blank rows in sheet skipped | Passed (`1` item) | **PASS** | Shanu |
| `B1-20` | `single_unnamed_sheet_uses_entity_type_hint` | Single unnamed sheet uses `entity_type` hint | Passed (`1` item) | **PASS** | Shanu |
| `B1-21` | `unsupported_extensions_are_rejected` | Unsupported extensions rejected | Passed (`5` items) | **PASS** | Shanu |
| `B1-22` | `missing_filename_is_rejected` | Missing filename rejected | Passed (`1` item) | **PASS** | Shanu |
| `B1-23` | `extension_check_is_case_insensitive` | Extension check case-insensitive | Passed (`1` item) | **PASS** | Shanu |
| `B1-24` | `empty_file_is_rejected` | Empty file rejected | Passed (`1` item) | **PASS** | Shanu |
| `B1-25` | `file_over_size_limit_is_rejected` | File over size limit rejected | Passed (`1` item) | **PASS** | Shanu |
| `B1-26` | `file_exactly_at_limit_is_not_size_rejected` | File at size limit accepted | Passed (`1` item) | **PASS** | Shanu |
| `B1-27` | `csv_with_oversized_field_is_rejected_as_value_error` | CSV field `> 128 KB` rejected as `ValueError` | `XFAIL` (`strict=True`): raises raw `csv.Error` (`500` instead of `400`, `D-02`) | **FAIL** | Shanu |
| `B1-28` | `non_utf8_csv_is_rejected` | Non-UTF8 CSV rejected | Passed (`1` item) | **PASS** | Shanu |
| `B1-29` | `csv_with_blank_header_row_is_rejected` | CSV with blank header row rejected | Passed (`1` item) | **PASS** | Shanu |
| `B1-30` | `corrupt_xlsx_is_rejected` | Corrupt `.xlsx` rejected | Passed (`1` item) | **PASS** | Shanu |
| `B1-31` | `xlsx_with_no_recognized_sheets_is_rejected` | `.xlsx` with no recognized sheets rejected | Passed (`1` item) | **PASS** | Shanu |
| `B1-32` | `xlsx_with_empty_recognized_sheet_is_rejected` | `.xlsx` with empty recognized sheet rejected | Passed (`1` item) | **PASS** | Shanu |
| `B1-33` | `rejected_upload_leaves_no_staged_job` | Rejected upload leaves no staged job | Passed (`1` item) | **PASS** | Shanu |
| `B2-01` | `key_forms` | Key normalization forms | Passed (`7` items) | **PASS** | Shanu |
| `B2-02` | `blank_or_missing_key_returns_none` | Blank/missing key returns `None` | Passed (`1` item) | **PASS** | Shanu |
| `B2-03` | `clean_sheet_has_no_issues` | Clean sheet has no issues | Passed (`1` item) | **PASS** | Shanu |
| `B2-04` | `missing_primary_id_is_blocking` | Missing primary ID is blocking | Passed (`1` item) | **PASS** | Shanu |
| `B2-05` | `duplicate_ids_flag_every_repeat_but_not_the_first` | Duplicate IDs flag repeats | Passed (`1` item) | **PASS** | Shanu |
| `B2-06` | `same_id_in_different_sheets_is_not_a_duplicate` | Same ID in different sheets allowed | Passed (`1` item) | **PASS** | Shanu |
| `B2-07` | `non_numeric_value_is_blocking` | Non-numeric value is blocking | Passed (`4` items) | **PASS** | Shanu |
| `B2-08` | `negative_value_is_blocking` | Negative value is blocking | Passed (`3` items) | **PASS** | Shanu |
| `B2-09` | `zero_is_valid_for_non_negative_fields` | Zero valid for non-negative fields | Passed (`1` item) | **PASS** | Shanu |
| `B2-10` | `blank_numeric_cell_is_treated_as_absent_not_invalid` | Blank numeric cell treated as absent | Passed (`1` item) | **PASS** | Shanu |
| `B2-11` | `multiple_problems_on_one_row_are_all_reported` | Multiple row problems all reported | Passed (`1` item) | **PASS** | Shanu |
| `B2-12` | `order_with_unknown_product_in_same_file` | Order with unknown product flagged | Passed (`1` item) | **PASS** | Shanu |
| `B2-13` | `reference_resolves_against_committed_store` | Reference resolves against committed store | Passed (`1` item) | **PASS** | Shanu |
| `B2-14` | `order_with_unknown_customer` | Order with unknown customer flagged | Passed (`1` item) | **PASS** | Shanu |
| `B2-15` | `order_line_unknown_order_and_product_reported_separately` | Order line unknown order & product reported separately | Passed (`1` item) | **PASS** | Shanu |
| `B2-16` | `bom_unknown_part_and_product` | BOM unknown part and product flagged | Passed (`1` item) | **PASS** | Shanu |
| `B2-17` | `supplies_unknown_supplier_and_part` | Supplies unknown supplier and part flagged | Passed (`1` item) | **PASS** | Shanu |
| `B2-18` | `inventory_unknown_part_and_warehouse` | Inventory unknown part and warehouse flagged | Passed (`1` item) | **PASS** | Shanu |
| `B2-19` | `self_loop_is_blocking` | Self-loop is blocking | Passed (`1` item) | **PASS** | Shanu |
| `B2-20` | `cycle_across_bom_and_orders_is_blocking` | Cycle across BOM and orders is blocking | Passed (`1` item) | **PASS** | Shanu |
| `B2-21` | `acyclic_chain_is_accepted` | Acyclic chain accepted | Passed (`1` item) | **PASS** | Shanu |
| `B2-22` | `zero_stock_is_warning_only` | Zero stock is warning only | Passed (`1` item) | **PASS** | Shanu |
| `B2-23` | `zero_stock_warning_applies_to_inventory_and_initial_stock_alias` | Zero stock warning applies to aliases | Passed (`1` item) | **PASS** | Shanu |
| `B2-24` | `positive_stock_raises_no_warning` | Positive stock raises no warning | Passed (`1` item) | **PASS** | Shanu |
| `B2-25` | `custom_business_rule_hook_results_are_merged` | Custom business rule hook merged | Passed (`1` item) | **PASS** | Shanu |
| `B2-26` | `preview_counts_inserts_updates_and_replace_deletes` | Preview counts inserts, updates, replace deletes | Passed (`1` item) | **PASS** | Shanu |
| `B2-27` | `preview_blocked_by_errors_and_optionally_by_warnings` | Preview blocked by errors and optional warnings | Passed (`1` item) | **PASS** | Shanu |
| `B2-28` | `valid_upload_validates_and_can_execute` | Valid upload validates and `can_execute=True` | Passed (`1` item) | **PASS** | Shanu |
| `B2-29` | `warnings_do_not_block_unless_strict` | Warnings do not block unless strict | Passed (`1` item) | **PASS** | Shanu |
| `B2-30` | `blocking_errors_set_validation_failed` | Blocking errors set validation failed | Passed (`1` item) | **PASS** | Shanu |
| `B2-31` | `missing_required_header_is_rejected` | Missing required header rejected | `XFAIL` (`strict=True`): missing headers accepted (`D-01`) | **FAIL** | Shanu |
| `B3-01` | `bad_uploads_return_400` | Bad uploads return `400` | Passed (`3` items) | **PASS** | Shanu |
| `B3-02` | `corrupt_xlsx_returns_400` | Corrupt `.xlsx` returns `400` | Passed (`1` item) | **PASS** | Shanu |
| `B3-03` | `unknown_import_id_returns_404` | Unknown `import_id` returns `404` | Passed (`2` items) | **PASS** | Shanu |
| `B3-04` | `execute_unknown_import_returns_404` | Execute unknown import returns `404` | Passed (`1` item) | **PASS** | Shanu |
| `B3-05` | `validate_without_import_id_returns_422` | Validate without `import_id` returns `422` | Passed (`1` item) | **PASS** | Shanu |
| `B3-06` | `upload_alone_does_not_change_graph_or_store` | Upload alone leaves graph/store unchanged | Passed (`1` item) | **PASS** | Shanu |
| `B3-07` | `execute_is_refused_when_validation_has_blocking_errors` | Execute refused on blocking errors | Passed (`1` item) | **PASS** | Shanu |
| `B3-08` | `execute_without_explicit_validate_still_validates_first` | Execute without `/validate` still validates | Passed (`1` item) | **PASS** | Shanu |
| `B3-09` | `errors_endpoint_lists_blocking_and_warning_items` | Errors endpoint lists blocking and warning items | Passed (`1` item) | **PASS** | Shanu |
| `B3-10` | `warning_only_import_can_still_be_committed` | Warning-only import can be committed | Passed (`1` item) | **PASS** | Shanu |
| `B3-11` | `strict_warnings_blocks_execute_flag` | `strict_warnings` blocks execution | Passed (`1` item) | **PASS** | Shanu |
| `B3-12` | `update_inserts_new_and_updates_existing_without_deleting` | `UPDATE` inserts new and updates existing | Passed (`1` item) | **PASS** | Shanu |
| `B3-13` | `update_is_idempotent` | `UPDATE` is idempotent | Passed (`1` item) | **PASS** | Shanu |
| `B3-14` | `preview_predicts_insert_and_update_counts` | Preview predicts insert and update counts | Passed (`1` item) | **PASS** | Shanu |
| `B3-15` | `replace_without_confirmation_is_refused` | `REPLACE` without confirmation refused | Passed (`1` item) | **PASS** | Shanu |
| `B3-16` | `replace_with_confirmation_but_empty_scope_is_refused` | `REPLACE` with empty scope refused | Passed (`1` item) | **PASS** | Shanu |
| `B3-17` | `replace_limited_to_named_scope_leaves_other_entities_alone` | Scoped `REPLACE` preserves other entities | Passed (`1` item) | **PASS** | Shanu |
| `B3-18` | `replace_scope_for_entity_not_in_file_deletes_nothing` | `REPLACE` for absent entity deletes nothing | Passed (`1` item) | **PASS** | Shanu |
| `B3-19` | `failure_during_commit_restores_store_and_graph` | Commit failure rolls back store and graph | Passed (`1` item) | **PASS** | Shanu |
| `B3-20` | `graph_is_only_refreshed_after_successful_commit` | Graph refreshed only after commit | Passed (`1` item) | **PASS** | Shanu |
| `B3-21` | `history_lists_jobs_newest_first_with_status_and_counts` | History lists newest first with status and counts | Passed (`1` item) | **PASS** | Shanu |
| `B3-22` | `committed_import_cannot_be_executed_twice` | Committed import cannot be re-executed | `XFAIL` (`strict=True`): `COMMITTED` import re-executed & overwrote history (`D-03`) | **FAIL** | Shanu |
| `B3-23` | `benchmark_unchanged_at_baseline` | Benchmark unchanged at baseline | Passed (`1` item) | **PASS** | Shanu |
| `B3-24` | `benchmark_unchanged_after_unrelated_update_import` | Benchmark unchanged after unrelated `UPDATE` | Passed (`1` item) | **PASS** | Shanu |
| `B3-25` | `benchmark_unchanged_after_rejected_import` | Benchmark unchanged after rejected import | Passed (`1` item) | **PASS** | Shanu |
| `TC-01` | `tc01_exact_scores_for_three_options` | Min-max normalization gives exact hand-calculated scores | Passed (`1` item) | **PASS** | Shanu |
| `TC-02` | `tc02_best_metric_scores_100_worst_scores_0` | Best metric scores `100`, worst `0` | Passed (`1` item) | **PASS** | Shanu |
| `TC-03` | `tc03_single_feasible_option_gets_perfect_score_and_rank_1` | Single feasible option scores `100` & rank `1` | Passed (`1` item) | **PASS** | Shanu |
| `TC-04` | `tc04_identical_metric_values_all_score_100_for_that_metric` | Identical metrics all score `100` | Passed (`1` item) | **PASS** | Shanu |
| `TC-05` | `tc05_zero_values_are_valid` | Zero metric values are valid | Passed (`1` item) | **PASS** | Shanu |
| `TC-06` | `tc06_numeric_strings_are_accepted_and_converted` | Numeric strings accepted and converted | Passed (`1` item) | **PASS** | Shanu |
| `TC-07` | `tc07_scores_are_rounded_to_two_decimals` | Scores rounded to two decimals | Passed (`1` item) | **PASS** | Shanu |
| `TC-08` | `tc08_scores_always_within_0_100` | Scores always within `0..100` | Passed (`1` item) | **PASS** | Shanu |
| `TC-09` | `tc09_default_weights_are_50_50` | Default weights are `50/50` | Passed (`1` item) | **PASS** | Shanu |
| `TC-10` | `tc10_cost_only_weight_picks_cheapest` | Cost-only weight picks cheapest | Passed (`1` item) | **PASS** | Shanu |
| `TC-11` | `tc11_delay_only_weight_picks_fastest` | Delay-only weight picks fastest | Passed (`1` item) | **PASS** | Shanu |
| `TC-12` | `tc12_custom_weights_change_winner` | Custom weights change winner | Passed (`1` item) | **PASS** | Shanu |
| `TC-13` | `tc13_invalid_weights_raise_value_error` | Invalid weights raise `ValueError` | Passed (`9` items) | **PASS** | Shanu |
| `TC-14` | `tc14_weight_sum_tolerance_accepts_float_noise` | Weight sum tolerance accepts float noise | Passed (`1` item) | **PASS** | Shanu |
| `TC-15` | `tc15_weights_not_mutated` | Weights dict not mutated | Passed (`1` item) | **PASS** | Shanu |
| `TC-16` | `tc16_invalid_weights_rejected_even_when_no_options` | Invalid weights rejected with empty options | Passed (`1` item) | **PASS** | Shanu |
| `TC-17` | `tc17_non_numeric_weight_raises_value_error` | Non-numeric weight raises `ValueError` | Passed (`1` item) | **PASS** | Shanu |
| `TC-18` | `tc18_none_weight_value_raises_value_error` | `None` weight raises `ValueError` | `XFAIL` (`strict=True`): raises `TypeError` instead of `ValueError` (`D-05`) | **FAIL** | Shanu |
| `TC-19` | `tc19_feasible_status_variants_are_ranked` | Feasible status variants ranked | Passed (`5` items) | **PASS** | Shanu |
| `TC-20` | `tc20_infeasible_status_variants_never_ranked` | Infeasible status variants never ranked | Passed (`4` items) | **PASS** | Shanu |
| `TC-21` | `tc21_unknown_status_is_unverified_not_feasible` | Unknown status treated as unverified | Passed (`5` items) | **PASS** | Shanu |
| `TC-22` | `tc22_is_feasible_boolean_true_and_false` | `is_feasible` boolean `True`/`False` handled | Passed (`1` item) | **PASS** | Shanu |
| `TC-23` | `tc23_is_feasible_takes_precedence_over_status` | `is_feasible` takes precedence over `status` | Passed (`1` item) | **PASS** | Shanu |
| `TC-24` | `tc24_truthy_non_bool_is_feasible_is_ignored` | String `'true'` ignored; falls back to `status` | Passed (`1` item) | **PASS** | Shanu |
| `TC-25` | `tc25_infeasible_option_does_not_distort_other_scores` | Infeasible option excluded from min/max normalization | Passed (`1` item) | **PASS** | Shanu |
| `TC-26` | `tc26_infeasible_option_keeps_reason_codes_visible` | Infeasible option keeps `reason_codes` visible | Passed (`1` item) | **PASS** | Shanu |
| `TC-27` | `tc27_all_infeasible_returns_no_recommendation` | All infeasible returns no recommendation | Passed (`1` item) | **PASS** | Shanu |
| `TC-28` | `tc28_bad_metric_values_are_insufficient_data` | Bad metric values marked `insufficient_data` | Passed (`11` items) | **PASS** | Shanu |
| `TC-29` | `tc29_missing_keys_are_treated_as_missing_data` | Missing keys treated as missing data | Passed (`1` item) | **PASS** | Shanu |
| `TC-30` | `tc30_incomplete_option_excluded_from_normalization` | Incomplete option excluded from normalization | Passed (`1` item) | **PASS** | Shanu |
| `TC-31` | `tc31_all_incomplete_returns_unranked_list` | All incomplete returns unranked list | Passed (`1` item) | **PASS** | Shanu |
| `TC-32` | `tc32_infeasible_option_with_garbage_metrics_does_not_raise` | Infeasible option with bad metrics does not raise | Passed (`1` item) | **PASS** | Shanu |
| `TC-33` | `tc33_ranks_are_consecutive_starting_at_1` | Ranks consecutive starting at `1` | Passed (`1` item) | **PASS** | Shanu |
| `TC-34` | `tc34_only_rank_1_is_recommended` | Only rank `1` is recommended | Passed (`1` item) | **PASS** | Shanu |
| `TC-35` | `tc35_rank_order_follows_descending_final_score` | Rank order follows descending `final_score` | Passed (`1` item) | **PASS** | Shanu |
| `TC-36` | `tc36_tie_on_score_broken_by_lower_cost` | Score tie broken by lower cost | Passed (`1` item) | **PASS** | Shanu |
| `TC-37` | `tc37_tie_on_score_and_cost_broken_by_lower_delay` | Score & cost tie broken by lower delay | Passed (`1` item) | **PASS** | Shanu |
| `TC-38` | `tc38_full_tie_broken_by_option_id` | Full tie broken by `option_id` | Passed (`1` item) | **PASS** | Shanu |
| `TC-39` | `tc39_result_independent_of_input_order` | Result independent of input order | Passed (`1` item) | **PASS** | Shanu |
| `TC-40` | `tc40_output_preserves_original_input_order` | Output preserves original input order | Passed (`1` item) | **PASS** | Shanu |
| `TC-41` | `tc41_repeated_calls_return_identical_results` | Repeated calls return identical results | Passed (`1` item) | **PASS** | Shanu |
| `TC-42` | `tc42_empty_input_returns_empty_list` | Empty input returns empty list | Passed (`1` item) | **PASS** | Shanu |
| `TC-43` | `tc43_empty_input_wrapper_message` | Empty input wrapper message returned | Passed (`1` item) | **PASS** | Shanu |
| `TC-44` | `tc44_input_not_mutated` | Input list/dicts not mutated | Passed (`1` item) | **PASS** | Shanu |
| `TC-45` | `tc45_generator_input_is_supported` | Generator input supported | Passed (`1` item) | **PASS** | Shanu |
| `TC-46` | `tc46_id_alias_used_when_option_id_missing` | `id` alias used when `option_id` missing | Passed (`1` item) | **PASS** | Shanu |
| `TC-47` | `tc47_generated_id_when_none_supplied` | Generated ID when none supplied | Passed (`1` item) | **PASS** | Shanu |
| `TC-48` | `tc48_numeric_option_id_converted_to_string` | Numeric `option_id` converted to string | Passed (`1` item) | **PASS** | Shanu |
| `TC-49` | `tc49_missing_action_type_defaults_to_unspecified` | Missing `action_type` defaults to `unspecified` | Passed (`1` item) | **PASS** | Shanu |
| `TC-50` | `tc50_reason_codes_default_to_empty_list_and_are_copied` | `reason_codes` defaults to `[]` and is copied | Passed (`1` item) | **PASS** | Shanu |
| `TC-51` | `tc51_duplicate_option_ids_do_not_crash_and_get_distinct_ranks` | Duplicate `option_id`s do not crash | Passed (`1` item) | **PASS** | Shanu |
| `TC-52` | `tc52_large_input_is_ranked_quickly_and_consistently` | Large input ranked quickly and consistently | Passed (`1` item) | **PASS** | Shanu |
| `TC-53` | `tc53_every_result_has_the_documented_fields_and_no_private_keys` | Documented fields present; no private keys | Passed (`1` item) | **PASS** | Shanu |
| `TC-54` | `tc54_rationale_mentions_scores_and_weights` | Rationale mentions scores and weights | Passed (`1` item) | **PASS** | Shanu |
| `TC-55` | `tc55_rationale_reflects_custom_weights` | Rationale reflects custom weights | Passed (`1` item) | **PASS** | Shanu |
| `TC-56` | `tc56_wrapper_metadata` | Wrapper metadata populated | Passed (`1` item) | **PASS** | Shanu |
| `TC-57` | `tc57_wrapper_counts_only_ranked_options` | Wrapper counts only ranked options | Passed (`1` item) | **PASS** | Shanu |
| `TC-58` | `tc58_wrapper_echoes_custom_weights` | Wrapper echoes custom weights | Passed (`1` item) | **PASS** | Shanu |
| `TC-59` | `tc59_wrapper_propagates_invalid_weights` | Wrapper propagates invalid weights | Passed (`1` item) | **PASS** | Shanu |
| `TC-60` | `tc60_sample_json_file_produces_a_recommendation` | Sample JSON file produces recommendation | Passed (`1` item) | **PASS** | Shanu |
| `D-01` | `database_models_register_all_expected_tables` | Sprint 3 ORM tables registered on `Base` metadata | Passed (`1` item, SQLite) | **PASS** | Shanu *(Soumya)* |
| `D-02` | `database_url_normalization_and_secret_masking` | PostgreSQL URLs normalized & passwords masked | Passed (`1` item, SQLite) | **PASS** | Shanu *(Soumya)* |
| `D-03` | `customer_repository_get_or_create_is_idempotent` | `CustomerRepository.get_or_create` idempotent | Passed (`1` item, SQLite) | **PASS** | Shanu *(Soumya)* |
| `D-04` | `session_scope_commits_success_and_rolls_back_exceptions` | `session_scope` commits success & rolls back errors | Passed (`1` item, SQLite) | **PASS** | Shanu *(Soumya)* |
| `D-05` | `import_dataset_payload_counts_rows_across_entity_types` | `total_input_rows` counts all entity buckets | Passed (`1` item, SQLite) | **PASS** | Shanu *(Soumya)* |
| `D-06` | `customer_code_derivation_is_deterministic_and_collision_resistant` | Derived customer IDs deterministic & collision-resistant | Passed (`1` item, SQLite) | **PASS** | Shanu *(Soumya)* |
| `D-07` | `alembic_revision_chain_has_single_expected_head` | Single Alembic head; `0002` follows `0001` | Passed (`1` item, SQLite) | **PASS** | Shanu *(Soumya)* |
| `E-01` | `validator_entity_aliases_are_stable` | Validator entity aliases stable | Passed (`1` item) | **PASS** | Shanu *(Divyanshu)* |
| `E-02` | `validator_adapter_maps_materials_and_supplier_materials_fields` | Adapter maps materials & supplier-materials fields | Passed (`1` item) | **PASS** | Shanu *(Divyanshu)* |
| `E-03` | `validator_adapter_maps_bom_inventory_and_order_line_contracts` | Adapter maps BOM, inventory & order-line contracts | Passed (`1` item) | **PASS** | Shanu *(Divyanshu)* |
| `E-04` | `validator_bundle_returns_compatible_keys_and_headers` | Validator bundle returns compatible keys & headers | Passed (`1` item) | **PASS** | Shanu *(Divyanshu)* |
| `E-05` | `persistence_adapter_applies_supplier_and_material_defaults` | Persistence adapter applies defaults | Passed (`1` item) | **PASS** | Shanu *(Divyanshu)* |
| `E-06` | `persistence_adapter_deduplicates_bom_headers_and_numbers_order_lines` | Persistence adapter deduplicates BOM & numbers order lines | Passed (`1` item) | **PASS** | Shanu *(Divyanshu)* |
| `E-07` | `persistence_adapter_routes_inventory_to_material_or_product` | Persistence adapter routes inventory to material/product | Passed (`1` item) | **PASS** | Shanu *(Divyanshu)* |

---

## C. Final Testing Summary

| Metric | Count |
|---|---:|
| Total Unique Test Cases | `273` |
| Passed | `265` |
| Failed | `8` |
| Partially Passed | `0` |
| Blocked | `0` |
| Not Executed | `0` |

*(Note: Shanu's `244` test functions expand to `306` pytest items when parametrised: `300` passed, `6` `xfail` representing `5` unique defects `D-01`–`D-05`.)*

---

## D. Previous Errors and Resolution Log

| Defect ID | Error / Issue | Initially Reported By | Fix / Resolution | Current Status |
|---|---|---|---|---|
| `DEF-S3-001` *(+ `ANUSHKA-DEF-02`)* | `HTTP 500` on `POST /api/recovery/recommend` (`AttributeError: 'str' object has no attribute 'get'` at `recovery_service.py:431`) | Sumit, Anushka | `recovery_service.py:429-436` updated to handle dict/list `recovery_options` (`838b65d`, PR #43) | **Resolved** |
| `DEF-S3-002` | Committed `UPDATE` import (`SUP-01` `recovery_lead_time_hours=3.0`) did not propagate to `SimulationService` (`delta_t_hours` stayed `3.0`) | Sumit | `graph_service.py`, `import_service.py`, `simulation_service.py` updated (`838b65d`, PR #43) | **Resolved** |
| `DEF-S3-003` | `/recovery` presets failed without fallback; `RecoveryOptionsTable.tsx` subtitle `"lower score ranks higher"` contradicted descending sort | Sumit | Backend `500` fixed in `838b65d`; `RecoveryOptionsTable.tsx:55-68` subtitle updated in `ee8e394` | **Resolved** |
| `DEF-S3-004` | `5` Ruff lint errors (`F821` `product_id` in `loader.py:123`; `I001` & `F841` in `ranking.py`; `I001` in `graph_service.py:242`) | Sumit | All `5` errors fixed across `838b65d` and `ee8e394` (`ruff check backend/ scripts/` exit `0`) | **Resolved** |
| `DEF-S3-005` | `ImportError: no pq wrapper available` (`psycopg_binary` `pq.pyd` blocked by Windows Application Control); `ortools` `WinError 4551` at `3b505a3` | Sumit | `ortools` collection resolved at `838b65d`; `pq.pyd` locally Windows-blocked, marked **User-Verified** | **Resolved (User-Verified)** |
| `ANUSHKA-DEF-01` | `RuntimeError: Form data requires "python-multipart" to be installed.` (`imports.py:44`) | Anushka | Installed `python-multipart 0.0.34` in `.venv`, but still missing from `requirements.txt` | **Partially Resolved** |
| `ANUSHKA-DEF-03` | `KeyError: 'detail'` in `test_recovery_error_responses_do_not_leak_internal_exceptions` | Anushka | Not confirmed fixed | **Open** |
| `ANUSHKA-DEF-04` | `KeyError: 'under_25ms'` in `GET /api/v1/simulation/benchmark` (`test_recovery_pipeline.py:580`) | Anushka | Not confirmed fixed | **Open** |
| `D-01` | Required CSV/XLSX columns/headers not enforced in `importing/validator.py` (`TC-DEF-01`, `missing_required_header_is_rejected`) | Shanu | Not confirmed fixed | **Open** |
| `D-02` | CSV field `> 128 KB` raises raw `csv.Error` (`HTTP 500` instead of `400`) | Shanu | Not confirmed fixed | **Open** |
| `D-03` | `COMMITTED` import can be re-executed in another mode, overwriting history | Shanu | Not confirmed fixed | **Open** |
| `D-04` | `GET /api/health` returns `1.0.0` while `/health` returns `2.0.0` | Shanu | Not confirmed fixed | **Open** |
| `D-05` | `_validate_weights()` raises `TypeError` instead of `ValueError` on `None` weight (`ranking.py`) | Shanu | Not confirmed fixed | **Open** |
