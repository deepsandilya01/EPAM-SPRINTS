# Entity & Business-Key Naming Alignment Notes

## 1. Why These Changes Were Made

RE:Flow works across three connected data formats:

1. **PostgreSQL Relational Schema ([`DATABASE_SCHEMA.md`](./DATABASE_SCHEMA.md))** — uses normalized table names (`suppliers`, `materials`, `supplier_materials`, `products`, `boms`, `bom_items`, `warehouses`, `inventory`, `customers`, `orders`, `order_lines`, `production_units`) and `*_code` business identifiers (`supplier_code`, `material_code`, `product_code`, `bom_code`, `warehouse_code`, `customer_code`, `order_code`, `order_line_code`, `unit_code`) alongside UUID `id` primary keys.
2. **Canonical JSON / NetworkX Graph** — uses `nodes` (`suppliers`, `parts`, `products`, `orders`) and `edges` (`supplies`, `used_in`, `fulfills`) keyed by `id` / `*_id`.
3. **CSV / XLSX Import Templates** — support friendly sheet names (`Suppliers`, `Parts` / `Materials`, `Products`, `BOM`, `Supplies`, `Orders`, etc.).

Previously, `db_loader.py`, `validator.py`, and `import_service.py` only checked `*_id` / `id` and JSON-style sheet names (`parts`, `supplies`, `bom`). If an ORM object carrying a UUID `id` and `*_code` business key was passed to `db_loader.py`, it risked picking the UUID instead of the business code, and uploads using PostgreSQL table/column headers (`materials`, `supplier_materials`, `bom_items`, `supplier_code`, `material_code`, `order_code`) failed key detection or validation.

These updates align all three layers cleanly **without altering existing API contracts, CSV templates, or PostgreSQL tables**.

---

## 2. Canonical vs. Database Mapping Reference

| PostgreSQL Table | Business Key Column | Import / Graph Alias(es) |
|---|---|---|
| `suppliers` | `supplier_code` | `suppliers`, `supplier_id`, `id` |
| `materials` | `material_code` | `parts`, `materials`, `part_id`, `material_id`, `id` |
| `supplier_materials` | `(supplier_id, material_id)` | `supplies`, `supplier_materials` |
| `products` | `product_code` | `products`, `product_id`, `id` |
| `boms` + `bom_items` | `bom_code`, `(bom_id, material_id)` | `bom`, `boms`, `bom_items`, `used_in` |
| `warehouses` | `warehouse_code` | `warehouses`, `warehouse_id`, `id` |
| `inventory` | `(warehouse_id, material_id / product_id)` | `inventory`, `stock`, `inventory_id` |
| `customers` | `customer_code` | `customers`, `customer_id`, `id` |
| `orders` | `order_code` | `orders`, `order_id`, `id` |
| `order_lines` | `order_line_code` | `order_lines`, `order_line_id`, `fulfills` |
| `production_units` | `unit_code` | `production_units`, `unit_id`, `production_unit_id`, `id` |

---

## 3. Changes Implemented & Rationale

### A. [`backend/app/graph/db_loader.py`](../backend/app/graph/db_loader.py)
- **Prioritized `*_code` before `id` in `_normalize_node_list()`:** Prevents SQLAlchemy ORM models (which carry a UUID `id` primary key alongside `supplier_code`, `material_code`, `product_code`, `order_code`) from using UUIDs as NetworkX node IDs. Also backfills canonical `supplier_id`/`part_id`/`product_id`/`order_id` attributes on normalized dicts.
- **Added `_enrich_order_record()` and `_resolve_edge_endpoint()`:** Allows `load_graph_from_committed_records()` to read both plain dictionaries and ORM objects (`SupplierMaterial`, `BOMItem`, `OrderLine`, `Order`), resolving `.customer`, `.lines`, `.supplier.supplier_code`, `.material.material_code`, and `.product.product_code`.
- **Supported PostgreSQL collection keys alongside graph keys:** Recognizes `materials` alongside `parts`, `supplier_materials` alongside `supplies`, `bom_items`/`bom` alongside `used_in`, and `order_lines` alongside `fulfills`.

### B. [`backend/app/importing/validator.py`](../backend/app/importing/validator.py)
- **Added `*_code` keys to `ENTITY_KEY_FIELDS`:** Supports `supplier_code`, `material_code`, `product_code`, `bom_code`, `warehouse_code`, `customer_code`, `order_code`, `order_line_code`, and `unit_code` across primary-key, duplicate, foreign-key, and DAG acyclicity checks.
- **Added `SHEET_NAME_ALIASES` & `_normalize_sheet_aliases()`:** Normalizes PostgreSQL table names (`materials`, `supplier_materials`, `boms`, `bom_items`, `used_in`) into the validator's internal buckets (`parts`, `supplies`, `bom`) so callers passing database-named sheets get consistent validation and preview counts.
- **Extracted `_pick_field()`:** Removes repeated inline fallback chains in `extract_record_key()`, `_validate_relationships()`, and `_validate_dag_acyclicity()`, and adds missing `product_code`/`product_id` and `warehouse_code`/`warehouse_id` validation on `inventory` rows.

### C. [`backend/app/services/import_service.py`](../backend/app/services/import_service.py)
- **Expanded `SHEET_ALIASES`, `REQUIRED_COLUMNS`, and `_infer_entity_from_csv()`:** Recognizes both template headers (`supplier_id`, `part_id`) and database schema headers (`supplier_code`, `material_code`, `product_code`, `order_code`, `bom_items`, `supplier_materials`).
- **Removed duplicate key-extraction logic:** `_extract_record_key()` now delegates directly to [`validator.extract_record_key()`](../backend/app/importing/validator.py) so validation and persistence never drift on key resolution.
- **Aligned `_coerce_entity_record()`:** Stores both `*_code` and `*_id` aliases cleanly when staging committed records.
- **Added `ImportService.build_database_import_payload()`:** Provides a clean adapter turning normalized import sheets (`parts`, `supplies`, `bom`, `bom_items`, `*_id`) into a PostgreSQL-ready [`ImportDatasetPayload`](../backend/app/database/import_persistence.py) (`materials`, `supplier_materials`, `boms`, `bom_items`, `*_code`) without changing existing test-store isolation.

### D. [`backend/tests/unit/test_import_validation_and_graph_refresh.py`](../backend/tests/unit/test_import_validation_and_graph_refresh.py)
- Added `test_validator_and_db_loader_support_postgres_entity_names_and_code_keys` to verify PostgreSQL table/column names, ORM-like objects with UUID `id` + `*_code`, and `ImportService.build_database_import_payload()`.

---

## 4. Verification Results

- `.\.venv\Scripts\python -m pytest backend/tests -q`: **`269 passed in 15.10s`** (`0` failures, `0` warnings)
- `.\.venv\Scripts\ruff check backend alembic`: **`All checks passed!`**
- `git diff --check` across modified files: exited cleanly (`0`)
