"""
Project: RE:Flow
Sprint: 3
File: backend/app/importing/adapters.py

Primary Owner: Divyanshu Jain
Role: CSV/XLSX Parsing & Normalization (IMP-02, IMP-03, IMP-04)

Purpose:
Pure, additive adapters translating ParseResult into downstream team contracts:
  - ``to_validator_sheets``: Aadee's ``validate_import_sheets`` vocabulary
  - ``to_persistence_payload``: Soumya's ``ImportDatasetPayload`` structure
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, List, Tuple

from backend.app.domain.importing.templates import ENTITY_ORDER

if TYPE_CHECKING:
    from backend.app.domain.importing.structured_parser import ParseResult

_VALIDATOR_ENTITY_MAP: Dict[str, str] = {
    "materials": "parts",
    "supplier_materials": "supplies",
}


def validator_entity_key(canonical_entity: str) -> str:
    """Map canonical parser entity key to Aadee's validator entity key."""
    return _VALIDATOR_ENTITY_MAP.get(canonical_entity, canonical_entity)


def _adapt_row_for_validator(entity: str, row: Dict[str, Any]) -> Dict[str, Any]:
    adapted = dict(row)

    if entity == "materials":
        mat_id = adapted.get("material_id")
        if mat_id is not None:
            adapted.setdefault("part_id", mat_id)
        return adapted

    if entity == "production_units":
        unit_id = adapted.get("production_unit_id")
        if unit_id is not None:
            adapted.setdefault("unit_id", unit_id)
        return adapted

    if entity == "supplier_materials":
        sup_id = adapted.get("supplier_id")
        mat_id = adapted.get("material_id")
        if sup_id is not None:
            adapted.setdefault("from_supplier", sup_id)
        if mat_id is not None:
            adapted.setdefault("part_id", mat_id)
            adapted.setdefault("to_part", mat_id)
        return adapted

    if entity == "bom":
        prod_id = adapted.get("product_id")
        mat_id = adapted.get("material_id")
        req_qty = adapted.get("required_quantity")
        if prod_id is not None:
            adapted.setdefault("to_product", prod_id)
        if mat_id is not None:
            adapted.setdefault("part_id", mat_id)
            adapted.setdefault("from_part", mat_id)
        if req_qty is not None:
            adapted.setdefault("quantity_per_unit", req_qty)
        return adapted

    if entity == "inventory":
        wh_id = adapted.get("warehouse_id")
        item_type = adapted.get("item_type")
        item_id = adapted.get("item_id")
        qty = adapted.get("quantity")
        if not adapted.get("inventory_id") and wh_id and item_type and item_id:
            adapted["inventory_id"] = f"{wh_id}:{item_type}:{item_id}"
        # Keep part_id populated only for material rows so validator.py checks
        # known_parts without falsely rejecting product inventory rows.
        if item_type == "material" and item_id is not None:
            adapted.setdefault("part_id", item_id)
            adapted.setdefault("material_id", item_id)
        elif item_type == "product" and item_id is not None:
            adapted.setdefault("product_id", item_id)
        if qty is not None:
            adapted.setdefault("stock_on_hand", qty)
        return adapted

    if entity == "order_lines":
        ordered_qty = adapted.get("ordered_quantity")
        if ordered_qty is not None:
            adapted.setdefault("quantity", ordered_qty)
        return adapted

    return adapted


def to_validator_sheets(result: ParseResult) -> Dict[str, List[Dict[str, Any]]]:
    """Convert ParseResult records into Aadee's ``validate_import_sheets`` dictionary."""
    sheets: Dict[str, List[Dict[str, Any]]] = {}
    for entity in ENTITY_ORDER:
        rows = result.records.get(entity)
        if rows is None:
            continue
        target_key = validator_entity_key(entity)
        sheets[target_key] = [_adapt_row_for_validator(entity, row) for row in rows]
    return sheets


def to_validator_bundle(
    result: ParseResult,
) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, List[str]], Dict[str, str]]:
    """Convert ParseResult into the 3-tuple expected by ``ImportService._parse_payload``."""
    parsed_sheets = to_validator_sheets(result)
    sheet_headers: Dict[str, List[str]] = {}
    display_names: Dict[str, str] = {}

    for entity in ENTITY_ORDER:
        if entity not in result.entities:
            continue
        parsed_entity = result.entities[entity]
        target_key = validator_entity_key(entity)
        # Translate canonical headers to validator-compatible header names where needed.
        if entity == "materials":
            headers = [
                "part_id" if h == "material_id" else h for h in parsed_entity.headers
            ]
        elif entity == "production_units":
            headers = [
                "unit_id" if h == "production_unit_id" else h for h in parsed_entity.headers
            ]
        else:
            headers = list(parsed_entity.headers)
        sheet_headers[target_key] = headers
        display_names[target_key] = parsed_entity.sheet_name

    return parsed_sheets, sheet_headers, display_names


def to_persistence_payload(result: ParseResult) -> Dict[str, List[Dict[str, Any]]]:
    """Convert ParseResult into a dict matching Soumya's ``ImportDatasetPayload``."""
    payload: Dict[str, List[Dict[str, Any]]] = {
        "suppliers": [],
        "materials": [],
        "supplier_materials": [],
        "products": [],
        "boms": [],
        "bom_items": [],
        "warehouses": [],
        "inventory": [],
        "customers": [],
        "orders": [],
        "order_lines": [],
        "production_units": [],
    }

    for row in result.records.get("suppliers", []):
        name = row.get("name")
        payload["suppliers"].append(
            {
                "supplier_code": row["supplier_id"],
                "name": name,
                "label": row.get("label") or name,
                "location": row.get("location") or "",
                "note": row.get("note"),
                "recovery_lead_time_hours": row.get("recovery_lead_time_hours"),
                "is_active": True if row.get("is_active") is None else row["is_active"],
            }
        )

    for row in result.records.get("materials", []):
        name = row.get("name")
        stock = 0 if row.get("stock_on_hand") is None else row["stock_on_hand"]
        daily = 0 if row.get("daily_consumption") is None else row["daily_consumption"]
        payload["materials"].append(
            {
                "material_code": row["material_id"],
                "name": name,
                "label": row.get("label") or name,
                "unit": row.get("unit"),
                "stock_on_hand": stock,
                "daily_consumption": daily,
                "days_of_supply": 0.0 if row.get("days_of_supply") is None else row["days_of_supply"],
                "initial_stock_units": (
                    float(stock)
                    if row.get("initial_stock_units") is None
                    else row["initial_stock_units"]
                ),
                "hourly_consumption_units": (
                    round(daily / 24.0, 4)
                    if row.get("hourly_consumption_units") is None
                    else row["hourly_consumption_units"]
                ),
            }
        )

    for row in result.records.get("supplier_materials", []):
        payload["supplier_materials"].append(
            {
                "supplier_code": row["supplier_id"],
                "material_code": row["material_id"],
                "lead_time_hours": row.get("lead_time_hours"),
                "max_capacity_units_per_day": row.get("max_capacity_units_per_day"),
                "unit_cost": row.get("unit_cost"),
                "min_order_qty": row.get("min_order_qty"),
                "is_primary": True if row.get("is_primary") is None else row["is_primary"],
            }
        )

    for row in result.records.get("products", []):
        name = row.get("name")
        payload["products"].append(
            {
                "product_code": row["product_id"],
                "name": name,
                "label": row.get("label") or name,
                "parts_needed": row.get("parts_needed"),
            }
        )

    # Split flat BOM rows into deduplicated BOM headers and BOMItem lines.
    seen_boms: Dict[Tuple[str, str], str] = {}
    for row in result.records.get("bom", []):
        product_code = row["product_id"]
        version = row.get("version") or "v1"
        bom_key = (product_code, version)
        if bom_key not in seen_boms:
            bom_code = row.get("bom_id") or f"BOM-{product_code}-{version.upper()}"
            seen_boms[bom_key] = bom_code
            payload["boms"].append(
                {
                    "bom_code": bom_code,
                    "product_code": product_code,
                    "version": version,
                    "is_active": True if row.get("is_active") is None else row["is_active"],
                }
            )
        bom_code = seen_boms[bom_key]
        payload["bom_items"].append(
            {
                "bom_code": bom_code,
                "material_code": row["material_id"],
                "quantity_per_unit": row["required_quantity"],
            }
        )

    for row in result.records.get("warehouses", []):
        payload["warehouses"].append(
            {
                "warehouse_code": row["warehouse_id"],
                "name": row["name"],
                "location": row.get("location"),
                "is_active": True if row.get("is_active") is None else row["is_active"],
            }
        )

    for row in result.records.get("inventory", []):
        item_type = row["item_type"]
        item_id = row["item_id"]
        payload["inventory"].append(
            {
                "warehouse_code": row["warehouse_id"],
                "material_code": item_id if item_type == "material" else None,
                "product_code": item_id if item_type == "product" else None,
                "physical_qty": row["quantity"],
                "reserved_qty": 0.0 if row.get("reserved_qty") is None else row["reserved_qty"],
                "damaged_qty": 0.0 if row.get("damaged_qty") is None else row["damaged_qty"],
            }
        )

    for row in result.records.get("customers", []):
        payload["customers"].append(
            {
                "customer_code": row["customer_id"],
                "name": row["name"],
            }
        )

    for row in result.records.get("orders", []):
        order_code = row["order_id"]
        payload["orders"].append(
            {
                "order_code": order_code,
                "customer_code": row.get("customer_id"),
                "label": row.get("label") or order_code,
                "deadline_date": row.get("deadline_date"),
                "delivery_deadline_hours": row.get("delivery_deadline_hours"),
                "priority": row.get("priority"),
                "status": row.get("status") or "PENDING",
            }
        )

    line_counters: Dict[str, int] = {}
    for row in result.records.get("order_lines", []):
        order_code = row["order_id"]
        line_num = row.get("line_number")
        if line_num is None:
            line_counters[order_code] = line_counters.get(order_code, 0) + 1
            line_num = line_counters[order_code]
        else:
            line_counters[order_code] = max(line_counters.get(order_code, 0), int(line_num))
        payload["order_lines"].append(
            {
                "order_line_code": row["order_line_id"],
                "order_code": order_code,
                "product_code": row["product_id"],
                "line_number": line_num,
                "quantity": row["ordered_quantity"],
                "priority": row.get("priority"),
                "deadline_date": row.get("deadline_date"),
                "delivery_deadline_hours": row.get("delivery_deadline_hours"),
            }
        )

    for row in result.records.get("production_units", []):
        payload["production_units"].append(
            {
                "unit_code": row["production_unit_id"],
                "name": row["name"],
                "location": row.get("location"),
                "capacity_per_hour": row.get("capacity_per_hour"),
                "is_active": True if row.get("is_active") is None else row["is_active"],
            }
        )

    return payload


__all__ = [
    "to_persistence_payload",
    "to_validator_bundle",
    "to_validator_sheets",
    "validator_entity_key",
]
