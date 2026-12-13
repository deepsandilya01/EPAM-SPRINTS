# RE:Flow — PostgreSQL Column-Level Schema Design Specification

This document defines the exact relational PostgreSQL schema derived directly from the SQLAlchemy 2.x ORM models in [`backend/app/database/models/`](../backend/app/database/models/__init__.py) and Alembic migration [`0002_create_supply_chain_mvp_tables.py`](../alembic/versions/0002_create_supply_chain_mvp_tables.py) (`revision = 0002`, `down_revision = 0001`).

---

## 1. Global Conventions & Shared Patterns

- **Target Dialect & Driver:** PostgreSQL (`postgresql+psycopg://`) via SQLAlchemy 2.x; SQLite-compatible conditional indexes are declared alongside `postgresql_where` for isolated tests.
- **Migration Tracking:** `alembic_version (version_num VARCHAR(32) PRIMARY KEY)` tracks revision state (`0001` baseline → `0002` MVP tables).
- **Constraint Naming Conventions ([`backend/app/database/base.py`](../backend/app/database/base.py)):**
  - Primary keys: `pk_<table_name>`
  - Foreign keys: `fk_<table_name>_<column_0_name>_<referred_table_name>`
  - Unique constraints: `uq_<table_name>_<constraint_name>`
  - Check constraints: `ck_<table_name>_<constraint_name>`
  - Indexes: `ix_<table_name>_<column_0_label>`
- **Primary Keys (`TimestampMixin` & `uuid_pk_column` in [`mixins.py`](../backend/app/database/models/mixins.py)):**
  - Every application table uses `id UUID NOT NULL` (`Uuid(as_uuid=True)`) generated application-side via `uuid.uuid4`.
- **Audit Timestamps (`TimestampMixin`):**
  - Every table carries `created_at` and `updated_at` as `TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP` (SQLAlchemy also sets `default=utc_now` and `onupdate=utc_now`).
- **Portable JSON (`JSONVariant`):**
  - Maps to native PostgreSQL `JSONB` and falls back to `JSON` on SQLite.
- **Referential Integrity Policy:**
  - Master tables (`suppliers`, `materials`, `products`, `customers`, `warehouses`) use `ON DELETE RESTRICT` on child references to protect historical and operational integrity.
  - Strictly owned child-line tables (`bom_items.bom_id`, `order_lines.order_id`, `import_errors.import_job_id`) use `ON DELETE CASCADE`.

---

## 2. Entity Relationship Diagram

```mermaid
erDiagram
    suppliers ||--o{ supplier_materials : "fk_supplier_materials_supplier_id_suppliers (RESTRICT)"
    materials ||--o{ supplier_materials : "fk_supplier_materials_material_id_materials (RESTRICT)"
    products ||--o{ boms : "fk_boms_product_id_products (RESTRICT)"
    boms ||--o{ bom_items : "fk_bom_items_bom_id_boms (CASCADE)"
    materials ||--o{ bom_items : "fk_bom_items_material_id_materials (RESTRICT)"
    warehouses ||--o{ inventory : "fk_inventory_warehouse_id_warehouses (RESTRICT)"
    materials ||--o{ inventory : "fk_inventory_material_id_materials (RESTRICT)"
    products ||--o{ inventory : "fk_inventory_product_id_products (RESTRICT)"
    customers ||--o{ orders : "fk_orders_customer_id_customers (RESTRICT)"
    orders ||--o{ order_lines : "fk_order_lines_order_id_orders (CASCADE)"
    products ||--o{ order_lines : "fk_order_lines_product_id_products (RESTRICT)"
    import_jobs ||--o{ import_errors : "fk_import_errors_import_job_id_import_jobs (CASCADE)"
    production_units
```

---

## 3. Tier 1 & Tier 2 — Supply Network Tables ([`network.py`](../backend/app/database/models/network.py))

### 3.1 `suppliers` (`Supplier`)

| Column | PostgreSQL Type | Nullable | Default (Server / ORM) | Description |
|---|---|---|---|---|
| `id` | `UUID` | `NO` | ORM `uuid.uuid4` | Surrogate primary key |
| `supplier_code` | `VARCHAR(64)` | `NO` | — | Unique business identifier (e.g. `SUP-01`) |
| `name` | `VARCHAR(255)` | `NO` | — | Supplier legal/display name |
| `label` | `VARCHAR(255)` | `NO` | — | UI / graph node label |
| `location` | `VARCHAR(255)` | `NO` | `''` / `""` | Facility city/region |
| `note` | `TEXT` | `YES` | `NULL` | Operational qualification note |
| `recovery_lead_time_hours` | `FLOAT` | `YES` | `NULL` | Default recovery window input (hours) |
| `is_active` | `BOOLEAN` | `NO` | `true` / `True` | Active vendor flag |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Row creation timestamp |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Last modification timestamp |

- **Primary Key:** `pk_suppliers (id)`
- **Indexes:** `ix_suppliers_supplier_code` (`UNIQUE` on `supplier_code`), `ix_suppliers_name` (`name`)
- **Check Constraints:** `ck_suppliers_recovery_lead_time_non_negative`: `recovery_lead_time_hours IS NULL OR recovery_lead_time_hours >= 0`
- **ORM Relationships:** `supplier_materials -> list[SupplierMaterial]` (`lazy="select"`, `passive_deletes=True`)

### 3.2 `materials` (`Material`)

| Column | PostgreSQL Type | Nullable | Default (Server / ORM) | Description |
|---|---|---|---|---|
| `id` | `UUID` | `NO` | ORM `uuid.uuid4` | Surrogate primary key |
| `material_code` | `VARCHAR(64)` | `NO` | — | Unique business identifier (e.g. `PART-05`) |
| `name` | `VARCHAR(255)` | `NO` | — | Component/material name |
| `label` | `VARCHAR(255)` | `NO` | — | UI / graph node label |
| `unit` | `VARCHAR(32)` | `YES` | `NULL` | Unit of measure (e.g. `pcs`, `kg`) |
| `stock_on_hand` | `INTEGER` | `NO` | `0` / `0` | Whole-unit baseline stock |
| `daily_consumption` | `INTEGER` | `NO` | `0` / `0` | Daily unit burn rate |
| `days_of_supply` | `FLOAT` | `NO` | `0` / `0.0` | Baseline runway in days |
| `initial_stock_units` | `FLOAT` | `NO` | `0` / `0.0` | Simulation starting inventory (hours/units model) |
| `hourly_consumption_units` | `FLOAT` | `NO` | `0` / `0.0` | Simulation hourly burn rate |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Row creation timestamp |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Last modification timestamp |

- **Primary Key:** `pk_materials (id)`
- **Indexes:** `ix_materials_material_code` (`UNIQUE` on `material_code`), `ix_materials_name` (`name`)
- **Check Constraints:**
  - `ck_materials_stock_on_hand_non_negative`: `stock_on_hand >= 0`
  - `ck_materials_daily_consumption_non_negative`: `daily_consumption >= 0`
  - `ck_materials_days_of_supply_non_negative`: `days_of_supply >= 0`
  - `ck_materials_initial_stock_units_non_negative`: `initial_stock_units >= 0`
  - `ck_materials_hourly_consumption_units_non_negative`: `hourly_consumption_units >= 0`
- **ORM Relationships:** `supplier_materials`, `bom_items`, `inventory_records` (`lazy="select"`, `passive_deletes=True`)

### 3.3 `supplier_materials` (`SupplierMaterial`)

Represents Tier 1 → Tier 2 `SUPPLIES` edges in the supply-chain network.

| Column | PostgreSQL Type | Nullable | Default (Server / ORM) | Description |
|---|---|---|---|---|
| `id` | `UUID` | `NO` | ORM `uuid.uuid4` | Surrogate primary key |
| `supplier_id` | `UUID` | `NO` | — | FK → `suppliers.id` |
| `material_id` | `UUID` | `NO` | — | FK → `materials.id` |
| `lead_time_hours` | `INTEGER` | `YES` | `NULL` | Replenishment lead time |
| `max_capacity_units_per_day` | `INTEGER` | `YES` | `NULL` | Daily vendor supply cap |
| `unit_cost` | `NUMERIC(12, 4)` | `YES` | `NULL` | Unit procurement cost |
| `min_order_qty` | `INTEGER` | `YES` | `NULL` | Minimum order quantity |
| `is_primary` | `BOOLEAN` | `NO` | `true` / `True` | Primary sourcing lane flag |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Row creation timestamp |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Last modification timestamp |

- **Primary Key:** `pk_supplier_materials (id)`
- **Foreign Keys:**
  - `fk_supplier_materials_supplier_id_suppliers`: `supplier_id` → `suppliers(id)` `ON DELETE RESTRICT`
  - `fk_supplier_materials_material_id_materials`: `material_id` → `materials(id)` `ON DELETE RESTRICT`
- **Unique Constraints:** `uq_supplier_materials_supplier_material` (`supplier_id`, `material_id`)
- **Indexes:** `ix_supplier_materials_supplier_id`, `ix_supplier_materials_material_id`
- **Check Constraints:**
  - `ck_supplier_materials_lead_time_hours_non_negative`: `lead_time_hours IS NULL OR lead_time_hours >= 0`
  - `ck_supplier_materials_max_capacity_non_negative`: `max_capacity_units_per_day IS NULL OR max_capacity_units_per_day >= 0`
  - `ck_supplier_materials_unit_cost_non_negative`: `unit_cost IS NULL OR unit_cost >= 0`
  - `ck_supplier_materials_min_order_qty_non_negative`: `min_order_qty IS NULL OR min_order_qty >= 0`
- **ORM Relationships:** `supplier`, `material` (`lazy="joined"`)

---

## 4. Tier 3 — Manufacturing & BOM Tables ([`manufacturing.py`](../backend/app/database/models/manufacturing.py))

### 4.1 `products` (`Product`)

| Column | PostgreSQL Type | Nullable | Default (Server / ORM) | Description |
|---|---|---|---|---|
| `id` | `UUID` | `NO` | ORM `uuid.uuid4` | Surrogate primary key |
| `product_code` | `VARCHAR(64)` | `NO` | — | Unique business identifier (e.g. `PROD-01`) |
| `name` | `VARCHAR(255)` | `NO` | — | Finished product name |
| `label` | `VARCHAR(255)` | `NO` | — | UI / graph node label |
| `parts_needed` | `TEXT` | `YES` | `NULL` | Human-readable subcomponent summary |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Row creation timestamp |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Last modification timestamp |

- **Primary Key:** `pk_products (id)`
- **Indexes:** `ix_products_product_code` (`UNIQUE` on `product_code`), `ix_products_name` (`name`)
- **ORM Relationships:** `boms`, `order_lines`, `inventory_records` (`lazy="select"`, `passive_deletes=True`)

### 4.2 `boms` (`BOM`)

Versioned Bill of Materials headers enforcing at most one active version per finished product.

| Column | PostgreSQL Type | Nullable | Default (Server / ORM) | Description |
|---|---|---|---|---|
| `id` | `UUID` | `NO` | ORM `uuid.uuid4` | Surrogate primary key |
| `bom_code` | `VARCHAR(64)` | `NO` | — | Unique BOM code (e.g. `BOM-PROD-01-V1`) |
| `product_id` | `UUID` | `NO` | — | FK → `products.id` |
| `version` | `VARCHAR(32)` | `NO` | `'v1'` / `"v1"` | BOM revision label |
| `is_active` | `BOOLEAN` | `NO` | `true` / `True` | Active BOM flag |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Row creation timestamp |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Last modification timestamp |

- **Primary Key:** `pk_boms (id)`
- **Foreign Keys:** `fk_boms_product_id_products`: `product_id` → `products(id)` `ON DELETE RESTRICT`
- **Unique Constraints:** `uq_boms_product_version` (`product_id`, `version`)
- **Indexes:**
  - `ix_boms_bom_code` (`UNIQUE` on `bom_code`)
  - `ix_boms_product_id` (`product_id`)
  - `uq_boms_one_active_per_product` (`UNIQUE` partial index on `product_id` `WHERE is_active IS TRUE` in PostgreSQL; `WHERE is_active = 1` in SQLite)
- **ORM Relationships:** `product` (`lazy="joined"`), `items -> list[BOMItem]` (`lazy="selectin"`, `cascade="all, delete-orphan"`, `passive_deletes=True`)

### 4.3 `bom_items` (`BOMItem`)

Represents Tier 2 → Tier 3 `USED_IN` edges when attached to an active BOM.

| Column | PostgreSQL Type | Nullable | Default (Server / ORM) | Description |
|---|---|---|---|---|
| `id` | `UUID` | `NO` | ORM `uuid.uuid4` | Surrogate primary key |
| `bom_id` | `UUID` | `NO` | — | FK → `boms.id` |
| `material_id` | `UUID` | `NO` | — | FK → `materials.id` |
| `quantity_per_unit` | `INTEGER` | `NO` | `1` / `1` | Units of material per product unit |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Row creation timestamp |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Last modification timestamp |

- **Primary Key:** `pk_bom_items (id)`
- **Foreign Keys:**
  - `fk_bom_items_bom_id_boms`: `bom_id` → `boms(id)` `ON DELETE CASCADE`
  - `fk_bom_items_material_id_materials`: `material_id` → `materials(id)` `ON DELETE RESTRICT`
- **Unique Constraints:** `uq_bom_items_bom_material` (`bom_id`, `material_id`)
- **Indexes:** `ix_bom_items_bom_id`, `ix_bom_items_material_id`
- **Check Constraints:** `ck_bom_items_quantity_per_unit_positive`: `quantity_per_unit > 0`
- **ORM Relationships:** `bom` (`lazy="select"`), `material` (`lazy="joined"`)

### 4.4 `production_units` (`ProductionUnit`)

| Column | PostgreSQL Type | Nullable | Default (Server / ORM) | Description |
|---|---|---|---|---|
| `id` | `UUID` | `NO` | ORM `uuid.uuid4` | Surrogate primary key |
| `unit_code` | `VARCHAR(64)` | `NO` | — | Unique business identifier |
| `name` | `VARCHAR(255)` | `NO` | — | Facility or production line name |
| `location` | `VARCHAR(255)` | `YES` | `NULL` | Site location |
| `capacity_per_hour` | `FLOAT` | `YES` | `NULL` | Hourly output capacity |
| `is_active` | `BOOLEAN` | `NO` | `true` / `True` | Active production status |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Row creation timestamp |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Last modification timestamp |

- **Primary Key:** `pk_production_units (id)`
- **Indexes:** `ix_production_units_unit_code` (`UNIQUE` on `unit_code`), `ix_production_units_name` (`name`)
- **Check Constraints:** `ck_production_units_capacity_per_hour_non_negative`: `capacity_per_hour IS NULL OR capacity_per_hour >= 0`

---

## 5. Warehousing & Non-Polymorphic Inventory ([`inventory.py`](../backend/app/database/models/inventory.py))

### 5.1 `warehouses` (`Warehouse`)

| Column | PostgreSQL Type | Nullable | Default (Server / ORM) | Description |
|---|---|---|---|---|
| `id` | `UUID` | `NO` | ORM `uuid.uuid4` | Surrogate primary key |
| `warehouse_code` | `VARCHAR(64)` | `NO` | — | Unique business identifier |
| `name` | `VARCHAR(255)` | `NO` | — | Storage site name |
| `location` | `VARCHAR(255)` | `YES` | `NULL` | Geographic site location |
| `is_active` | `BOOLEAN` | `NO` | `true` / `True` | Active site flag |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Row creation timestamp |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Last modification timestamp |

- **Primary Key:** `pk_warehouses (id)`
- **Indexes:** `ix_warehouses_warehouse_code` (`UNIQUE` on `warehouse_code`), `ix_warehouses_name` (`name`)
- **ORM Relationships:** `inventory_records -> list[Inventory]` (`lazy="select"`, `passive_deletes=True`)

### 5.2 `inventory` (`Inventory`)

Uses separate nullable foreign keys (`material_id`, `product_id`) instead of a polymorphic FK, enforced by an XOR `CHECK` constraint and partial unique indexes.

| Column | PostgreSQL Type | Nullable | Default (Server / ORM) | Description |
|---|---|---|---|---|
| `id` | `UUID` | `NO` | ORM `uuid.uuid4` | Surrogate primary key |
| `warehouse_id` | `UUID` | `NO` | — | FK → `warehouses.id` |
| `material_id` | `UUID` | `YES` | `NULL` | FK → `materials.id` (mutually exclusive with `product_id`) |
| `product_id` | `UUID` | `YES` | `NULL` | FK → `products.id` (mutually exclusive with `material_id`) |
| `physical_qty` | `FLOAT` | `NO` | `0` / `0.0` | On-hand physical units |
| `reserved_qty` | `FLOAT` | `NO` | `0` / `0.0` | Allocated/reserved units |
| `damaged_qty` | `FLOAT` | `NO` | `0` / `0.0` | Non-usable damaged units |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Row creation timestamp |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Last modification timestamp |

- **Primary Key:** `pk_inventory (id)`
- **Foreign Keys:**
  - `fk_inventory_warehouse_id_warehouses`: `warehouse_id` → `warehouses(id)` `ON DELETE RESTRICT`
  - `fk_inventory_material_id_materials`: `material_id` → `materials(id)` `ON DELETE RESTRICT`
  - `fk_inventory_product_id_products`: `product_id` → `products(id)` `ON DELETE RESTRICT`
- **Indexes:**
  - `ix_inventory_warehouse_id`, `ix_inventory_material_id`, `ix_inventory_product_id`
  - `uq_inventory_warehouse_material` (`UNIQUE` partial index on `(warehouse_id, material_id)` `WHERE material_id IS NOT NULL`)
  - `uq_inventory_warehouse_product` (`UNIQUE` partial index on `(warehouse_id, product_id)` `WHERE product_id IS NOT NULL`)
- **Check Constraints:**
  - `ck_inventory_single_item_target`: `(material_id IS NOT NULL AND product_id IS NULL) OR (material_id IS NULL AND product_id IS NOT NULL)`
  - `ck_inventory_physical_qty_non_negative`: `physical_qty >= 0`
  - `ck_inventory_reserved_qty_non_negative`: `reserved_qty >= 0`
  - `ck_inventory_damaged_qty_non_negative`: `damaged_qty >= 0`
- **ORM Relationships & Properties:** `warehouse`, `material`, `product` (`lazy="joined"`); computed `available_qty = max(0.0, physical_qty - reserved_qty - damaged_qty)`

---

## 6. Tier 4 — Customers & Orders ([`orders.py`](../backend/app/database/models/orders.py))

### 6.1 `customers` (`Customer`)

| Column | PostgreSQL Type | Nullable | Default (Server / ORM) | Description |
|---|---|---|---|---|
| `id` | `UUID` | `NO` | ORM `uuid.uuid4` | Surrogate primary key |
| `customer_code` | `VARCHAR(64)` | `NO` | — | Unique business identifier (`CUST-<SLUG>-<HEX6>`) |
| `name` | `VARCHAR(255)` | `NO` | — | Unique customer organization name |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Row creation timestamp |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Last modification timestamp |

- **Primary Key:** `pk_customers (id)`
- **Indexes:** `ix_customers_customer_code` (`UNIQUE`), `ix_customers_name` (`UNIQUE`)
- **ORM Relationships:** `orders -> list[Order]` (`lazy="select"`, `passive_deletes=True`)

### 6.2 `orders` (`Order`)

| Column | PostgreSQL Type | Nullable | Default (Server / ORM) | Description |
|---|---|---|---|---|
| `id` | `UUID` | `NO` | ORM `uuid.uuid4` | Surrogate primary key |
| `order_code` | `VARCHAR(64)` | `NO` | — | Unique business identifier (e.g. `ORD-01`) |
| `customer_id` | `UUID` | `NO` | — | FK → `customers.id` |
| `label` | `VARCHAR(255)` | `YES` | `NULL` | UI / graph order label |
| `deadline_date` | `DATE` | `YES` | `NULL` | Calendar delivery commitment |
| `delivery_deadline_hours` | `FLOAT` | `YES` | `NULL` | Simulation deadline offset in hours |
| `priority` | `INTEGER` | `YES` | `NULL` | Default order priority rank (`>= 1`) |
| `status` | `VARCHAR(32)` | `NO` | `'PENDING'` / `"PENDING"` | Lifecycle status |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Row creation timestamp |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Last modification timestamp |

- **Primary Key:** `pk_orders (id)`
- **Foreign Keys:** `fk_orders_customer_id_customers`: `customer_id` → `customers(id)` `ON DELETE RESTRICT`
- **Indexes:** `ix_orders_order_code` (`UNIQUE`), `ix_orders_customer_id`
- **Check Constraints:**
  - `ck_orders_delivery_deadline_hours_positive`: `delivery_deadline_hours IS NULL OR delivery_deadline_hours > 0`
  - `ck_orders_priority_positive`: `priority IS NULL OR priority >= 1`
- **ORM Relationships:** `customer` (`lazy="joined"`), `lines -> list[OrderLine]` (`lazy="selectin"`, `cascade="all, delete-orphan"`, `passive_deletes=True`)

### 6.3 `order_lines` (`OrderLine`)

Represents Tier 3 → Tier 4 `FULFILLS` edges and supports line-level delivery/priority overrides falling back to `orders`.

| Column | PostgreSQL Type | Nullable | Default (Server / ORM) | Description |
|---|---|---|---|---|
| `id` | `UUID` | `NO` | ORM `uuid.uuid4` | Surrogate primary key |
| `order_line_code` | `VARCHAR(64)` | `NO` | — | Unique line identifier (e.g. `ORD-01-L01`) |
| `order_id` | `UUID` | `NO` | — | FK → `orders.id` |
| `product_id` | `UUID` | `NO` | — | FK → `products.id` |
| `line_number` | `INTEGER` | `NO` | `1` / `1` | 1-based line ordinal within order |
| `quantity` | `INTEGER` | `NO` | — | Ordered finished product quantity (`> 0`) |
| `priority` | `INTEGER` | `YES` | `NULL` | Optional line priority override (`>= 1`) |
| `deadline_date` | `DATE` | `YES` | `NULL` | Optional line calendar deadline override |
| `delivery_deadline_hours` | `FLOAT` | `YES` | `NULL` | Optional line deadline hours override |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Row creation timestamp |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Last modification timestamp |

- **Primary Key:** `pk_order_lines (id)`
- **Foreign Keys:**
  - `fk_order_lines_order_id_orders`: `order_id` → `orders(id)` `ON DELETE CASCADE`
  - `fk_order_lines_product_id_products`: `product_id` → `products(id)` `ON DELETE RESTRICT`
- **Unique Constraints:** `uq_order_lines_order_line_number` (`order_id`, `line_number`)
- **Indexes:** `ix_order_lines_order_line_code` (`UNIQUE`), `ix_order_lines_order_id`, `ix_order_lines_product_id`
- **Check Constraints:**
  - `ck_order_lines_line_number_positive`: `line_number >= 1`
  - `ck_order_lines_quantity_positive`: `quantity > 0`
  - `ck_order_lines_line_priority_positive`: `priority IS NULL OR priority >= 1`
  - `ck_order_lines_line_delivery_deadline_hours_positive`: `delivery_deadline_hours IS NULL OR delivery_deadline_hours > 0`
- **ORM Relationships & Properties:** `order` (`lazy="select"`), `product` (`lazy="joined"`); computed `effective_priority`, `effective_deadline_date`, and `effective_delivery_deadline_hours` inherit parent `Order` values when the line field is `NULL`

---

## 7. Import Audit Tables ([`importing.py`](../backend/app/database/models/importing.py))

### 7.1 `import_jobs` (`ImportJob`)

| Column | PostgreSQL Type | Nullable | Default (Server / ORM) | Description |
|---|---|---|---|---|
| `id` | `UUID` | `NO` | ORM `uuid.uuid4` | Surrogate primary key |
| `dataset_scope` | `VARCHAR(128)` | `NO` | — | Scope identifier (e.g. `canonical_scenario_seed`) |
| `import_mode` | `VARCHAR(32)` | `NO` | — | `'replace'` or `'update'` |
| `status` | `VARCHAR(32)` | `NO` | `'pending'` / `"pending"` | Job execution status |
| `source_filename` | `VARCHAR(255)` | `YES` | `NULL` | Uploaded CSV/XLSX/JSON filename |
| `file_format` | `VARCHAR(16)` | `YES` | `NULL` | `'csv'`, `'xlsx'`, or `'json'` |
| `total_rows` | `INTEGER` | `NO` | `0` / `0` | Total input rows processed |
| `inserted_count` | `INTEGER` | `NO` | `0` / `0` | Rows inserted |
| `updated_count` | `INTEGER` | `NO` | `0` / `0` | Rows updated |
| `skipped_count` | `INTEGER` | `NO` | `0` / `0` | Unchanged rows skipped |
| `failed_count` | `INTEGER` | `NO` | `0` / `0` | Rows failed |
| `warning_count` | `INTEGER` | `NO` | `0` / `0` | Warnings recorded |
| `summary_json` | `JSONB` | `YES` | `NULL` | Structured outcome summary, metadata & simulation params |
| `started_at` | `TIMESTAMP WITH TIME ZONE` | `YES` | `NULL` | Job start time |
| `completed_at` | `TIMESTAMP WITH TIME ZONE` | `YES` | `NULL` | Job completion time |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Row creation timestamp |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Last modification timestamp |

- **Primary Key:** `pk_import_jobs (id)`
- **Indexes:** `ix_import_jobs_status`, `ix_import_jobs_dataset_scope`, `ix_import_jobs_created_at`
- **Check Constraints:**
  - `ck_import_jobs_import_mode_valid`: `import_mode IN ('replace', 'update')`
  - `ck_import_jobs_status_valid`: `status IN ('pending', 'running', 'completed', 'failed', 'rolled_back')`
  - `ck_import_jobs_file_format_valid`: `file_format IS NULL OR file_format IN ('csv', 'xlsx', 'json')`
  - `ck_import_jobs_total_rows_non_negative`, `ck_import_jobs_inserted_count_non_negative`, `ck_import_jobs_updated_count_non_negative`, `ck_import_jobs_skipped_count_non_negative`, `ck_import_jobs_failed_count_non_negative`, `ck_import_jobs_warning_count_non_negative` (`>= 0`)
- **ORM Relationships:** `errors -> list[ImportError]` (`lazy="select"`, `cascade="all, delete-orphan"`, `passive_deletes=True`)

### 7.2 `import_errors` (`ImportError`)

| Column | PostgreSQL Type | Nullable | Default (Server / ORM) | Description |
|---|---|---|---|---|
| `id` | `UUID` | `NO` | ORM `uuid.uuid4` | Surrogate primary key |
| `import_job_id` | `UUID` | `NO` | — | FK → `import_jobs.id` |
| `entity_type` | `VARCHAR(64)` | `NO` | — | Target entity name |
| `row_number` | `INTEGER` | `YES` | `NULL` | 1-based source row index (`>= 1`) |
| `business_key` | `VARCHAR(128)` | `YES` | `NULL` | Offending business code |
| `field_name` | `VARCHAR(128)` | `YES` | `NULL` | Offending field/column |
| `error_code` | `VARCHAR(64)` | `NO` | — | Structured error/warning code |
| `severity` | `VARCHAR(16)` | `NO` | `'error'` / `"error"` | `'error'` or `'warning'` |
| `message` | `TEXT` | `NO` | — | Sanitized validation/persistence detail |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Row creation timestamp |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | `NO` | `CURRENT_TIMESTAMP` | Last modification timestamp |

- **Primary Key:** `pk_import_errors (id)`
- **Foreign Keys:** `fk_import_errors_import_job_id_import_jobs`: `import_job_id` → `import_jobs(id)` `ON DELETE CASCADE`
- **Indexes:** `ix_import_errors_import_job_id`, `ix_import_errors_error_code`
- **Check Constraints:**
  - `ck_import_errors_row_number_positive`: `row_number IS NULL OR row_number >= 1`
  - `ck_import_errors_severity_valid`: `severity IN ('error', 'warning')`
- **ORM Relationships:** `import_job` (`lazy="select"`)

---

## 8. Migration Order & Canonical Seed Baseline

1. **DDL Creation Order (`0002` upgrade):** `customers` → `import_jobs` → `materials` → `production_units` → `products` → `suppliers` → `warehouses` → `boms` → `import_errors` → `inventory` → `orders` → `supplier_materials` → `bom_items` → `order_lines` (dropped in exact reverse order on `downgrade`).
2. **Canonical Baseline Counts ([`scenario_seeder.py`](../backend/app/database/seeds/scenario_seeder.py)):**
   - Populated (`49` domain rows + audit record): `suppliers` (`2`), `materials` (`5`), `supplier_materials` (`6`), `products` (`2`), `boms` (`2`), `bom_items` (`5`), `customers` (`7`), `orders` (`10`), `order_lines` (`10`).
   - Intentionally unpopulated (`0` rows): `warehouses`, `inventory`, `production_units`.
