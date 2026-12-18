# Sprint 3 Database QA Report — Somya

## 1. Objective

Add and execute focused QA regression tests for the Sprint 3 PostgreSQL persistence and database integration work. The tests use the repository's existing SQLAlchemy models, database URL helpers, repository layer, transaction helper, import payload model, customer-code derivation, and Alembic revision metadata.

## 2. Scope and files referenced

The new test file is:

- `backend/tests/unit/test_sprint3_database_qa.py`

Implementation files exercised or inspected:

- `backend/app/database/base.py`
- `backend/app/database/connection.py`
- `backend/app/database/session.py`
- `backend/app/database/models/`
- `backend/app/database/repositories/orders.py`
- `backend/app/database/import_persistence.py`
- `backend/app/database/seeds/scenario_seeder.py`
- `alembic/versions/`

The tests use an isolated in-memory SQLite database where database operations are needed. They do not connect to a live PostgreSQL instance.

## 3. Test cases included

| Test case | What it verifies |
|---|---|
| `test_database_models_register_all_expected_tables` | The shared ORM metadata registers the 14 expected Sprint 3 database tables. |
| `test_database_url_normalization_and_secret_masking` | PostgreSQL URL normalization and masking of passwords in log-safe URLs. |
| `test_customer_repository_get_or_create_is_idempotent` | Repeated `get_or_create` calls return the same customer rather than inserting a duplicate. |
| `test_session_scope_commits_success_and_rolls_back_exceptions` | `session_scope` commits successful work and rolls back work when an exception occurs. |
| `test_import_dataset_payload_counts_rows_across_entity_types` | `ImportDatasetPayload.total_input_rows()` counts rows across populated entity buckets. |
| `test_customer_code_derivation_is_deterministic_and_collision_resistant` | Customer codes are deterministic and distinguish punctuation variants. |
| `test_alembic_revision_chain_has_single_expected_head` | Alembic has the expected single `0002` head descending from `0001`. |

## 4. Commands

Run the focused test file from the repository root:

```bash
pytest backend/tests/unit/test_sprint3_database_qa.py -v
```

Equivalent Python module command:

```bash
python -m pytest backend/tests/unit/test_sprint3_database_qa.py -v
```

## 5. Execution results

Executed in the extracted repository workspace using the available Python environment.

| Result | Count |
|---|---:|
| Passed | 7 |
| Failed | 0 |
| Skipped | 0 |
| Total | 7 |

Final pytest result:

```text
7 passed in 0.33s
```

## 6. Bugs and observations

- No failures were observed in these seven focused tests.
- This result applies only to the seven test cases listed above. It is not a claim that every database integration path has passed.
- The tests use SQLite for isolated persistence behavior. Live PostgreSQL connection, PostgreSQL-specific runtime behavior, and migration execution against a configured PostgreSQL server were not verified by this test run.

## 7. Limitations / not covered

- No live PostgreSQL database was configured or used.
- This focused suite does not replace the repository's existing database integration tests for full repository CRUD, scenario seeding, import Replace/Update transactions, or live database behavior.
- No source implementation files were modified as part of this test addition.

## 8. Final summary

The new focused Sprint 3 database QA test file contains seven executable tests. All seven passed in the local isolated test run. The test file and this report can be reviewed and committed as separate QA documentation/test additions.
