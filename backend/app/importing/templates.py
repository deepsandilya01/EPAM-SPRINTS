"""
Project: RE:Flow
Sprint: 3
File: backend/app/importing/templates.py

Primary Owner: Divyanshu Jain
Role: CSV/XLSX Parsing & Normalization (IMP-02, IMP-03, IMP-04)

Purpose:
Declarative single source of truth for RE:Flow CSV/XLSX import templates:
canonical entity specifications, required sheets, column schemas, finite legacy
aliases, file constraints, and topological dependency ordering.
"""

from __future__ import annotations

import pathlib
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple

# ASSUMPTION: Preserve identifier case and internal characters after trimming;
# numeric Excel IDs such as 1001.0 are normalized to "1001" while leading zeros
# in text IDs are never stripped.
IDENTIFIER_POLICY: str = "preserve"

ALLOWED_EXTENSIONS: frozenset[str] = frozenset({".csv", ".xlsx"})

# Aligned with ImportService.MAX_UPLOAD_BYTES (10 MB).
MAX_FILE_SIZE_BYTES: int = 10 * 1024 * 1024


class FieldType(str, Enum):
    """Supported normalized field types across CSV/XLSX templates."""

    STR = "str"
    ID = "id"
    INT = "int"
    FLOAT = "float"
    DECIMAL = "decimal"
    DATE = "date"
    BOOL = "bool"
    ENUM = "enum"


@dataclass(frozen=True)
class FieldSpec:
    """Declarative specification for one canonical column in an import entity."""

    name: str
    type: FieldType
    required: bool = False
    aliases: Tuple[str, ...] = ()
    allowed_values: Tuple[str, ...] = ()
    min_value: Optional[float | int] = None


@dataclass(frozen=True)
class EntitySpec:
    """Declarative specification for one CSV/XLSX import entity."""

    key: str
    sheet_name: str
    csv_filename: str
    fields: Tuple[FieldSpec, ...]
    depends_on: Tuple[str, ...] = ()
    required_sheet: bool = True
    sheet_aliases: Tuple[str, ...] = ()
    _field_map: Dict[str, FieldSpec] = field(init=False, repr=False, compare=False)
    _alias_map: Dict[str, str] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        field_map = {spec.name: spec for spec in self.fields}
        alias_map: Dict[str, str] = {}
        for spec in self.fields:
            alias_map[spec.name] = spec.name
            for alias in spec.aliases:
                alias_map[alias] = spec.name
        object.__setattr__(self, "_field_map", field_map)
        object.__setattr__(self, "_alias_map", alias_map)

    @property
    def field_map(self) -> Dict[str, FieldSpec]:
        """Return mapping of canonical column name to FieldSpec."""
        return self._field_map

    @property
    def alias_map(self) -> Dict[str, str]:
        """Return exact normalized header/alias to canonical column name mapping."""
        return self._alias_map

    @property
    def required_fields(self) -> Tuple[FieldSpec, ...]:
        """Return required FieldSpec entries in declaration order."""
        return tuple(spec for spec in self.fields if spec.required)


# Topological parent-to-child load order matching relational FK dependencies.
ENTITY_ORDER: Tuple[str, ...] = (
    "warehouses",
    "suppliers",
    "materials",
    "products",
    "customers",
    "production_units",
    "supplier_materials",
    "bom",
    "inventory",
    "orders",
    "order_lines",
)

# ASSUMPTION: Order status enum values aligned with Order.status default "PENDING".
ORDER_STATUS_VALUES: Tuple[str, ...] = (
    "PENDING",
    "CONFIRMED",
    "IN_PROGRESS",
    "AT_RISK",
    "BREACHED",
    "FULFILLED",
    "CANCELLED",
)

# ASSUMPTION: Inventory item_type enum values driving material_id XOR product_id.
INVENTORY_ITEM_TYPES: Tuple[str, ...] = ("material", "product")

_RAW_SPECS: Tuple[EntitySpec, ...] = (
    EntitySpec(
        key="warehouses",
        sheet_name="Warehouses",
        csv_filename="warehouses.csv",
        depends_on=(),
        required_sheet=True,
        sheet_aliases=("warehouses", "warehouse"),
        fields=(
            FieldSpec("warehouse_id", FieldType.ID, required=True, aliases=("warehouse_code", "id")),
            FieldSpec("name", FieldType.STR, required=True),
            FieldSpec("location", FieldType.STR, required=False),
            FieldSpec("is_active", FieldType.BOOL, required=False),
        ),
    ),
    EntitySpec(
        key="suppliers",
        sheet_name="Suppliers",
        csv_filename="suppliers.csv",
        depends_on=(),
        required_sheet=True,
        sheet_aliases=("suppliers", "supplier"),
        fields=(
            FieldSpec("supplier_id", FieldType.ID, required=True, aliases=("supplier_code", "id")),
            FieldSpec("name", FieldType.STR, required=True),
            FieldSpec("label", FieldType.STR, required=False),
            FieldSpec("location", FieldType.STR, required=False),
            FieldSpec("note", FieldType.STR, required=False),
            FieldSpec("recovery_lead_time_hours", FieldType.FLOAT, required=False, min_value=0.0),
            FieldSpec("is_active", FieldType.BOOL, required=False),
        ),
    ),
    EntitySpec(
        key="materials",
        sheet_name="Materials",
        csv_filename="materials.csv",
        depends_on=(),
        required_sheet=True,
        sheet_aliases=("materials", "material", "parts", "part"),
        fields=(
            FieldSpec(
                "material_id",
                FieldType.ID,
                required=True,
                aliases=("part_id", "material_code", "id"),
            ),
            FieldSpec("name", FieldType.STR, required=True),
            FieldSpec("label", FieldType.STR, required=False),
            FieldSpec("unit", FieldType.STR, required=False),
            FieldSpec("stock_on_hand", FieldType.INT, required=False, aliases=("stock",), min_value=0),
            FieldSpec("daily_consumption", FieldType.INT, required=False, min_value=0),
            FieldSpec("days_of_supply", FieldType.FLOAT, required=False, min_value=0.0),
            FieldSpec("initial_stock_units", FieldType.FLOAT, required=False, min_value=0.0),
            FieldSpec("hourly_consumption_units", FieldType.FLOAT, required=False, min_value=0.0),
        ),
    ),
    EntitySpec(
        key="products",
        sheet_name="Products",
        csv_filename="products.csv",
        depends_on=(),
        required_sheet=True,
        sheet_aliases=("products", "product"),
        fields=(
            FieldSpec("product_id", FieldType.ID, required=True, aliases=("product_code", "id")),
            FieldSpec("name", FieldType.STR, required=True),
            FieldSpec("label", FieldType.STR, required=False),
            FieldSpec("parts_needed", FieldType.STR, required=False),
        ),
    ),
    EntitySpec(
        key="customers",
        sheet_name="Customers",
        csv_filename="customers.csv",
        depends_on=(),
        required_sheet=True,
        sheet_aliases=("customers", "customer"),
        fields=(
            FieldSpec("customer_id", FieldType.ID, required=True, aliases=("customer_code", "id")),
            FieldSpec("name", FieldType.STR, required=True),
        ),
    ),
    EntitySpec(
        key="production_units",
        sheet_name="Production_Units",
        csv_filename="production_units.csv",
        depends_on=(),
        required_sheet=True,
        sheet_aliases=("production_units", "production_unit", "productionunits"),
        fields=(
            FieldSpec(
                "production_unit_id",
                FieldType.ID,
                required=True,
                aliases=("unit_id", "unit_code", "id"),
            ),
            FieldSpec("name", FieldType.STR, required=True),
            FieldSpec("location", FieldType.STR, required=False),
            FieldSpec(
                "capacity_per_hour",
                FieldType.FLOAT,
                required=False,
                aliases=("capacity_units",),
                min_value=0.0,
            ),
            FieldSpec("is_active", FieldType.BOOL, required=False),
        ),
    ),
    # OPEN DECISION #1: Optional 11th sheet for many-to-many SUPPLIES edges.
    EntitySpec(
        key="supplier_materials",
        sheet_name="Supplier_Materials",
        csv_filename="supplier_materials.csv",
        depends_on=("suppliers", "materials"),
        required_sheet=False,
        sheet_aliases=("supplier_materials", "supplier_material", "suppliermaterials", "supplies"),
        fields=(
            FieldSpec(
                "supplier_id",
                FieldType.ID,
                required=True,
                aliases=("supplier_code", "from_supplier", "source"),
            ),
            FieldSpec(
                "material_id",
                FieldType.ID,
                required=True,
                aliases=("material_code", "part_id", "to_part", "target"),
            ),
            FieldSpec("lead_time_hours", FieldType.INT, required=False, min_value=0),
            FieldSpec("max_capacity_units_per_day", FieldType.INT, required=False, min_value=0),
            FieldSpec("unit_cost", FieldType.DECIMAL, required=False, min_value=0),
            FieldSpec("min_order_qty", FieldType.INT, required=False, min_value=0),
            FieldSpec("is_primary", FieldType.BOOL, required=False),
        ),
    ),
    EntitySpec(
        key="bom",
        sheet_name="BOM",
        csv_filename="bom.csv",
        depends_on=("products", "materials"),
        required_sheet=True,
        sheet_aliases=("bom", "used_in", "boms", "bom_items"),
        fields=(
            FieldSpec(
                "product_id",
                FieldType.ID,
                required=True,
                aliases=("product_code", "to_product", "target"),
            ),
            FieldSpec(
                "material_id",
                FieldType.ID,
                required=True,
                aliases=("material_code", "part_id", "from_part", "source"),
            ),
            FieldSpec(
                "required_quantity",
                FieldType.INT,
                required=True,
                aliases=("quantity_per_unit", "quantity_per_product", "quantity"),
                min_value=1,
            ),
            FieldSpec("version", FieldType.STR, required=False),
            FieldSpec("bom_id", FieldType.ID, required=False, aliases=("bom_code", "id")),
            FieldSpec("is_active", FieldType.BOOL, required=False),
        ),
    ),
    EntitySpec(
        key="inventory",
        sheet_name="Inventory",
        csv_filename="inventory.csv",
        depends_on=("warehouses", "materials", "products"),
        required_sheet=True,
        sheet_aliases=("inventory", "stock"),
        fields=(
            FieldSpec("warehouse_id", FieldType.ID, required=True, aliases=("warehouse_code",)),
            FieldSpec(
                "item_type",
                FieldType.ENUM,
                required=True,
                aliases=("type",),
                allowed_values=INVENTORY_ITEM_TYPES,
            ),
            FieldSpec(
                "item_id",
                FieldType.ID,
                required=True,
                aliases=("material_id", "part_id", "material_code", "product_code", "id"),
            ),
            FieldSpec(
                "quantity",
                FieldType.FLOAT,
                required=True,
                aliases=("physical_qty", "stock_on_hand", "initial_stock_units"),
                min_value=0.0,
            ),
            FieldSpec("reserved_qty", FieldType.FLOAT, required=False, min_value=0.0),
            FieldSpec("damaged_qty", FieldType.FLOAT, required=False, min_value=0.0),
            FieldSpec("inventory_id", FieldType.ID, required=False),
        ),
    ),
    EntitySpec(
        key="orders",
        sheet_name="Orders",
        csv_filename="orders.csv",
        depends_on=("customers",),
        required_sheet=True,
        sheet_aliases=("orders", "order"),
        fields=(
            FieldSpec("order_id", FieldType.ID, required=True, aliases=("order_code", "id")),
            # ASSUMPTION: Optional at parser header level for legacy single-sheet CSV compatibility;
            # required in relational DB schema (orders.customer_id NOT NULL).
            FieldSpec(
                "customer_id",
                FieldType.ID,
                required=False,
                aliases=("customer_code", "customer_name", "customer"),
            ),
            FieldSpec("label", FieldType.STR, required=False),
            FieldSpec("deadline_date", FieldType.DATE, required=False, aliases=("deadline",)),
            FieldSpec(
                "delivery_deadline_hours",
                FieldType.FLOAT,
                required=False,
                aliases=("deadline_hours",),
                min_value=0.0,
            ),
            FieldSpec("priority", FieldType.INT, required=False, min_value=1),
            FieldSpec(
                "status",
                FieldType.ENUM,
                required=False,
                allowed_values=ORDER_STATUS_VALUES,
            ),
            # Legacy single-line order fields retained for validator.py / test_sprint3_routes.py.
            FieldSpec("product_id", FieldType.ID, required=False),
            FieldSpec("quantity", FieldType.INT, required=False, min_value=1),
        ),
    ),
    EntitySpec(
        key="order_lines",
        sheet_name="Order_Lines",
        csv_filename="order_lines.csv",
        depends_on=("orders", "products"),
        required_sheet=True,
        sheet_aliases=("order_lines", "order_line", "orderlines"),
        fields=(
            FieldSpec(
                "order_line_id",
                FieldType.ID,
                required=True,
                aliases=("order_line_code", "id"),
            ),
            FieldSpec("order_id", FieldType.ID, required=True, aliases=("order_code",)),
            FieldSpec("product_id", FieldType.ID, required=True, aliases=("product_code",)),
            FieldSpec(
                "ordered_quantity",
                FieldType.INT,
                required=True,
                aliases=("quantity",),
                min_value=1,
            ),
            FieldSpec("line_number", FieldType.INT, required=False, min_value=1),
            FieldSpec("priority", FieldType.INT, required=False, min_value=1),
            FieldSpec("deadline_date", FieldType.DATE, required=False, aliases=("deadline",)),
            FieldSpec(
                "delivery_deadline_hours",
                FieldType.FLOAT,
                required=False,
                aliases=("deadline_hours",),
                min_value=0.0,
            ),
        ),
    ),
)

ENTITY_SPECS: Dict[str, EntitySpec] = {
    key: next(spec for spec in _RAW_SPECS if spec.key == key) for key in ENTITY_ORDER
}

REQUIRED_SHEETS: Tuple[str, ...] = tuple(
    spec.sheet_name for spec in ENTITY_SPECS.values() if spec.required_sheet
)

SHEET_ALIASES: Dict[str, str] = {}
for _spec in ENTITY_SPECS.values():
    SHEET_ALIASES[_spec.key] = _spec.key
    for _alias in _spec.sheet_aliases:
        SHEET_ALIASES[_alias] = _spec.key


def _clean_entity_token(raw: str) -> str:
    text = str(raw or "").strip()
    if "/" in text or "\\" in text:
        text = pathlib.Path(text).name
    lowered = text.lower()
    for ext in ALLOWED_EXTENSIONS:
        if lowered.endswith(ext):
            text = text[: -len(ext)]
            break
    cleaned = re.sub(r"[\s\-]+", "_", text.strip().lower())
    return re.sub(r"_+", "_", cleaned).strip("_")


def resolve_entity(sheet_or_file_name: str) -> Optional[str]:
    """Resolve a sheet name, filename, or legacy alias to a canonical entity key."""
    token = _clean_entity_token(sheet_or_file_name)
    if not token:
        return None
    return SHEET_ALIASES.get(token)


def get_spec(name: str) -> Optional[EntitySpec]:
    """Return the EntitySpec for a canonical key, sheet name, filename, or alias."""
    key = resolve_entity(name)
    return ENTITY_SPECS.get(key) if key is not None else None


def expected_headers(entity: str) -> List[str]:
    """Return canonical column names for the given entity."""
    spec = get_spec(entity)
    if spec is None:
        raise KeyError(f"Unknown import entity '{entity}'.")
    return [field_spec.name for field_spec in spec.fields]


def required_headers(entity: str) -> List[str]:
    """Return required canonical column names for the given entity."""
    spec = get_spec(entity)
    if spec is None:
        raise KeyError(f"Unknown import entity '{entity}'.")
    return [field_spec.name for field_spec in spec.required_fields]


__all__ = [
    "ALLOWED_EXTENSIONS",
    "ENTITY_ORDER",
    "ENTITY_SPECS",
    "EntitySpec",
    "FieldSpec",
    "FieldType",
    "IDENTIFIER_POLICY",
    "INVENTORY_ITEM_TYPES",
    "MAX_FILE_SIZE_BYTES",
    "ORDER_STATUS_VALUES",
    "REQUIRED_SHEETS",
    "SHEET_ALIASES",
    "expected_headers",
    "get_spec",
    "required_headers",
    "resolve_entity",
]
