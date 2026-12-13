# RE:Flow Sprint 3 — Import Template Contract & Data Dictionary

**Owner:** Divyanshu Jain (CSV/XLSX Parsing & Normalization — `IMP-02`, `IMP-03`, `IMP-04`)  
**Downstream Consumers:** Aadee (Validation & Graph Refresh), Soumya (PostgreSQL Persistence), Ansh (FastAPI `ImportService`), Shanu (QA)  
**Branch:** `feature/new-epam-task`

---

## 1. Precedence Rules & Reconciliation

When reconciling Sprint 3 planning docs, Aadee/Ansh's existing import code, and Soumya's SQLAlchemy ORM schema (`backend/app/database/models/` & `backend/app/database/import_persistence.py`), the following strict precedence order applies:

1. **Header Identifier Names:** Follow Sprint 3 Planning Document Appendix B (`supplier_id`, `material_id`, `product_id`, `warehouse_id`, `customer_id`, `order_id`, `order_line_id`, `production_unit_id`, `required_quantity`, `ordered_quantity`, etc.).
2. **Types, Nullability, Ranges & Extra Columns:** Derived from Soumya's PostgreSQL/SQLAlchemy ORM models (`backend/app/database/models/*.py`), which hold the real `NOT NULL`, `UNIQUE`, `CHECK`, and type constraints.
3. **Backward Compatibility (Legacy Aliases):** An explicit, finite alias table in `backend/app/importing/templates.py` maps legacy sheet names and headers used by Ansh (`ImportService`) and Aadee (`validator.py`) (e.g., `parts` → `materials`, `part_id` → `material_id`, `to_product` → `product_id`, `from_part` → `material_id`, `unit_id` → `production_unit_id`, `stock_on_hand` → `quantity` in Inventory). No fuzzy or AI-based column guessing is permitted.
4. **SUPPLIES Gap (`OPEN DECISION #1`):** The 10 required sheets do not model the many-to-many `SUPPLIES` (`Supplier ↔ Material`) edge. An **optional** 11th sheet `Supplier_Materials` (`supplier_materials.csv`, legacy alias `supplies`) is added based on `SupplierMaterial`. Because it is optional (`required_sheet=False`), a 10-sheet workbook remains valid.
5. **Parser Boundary:** The parser performs **structural and value-type normalization only** — no business validation (`validator.py`), no database writes (`import_persistence.py`), no NetworkX graph mutation, and no FastAPI routes.

---

## 2. File, Format & Normalization Rules

| Rule | Specification | Policy / Notes |
|---|---|---|
| **Allowed Extensions** | `.csv`, `.xlsx` (case-insensitive) | `UNSUPPORTED_EXTENSION` otherwise |
| **Max File Size** | `10 MB` (`10 * 1024 * 1024` bytes) | Matches `ImportService.MAX_UPLOAD_BYTES` (`FILE_TOO_LARGE`) |
| **CSV Encoding & Delimiter** | `utf-8-sig` (UTF-8 with/without BOM); comma-delimited (`,`) only | No silent `latin-1` fallback (`ENCODING_ERROR`); no delimiter sniffing (**ASSUMPTION**) |
| **XLSX Reader** | `openpyxl.load_workbook(read_only=True, data_only=True)` | Evaluates cached formula values; workbook closed in `finally` |
| **Row Numbers** | 1-based source row (`header = 1`, first data row = `2`) | Blank rows skipped while preserving real source row numbers |
| **Text Normalization** | Trim outer whitespace; collapse internal whitespace runs; treat NBSP (`\u00a0`) & zero-width/BOM chars as whitespace; empty → `None` | Never coerces invalid data |
| **Identifier Normalization** | Trim outer whitespace/invisible chars; **preserve case & internal characters** (never strip leading zeros from text); numeric Excel cells like `1001.0` → `"1001"` | Policy flag `IDENTIFIER_POLICY = "preserve"` (**ASSUMPTION**) |
| **Integer / Float / Decimal** | Native numbers or clean numeric strings (`+/-`, outer whitespace); `5.0` → `5` for `int`; reject `5.7` for `int`, `"1,200"`, glued units (`"10kg"`), booleans, `NaN`, `inf` | `INVALID_INTEGER` / `INVALID_NUMBER` |
| **Date** | Native `date`/`datetime` or strict ISO-8601 (`YYYY-MM-DD`, or ISO datetime → `date`); reject `01/02/2026` and Excel serial numbers in non-date cells | `INVALID_DATE` |
| **Boolean** | `true/false`, `yes/no`, `1/0` (case-insensitive) and native `bool`/`0`/`1` | `INVALID_BOOLEAN` |
| **Enum** | Case-insensitive match against `allowed_values`, mapped to canonical value | `INVALID_ENUM` |
| **Unknown / Extra Headers** | Reported as `UNKNOWN_HEADER` (`severity="warning"`) and dropped before downstream handoff | **ASSUMPTION** — never silently passed downstream |
| **Duplicate Headers** | Detected **after** header normalization and alias resolution | `DUPLICATE_HEADER` (`severity="error"`) |

---

## 3. Entity Dependency Order (`ENTITY_ORDER`)

Regardless of worksheet order inside an `.xlsx` workbook, `ParseResult.entities`, `ParseResult.records`, and `ordered_entities(result)` always iterate in topological parent-to-child order:

1. `warehouses` (`Warehouses`) — independent master
2. `suppliers` (`Suppliers`) — independent Tier 1 master
3. `materials` (`Materials`) — independent Tier 2 master
4. `products` (`Products`) — independent Tier 3 master
5. `customers` (`Customers`) — independent Tier 4 master
6. `production_units` (`Production_Units`) — independent facility master
7. `supplier_materials` (`Supplier_Materials`, **optional**) — depends on `suppliers`, `materials`
8. `bom` (`BOM`) — depends on `products`, `materials`
9. `inventory` (`Inventory`) — depends on `warehouses`, `materials`, `products`
10. `orders` (`Orders`) — depends on `customers`
11. `order_lines` (`Order_Lines`) — depends on `orders`, `products`

---

## 4. Per-Entity Data Dictionary

### 4.1 `Warehouses` (`warehouses.csv` · key: `warehouses` · Required Sheet)
- **Depends on:** None
- **Sheet aliases:** `warehouses`, `warehouse`

| Column | Type | Required | Allowed / Constraints | Legacy Aliases | Downstream Target (DB / Validator) |
|---|---|---|---|---|---|
| `warehouse_id` | `id` | Yes | Max 64 chars, unique | `warehouse_code`, `id` | DB `warehouses.warehouse_code`; Validator `warehouse_id` |
| `name` | `str` | Yes | Max 255 chars | — | DB `warehouses.name`; Validator `name` |
| `location` | `str` | No | Max 255 chars | — | DB `warehouses.location` |
| `is_active` | `bool` | No | Default `True` in DB | — | DB `warehouses.is_active` |

### 4.2 `Suppliers` (`suppliers.csv` · key: `suppliers` · Required Sheet)
- **Depends on:** None
- **Sheet aliases:** `suppliers`, `supplier`

| Column | Type | Required | Allowed / Constraints | Legacy Aliases | Downstream Target (DB / Validator) |
|---|---|---|---|---|---|
| `supplier_id` | `id` | Yes | Max 64 chars, unique | `supplier_code`, `id` | DB `suppliers.supplier_code`; Validator `supplier_id` |
| `name` | `str` | Yes | Max 255 chars | — | DB `suppliers.name`; Validator `name` |
| `label` | `str` | No | Max 255 chars (DB defaults to `name`) | — | DB `suppliers.label` |
| `location` | `str` | No | Max 255 chars (DB defaults to `""`) | — | DB `suppliers.location` |
| `note` | `str` | No | Text | — | DB `suppliers.note` |
| `recovery_lead_time_hours` | `float` | No | `>= 0` (checked by validator/DB) | — | DB `suppliers.recovery_lead_time_hours`; Validator `recovery_lead_time_hours` |
| `is_active` | `bool` | No | Default `True` in DB | — | DB `suppliers.is_active` |

### 4.3 `Materials` (`materials.csv` · key: `materials` · Required Sheet)
- **Depends on:** None
- **Sheet aliases:** `materials`, `material`, `parts`, `part`

| Column | Type | Required | Allowed / Constraints | Legacy Aliases | Downstream Target (DB / Validator) |
|---|---|---|---|---|---|
| `material_id` | `id` | Yes | Max 64 chars, unique | `part_id`, `material_code`, `id` | DB `materials.material_code`; Validator `parts.part_id` |
| `name` | `str` | Yes | Max 255 chars | — | DB `materials.name`; Validator `parts.name` |
| `label` | `str` | No | Max 255 chars (DB defaults to `name`) | — | DB `materials.label` |
| `unit` | `str` | No | Max 32 chars (e.g., `pcs`, `kg`) | — | DB `materials.unit` |
| `stock_on_hand` | `int` | No | `>= 0` (DB defaults to `0`) | `stock` | DB `materials.stock_on_hand`; Validator `parts.stock_on_hand` |
| `daily_consumption` | `int` | No | `>= 0` (DB defaults to `0`) | — | DB `materials.daily_consumption`; Validator `parts.daily_consumption` |
| `days_of_supply` | `float` | No | `>= 0` (DB defaults to `0.0`) | — | DB `materials.days_of_supply` |
| `initial_stock_units` | `float` | No | `>= 0` (DB defaults to `stock_on_hand`) | — | DB `materials.initial_stock_units`; Validator `parts.initial_stock_units` |
| `hourly_consumption_units` | `float` | No | `>= 0` (DB defaults to `daily_consumption / 24`) | — | DB `materials.hourly_consumption_units`; Validator `parts.hourly_consumption_units` |

### 4.4 `Products` (`products.csv` · key: `products` · Required Sheet)
- **Depends on:** None
- **Sheet aliases:** `products`, `product`

| Column | Type | Required | Allowed / Constraints | Legacy Aliases | Downstream Target (DB / Validator) |
|---|---|---|---|---|---|
| `product_id` | `id` | Yes | Max 64 chars, unique | `product_code`, `id` | DB `products.product_code`; Validator `product_id` |
| `name` | `str` | Yes | Max 255 chars | — | DB `products.name`; Validator `name` |
| `label` | `str` | No | Max 255 chars (DB defaults to `name`) | — | DB `products.label` |
| `parts_needed` | `str` | No | Text summary | — | DB `products.parts_needed` |

### 4.5 `Customers` (`customers.csv` · key: `customers` · Required Sheet)
- **Depends on:** None
- **Sheet aliases:** `customers`, `customer`

| Column | Type | Required | Allowed / Constraints | Legacy Aliases | Downstream Target (DB / Validator) |
|---|---|---|---|---|---|
| `customer_id` | `id` | Yes | Max 64 chars, unique | `customer_code`, `id` | DB `customers.customer_code`; Validator `customer_id` |
| `name` | `str` | Yes | Max 255 chars, unique | — | DB `customers.name`; Validator `name` |

### 4.6 `Production_Units` (`production_units.csv` · key: `production_units` · Required Sheet)
- **Depends on:** None
- **Sheet aliases:** `production_units`, `production_unit`, `productionunits`

| Column | Type | Required | Allowed / Constraints | Legacy Aliases | Downstream Target (DB / Validator) |
|---|---|---|---|---|---|
| `production_unit_id` | `id` | Yes | Max 64 chars, unique | `unit_id`, `unit_code`, `id` | DB `production_units.unit_code`; Validator `unit_id` |
| `name` | `str` | Yes | Max 255 chars | — | DB `production_units.name`; Validator `name` |
| `location` | `str` | No | Max 255 chars | — | DB `production_units.location` |
| `capacity_per_hour` | `float` | No | `>= 0` | `capacity_units` | DB `production_units.capacity_per_hour` |
| `is_active` | `bool` | No | Default `True` in DB | — | DB `production_units.is_active` |

### 4.7 `Supplier_Materials` (`supplier_materials.csv` · key: `supplier_materials` · **Optional Sheet — OPEN DECISION #1**)
- **Depends on:** `suppliers`, `materials`
- **Sheet aliases:** `supplier_materials`, `supplier_material`, `supplies`

| Column | Type | Required | Allowed / Constraints | Legacy Aliases | Downstream Target (DB / Validator) |
|---|---|---|---|---|---|
| `supplier_id` | `id` | Yes | FK → `Suppliers.supplier_id` | `supplier_code`, `from_supplier`, `source` | DB `supplier_materials.supplier_id` (via `supplier_code`); Validator `supplies.supplier_id` |
| `material_id` | `id` | Yes | FK → `Materials.material_id` | `material_code`, `part_id`, `to_part`, `target` | DB `supplier_materials.material_id` (via `material_code`); Validator `supplies.part_id` |
| `lead_time_hours` | `int` | No | `>= 0` | — | DB `supplier_materials.lead_time_hours` |
| `max_capacity_units_per_day` | `int` | No | `>= 0` | — | DB `supplier_materials.max_capacity_units_per_day` |
| `unit_cost` | `decimal` | No | `>= 0`, `NUMERIC(12, 4)` | — | DB `supplier_materials.unit_cost` |
| `min_order_qty` | `int` | No | `>= 0` | — | DB `supplier_materials.min_order_qty` |
| `is_primary` | `bool` | No | Default `True` in DB | — | DB `supplier_materials.is_primary` |

### 4.8 `BOM` (`bom.csv` · key: `bom` · Required Sheet)
- **Depends on:** `products`, `materials`
- **Sheet aliases:** `bom`, `used_in`, `boms`, `bom_items`

| Column | Type | Required | Allowed / Constraints | Legacy Aliases | Downstream Target (DB / Validator) |
|---|---|---|---|---|---|
| `product_id` | `id` | Yes | FK → `Products.product_id` | `product_code`, `to_product`, `target` | DB `boms.product_id` (via `product_code`); Validator `bom.product_id` |
| `material_id` | `id` | Yes | FK → `Materials.material_id` | `material_code`, `part_id`, `from_part`, `source` | DB `bom_items.material_id` (via `material_code`); Validator `bom.part_id` |
| `required_quantity` | `int` | Yes | `> 0` (checked by validator/DB) | `quantity_per_unit`, `quantity_per_product`, `quantity` | DB `bom_items.quantity_per_unit`; Validator `bom.quantity_per_unit` |
| `version` | `str` | No | Max 32 chars (defaults to `"v1"`) | — | DB `boms.version` |
| `bom_id` | `id` | No | Max 64 chars (adapter synthesizes `BOM-<product_id>-<VERSION>` if omitted) | `bom_code`, `id` | DB `boms.bom_code`; Validator `bom.bom_id` |
| `is_active` | `bool` | No | Default `True` | — | DB `boms.is_active` |

### 4.9 `Inventory` (`inventory.csv` · key: `inventory` · Required Sheet)
- **Depends on:** `warehouses`, `materials`, `products`
- **Sheet aliases:** `inventory`, `stock`

| Column | Type | Required | Allowed / Constraints | Legacy Aliases | Downstream Target (DB / Validator) |
|---|---|---|---|---|---|
| `warehouse_id` | `id` | Yes | FK → `Warehouses.warehouse_id` | `warehouse_code` | DB `inventory.warehouse_id` (via `warehouse_code`); Validator `warehouse_id` |
| `item_type` | `enum` | Yes | `"material"` \| `"product"` (**ASSUMPTION**) | `type` | Determines `material_code` XOR `product_code` in `ImportDatasetPayload` |
| `item_id` | `id` | Yes | FK → `Materials.material_id` or `Products.product_id` | `material_id`, `part_id`, `material_code`, `product_code`, `id` | DB `material_code` XOR `product_code`; Validator `part_id` (when `material`) |
| `quantity` | `float` | Yes | `>= 0` | `physical_qty`, `stock_on_hand`, `initial_stock_units` | DB `inventory.physical_qty`; Validator `stock_on_hand` |
| `reserved_qty` | `float` | No | `>= 0` (DB defaults to `0.0`) | — | DB `inventory.reserved_qty` |
| `damaged_qty` | `float` | No | `>= 0` (DB defaults to `0.0`) | — | DB `inventory.damaged_qty` |
| `inventory_id` | `id` | No | Optional explicit key | — | Validator `inventory_id` (synthesized if omitted) |

### 4.10 `Orders` (`orders.csv` · key: `orders` · Required Sheet)
- **Depends on:** `customers`
- **Sheet aliases:** `orders`, `order`

| Column | Type | Required | Allowed / Constraints | Legacy Aliases | Downstream Target (DB / Validator) |
|---|---|---|---|---|---|
| `order_id` | `id` | Yes | Max 64 chars, unique | `order_code`, `id` | DB `orders.order_code`; Validator `order_id` |
| `customer_id` | `id` | No* | FK → `Customers.customer_id` (*DB NOT NULL; optional at parser header level for legacy single-sheet CSVs) | `customer_code`, `customer_name`, `customer` | DB `orders.customer_id` (via `customer_code` or `customer_name`); Validator `customer_id` |
| `label` | `str` | No | Max 255 chars (DB defaults to `order_id`) | — | DB `orders.label` |
| `deadline_date` | `date` | No | ISO-8601 `YYYY-MM-DD` | `deadline` | DB `orders.deadline_date` |
| `delivery_deadline_hours` | `float` | No | `> 0` (checked by validator/DB) | `deadline_hours` | DB `orders.delivery_deadline_hours`; Validator `delivery_deadline_hours` |
| `priority` | `int` | No | `>= 1` | — | DB `orders.priority` |
| `status` | `enum` | No | `"PENDING"` \| `"CONFIRMED"` \| `"IN_PROGRESS"` \| `"AT_RISK"` \| `"BREACHED"` \| `"FULFILLED"` \| `"CANCELLED"` (**ASSUMPTION**; DB default `"PENDING"`) | — | DB `orders.status` |
| `product_id` | `id` | No | Legacy Sprint 1–2 single-line order field | — | Retained for `validator.py` / `test_sprint3_routes.py` compatibility |
| `quantity` | `int` | No | Legacy Sprint 1–2 single-line order field | — | Retained for `validator.py` / `test_sprint3_routes.py` compatibility |

### 4.11 `Order_Lines` (`order_lines.csv` · key: `order_lines` · Required Sheet)
- **Depends on:** `orders`, `products`
- **Sheet aliases:** `order_lines`, `order_line`, `orderlines`

| Column | Type | Required | Allowed / Constraints | Legacy Aliases | Downstream Target (DB / Validator) |
|---|---|---|---|---|---|
| `order_line_id` | `id` | Yes | Max 64 chars, unique | `order_line_code`, `id` | DB `order_lines.order_line_code`; Validator `order_line_id` |
| `order_id` | `id` | Yes | FK → `Orders.order_id` | `order_code` | DB `order_lines.order_id` (via `order_code`); Validator `order_id` |
| `product_id` | `id` | Yes | FK → `Products.product_id` | `product_code` | DB `order_lines.product_id` (via `product_code`); Validator `product_id` |
| `ordered_quantity` | `int` | Yes | `> 0` | `quantity` | DB `order_lines.quantity`; Validator `quantity` |
| `line_number` | `int` | No | `>= 1` (adapter auto-assigns 1-based per order if omitted) | — | DB `order_lines.line_number` |
| `priority` | `int` | No | `>= 1` | — | DB `order_lines.priority` |
| `deadline_date` | `date` | No | ISO-8601 `YYYY-MM-DD` | `deadline` | DB `order_lines.deadline_date` |
| `delivery_deadline_hours` | `float` | No | `> 0` | `deadline_hours` | DB `order_lines.delivery_deadline_hours` |

---

## 5. Parser Output Contract & Error Codes

### 5.1 Normalized Record Shape
Each item in `ParseResult.records[entity_key]` is a `dict[str, Any]` containing:
- `"__row_number__"`: `int` (1-based source row; header = `1`, first data row = `2`).
- Every canonical field defined in `EntitySpec.fields` present in the sheet (or `None` for omitted optional fields present in the schema).
- Unknown columns are **dropped** after emitting an `UNKNOWN_HEADER` warning.

### 5.2 `ParseResult`, `ParsedEntity`, `ParseIssue`
- `ParseIssue(code, message, severity, file, sheet, row_number, column, value)` — `severity` is `"error"` or `"warning"`.
- `ParsedEntity(entity, sheet_name, source_file, headers, records, row_count)` — `headers` are canonical normalized column names.
- `ParseResult(status, entities, records, errors, warnings, source_file, file_type)`
  - `status == "success"`: zero errors.
  - `status == "partial"`: sheet/headers valid, at least one valid row retained in `records`, and one or more row-level errors in `errors`.
  - `status == "failed"`: file/workbook/sheet/header-level error, or zero usable rows parsed.
  - `entities` and `records` preserve `ENTITY_ORDER` key ordering.

### 5.3 Stable Error Codes
`UNSUPPORTED_EXTENSION`, `FILE_NOT_FOUND`, `FILE_TOO_LARGE`, `EMPTY_FILE`, `UNREADABLE_FILE`, `CORRUPT_WORKBOOK`, `ENCODING_ERROR`, `MALFORMED_CSV`, `MISSING_REQUIRED_SHEET`, `EMPTY_SHEET`, `MISSING_REQUIRED_HEADER`, `UNKNOWN_HEADER`, `DUPLICATE_HEADER`, `INVALID_INTEGER`, `INVALID_NUMBER`, `INVALID_DATE`, `INVALID_ENUM`, `INVALID_BOOLEAN`, `MISSING_REQUIRED_VALUE`.

---

## 6. Downstream Adapter Mappings & `ImportService` Shim

1. **`parse_import_bytes(filename, content, entity_type=None)`** (Ansh's `ImportService._parse_payload` hook):
   - Calls `parse_bytes(..., require_all_sheets=False)` so partial/scoped multi-sheet workbooks (such as `Suppliers` + `Materials`) are supported.
   - Raises `ValueError` on `status == "failed"`.
   - Adapts `result` via `to_validator_sheets(result)` and returns `(parsed_sheets, sheet_headers, display_names)` in the exact 3-tuple shape expected by `ImportService` and `validator.py`.
2. **`to_validator_sheets(result)`** (Aadee's `validate_import_sheets`):
   - Renames `materials` → `parts` (`part_id = material_id`), `supplier_materials` → `supplies` (`part_id = material_id`), `production_units` adds `unit_id = production_unit_id`, `bom` adds `part_id = material_id` and `quantity_per_unit = required_quantity`, `inventory` sets `inventory_id` + `stock_on_hand = quantity` + `part_id = item_id` (only when `item_type == "material"`), and `order_lines` sets `quantity = ordered_quantity`.
3. **`to_persistence_payload(result)`** (Soumya's `ImportDatasetPayload`):
   - Maps `*_id` → `*_code` (`supplier_code`, `material_code`, `product_code`, `warehouse_code`, `customer_code`, `order_code`, `order_line_code`, `unit_code`).
   - Splits flat `BOM` rows into deduplicated `boms` headers (`bom_code`, `product_code`, `version`, `is_active`) and `bom_items` rows (`bom_code`, `material_code`, `quantity_per_unit`).
   - Maps `Inventory` `(item_type, item_id)` into `material_code` XOR `product_code` with `physical_qty`, `reserved_qty`, `damaged_qty`.
   - Auto-assigns sequential 1-based `line_number` per `order_code` on `order_lines` when `line_number` is omitted.

---

## 7. Open Decisions / Assumptions

| # | Topic | Assumption / Recommended Default | Owner to Confirm |
|---|---|---|---|
| **1** | **SUPPLIES gap (`Supplier_Materials`)** | Add `Supplier_Materials` as an **optional** 11th sheet (`required_sheet=False`) mapping directly to `supplier_materials`. Ten-sheet workbooks remain valid. | Soumya, Aadee, Ansh |
| **2** | **`Inventory.item_type` enum** | Allowed values: `"material"` \| `"product"` (case-insensitive, normalized lowercase) to drive `material_code` XOR `product_code` in `inventory`. | Soumya, Aadee |
| **3** | **`Orders.status` enum** | Default `"PENDING"`; allowed: `PENDING`, `CONFIRMED`, `IN_PROGRESS`, `AT_RISK`, `BREACHED`, `FULFILLED`, `CANCELLED`. | Soumya, Ansh |
| **4** | **`Orders.customer_id` & legacy `product_id`/`quantity`** | `customer_id` is `NOT NULL` in DB, kept optional at parser header level while retaining optional `product_id`/`quantity` so legacy single-sheet `orders.csv` tests (`test_sprint3_routes.py`) continue to work. | Aadee, Ansh, Shanu |
| **5** | **BOM header vs items grouping** | Flat `BOM` rows are grouped by `(product_id, version)` into `boms` + `bom_items`; `bom_code` defaults to `BOM-<product_id>-<VERSION>` and `version` defaults to `"v1"`. If rows in the same group disagree on `is_active`, first explicit value wins. | Soumya |
| **6** | **Identifier casing policy** | `IDENTIFIER_POLICY = "preserve"`: trim outer whitespace, never alter case or strip leading zeros on text IDs; convert integer-valued floats (`1001.0`) to `"1001"`. | Aadee, Soumya |
| **7** | **Extra / unknown columns policy** | Report as `UNKNOWN_HEADER` warning (`severity="warning"`) and drop from normalized records; never pass unapproved columns downstream. | Aadee, Ansh |
| **8** | **CSV delimiter policy** | Strict comma-delimited (`,`) UTF-8 / UTF-8-BOM only; no delimiter sniffing and no `latin-1` fallback. | Shanu, Deep |
