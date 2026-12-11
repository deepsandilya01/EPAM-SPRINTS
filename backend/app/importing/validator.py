"""
Project: RE:Flow
Sprint: 3
File: backend/app/importing/validator.py

Primary Owner: Aadee
Role: Data Validation & NetworkX Graph Integration (IMP-05)

Purpose:
Validates normalized supply-chain import sheets across field, uniqueness,
relationship (foreign-key), cross-file, DAG acyclicity, and business-rule checks,
distinguishing blocking errors from non-blocking warnings.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

import networkx as nx

from backend.app.models.importing import (
    ImportEntitySummarySchema,
    ImportErrorSeverity,
    ImportPreviewSummary,
    ImportValidationError,
)

ENTITY_KEY_FIELDS: Dict[str, Tuple[str, ...]] = {
    "suppliers": ("supplier_code", "supplier_id", "id"),
    "parts": ("material_code", "part_id", "material_id", "id"),
    "products": ("product_code", "product_id", "id"),
    "bom": ("bom_code", "bom_id", "id"),
    "inventory": ("inventory_id", "material_code", "part_id", "material_id", "id"),
    "customers": ("customer_code", "customer_id", "id"),
    "orders": ("order_code", "order_id", "id"),
    "order_lines": ("order_line_code", "order_line_id", "id"),
    "warehouses": ("warehouse_code", "warehouse_id", "id"),
    "production_units": ("unit_code", "unit_id", "production_unit_id", "id"),
    "supplies": ("id",),
}

SHEET_NAME_ALIASES: Dict[str, str] = {
    "materials": "parts",
    "supplier_materials": "supplies",
    "boms": "bom",
    "bom_items": "bom",
    "used_in": "bom",
}


def _pick_field(row: Dict[str, Any], *candidates: str) -> Optional[str]:
    """Return the first non-empty string value among candidate column names."""
    for field_name in candidates:
        val = row.get(field_name)
        if val is not None and str(val).strip() != "":
            return str(val).strip()
    return None


def _normalize_sheet_aliases(
    parsed_sheets: Dict[str, List[Dict[str, Any]]],
) -> Dict[str, List[Dict[str, Any]]]:
    """Map PostgreSQL table names onto canonical validator entity keys cleanly."""
    normalized: Dict[str, List[Dict[str, Any]]] = {}
    for sheet_name, rows in parsed_sheets.items():
        canonical = SHEET_NAME_ALIASES.get(sheet_name.strip().lower(), sheet_name)
        normalized.setdefault(canonical, []).extend(rows)
    return normalized

NUMERIC_NON_NEGATIVE_FIELDS: Set[str] = {
    "recovery_lead_time_hours",
    "lead_time_hours",
    "stock_on_hand",
    "initial_stock_units",
    "daily_consumption",
    "hourly_consumption_units",
    "quantity",
    "quantity_per_unit",
    "delivery_deadline_hours",
    "unit_cost",
    "capacity_units",
    "max_capacity_units_per_day",
}

BusinessRuleHook = Callable[
    [Dict[str, List[Dict[str, Any]]], Dict[str, Dict[str, Dict[str, Any]]]],
    Tuple[List[ImportValidationError], List[ImportValidationError]],
]


def extract_record_key(entity_type: str, row: Dict[str, Any]) -> Optional[str]:
    """Extract the stable business identifier for a normalized import row."""
    canonical_entity = SHEET_NAME_ALIASES.get(entity_type.strip().lower(), entity_type)
    if canonical_entity == "bom":
        prod = _pick_field(row, "product_code", "product_id", "to_product")
        part = _pick_field(row, "material_code", "part_id", "material_id", "from_part")
        if prod and part:
            return f"{part}->{prod}"

    if canonical_entity == "order_lines":
        explicit_line_id = _pick_field(row, "order_line_code", "order_line_id", "id")
        if explicit_line_id:
            return explicit_line_id
        oid = _pick_field(row, "order_code", "order_id")
        prod = _pick_field(row, "product_code", "product_id")
        if oid and prod:
            return f"{oid}:{prod}"

    if canonical_entity == "supplies":
        sup = _pick_field(row, "supplier_code", "supplier_id", "from_supplier", "source")
        part = _pick_field(row, "material_code", "part_id", "material_id", "to_part", "target")
        if sup and part:
            return f"{sup}->{part}"

    return _pick_field(row, *ENTITY_KEY_FIELDS.get(canonical_entity, ("id",)))


def _row_number(row: Dict[str, Any]) -> Optional[int]:
    raw = row.get("__row_number__")
    if raw is None:
        return None
    try:
        return int(raw)
    except (ValueError, TypeError):
        return None


def _validate_single_sheet(
    entity_type: str,
    rows: List[Dict[str, Any]],
    errors: List[ImportValidationError],
    warnings: List[ImportValidationError],
) -> Set[str]:
    """Run field, uniqueness, and per-row business warning checks on one sheet."""
    seen_keys: Set[str] = set()

    for row in rows:
        row_num = _row_number(row)
        key = extract_record_key(entity_type, row)

        if not key:
            errors.append(
                ImportValidationError(
                    row_number=row_num,
                    sheet_name=entity_type,
                    entity_type=entity_type,
                    field=ENTITY_KEY_FIELDS.get(entity_type, ("id",))[0],
                    code="MISSING_PRIMARY_ID",
                    category="field",
                    severity=ImportErrorSeverity.BLOCKING,
                    message=f"Row {row_num or '?'} in '{entity_type}' is missing a primary business identifier.",
                )
            )
            continue

        if key in seen_keys:
            errors.append(
                ImportValidationError(
                    row_number=row_num,
                    sheet_name=entity_type,
                    entity_type=entity_type,
                    entity_id=key,
                    code="DUPLICATE_ID",
                    category="uniqueness",
                    severity=ImportErrorSeverity.BLOCKING,
                    message=f"Duplicate identifier '{key}' found in '{entity_type}' at row {row_num or '?'}.",
                )
            )
        else:
            seen_keys.add(key)

        for field_name in NUMERIC_NON_NEGATIVE_FIELDS:
            if field_name in row and row[field_name] is not None and row[field_name] != "":
                try:
                    num = float(str(row[field_name]).strip())
                except (ValueError, TypeError):
                    errors.append(
                        ImportValidationError(
                            row_number=row_num,
                            sheet_name=entity_type,
                            entity_type=entity_type,
                            field=field_name,
                            entity_id=key,
                            code="INVALID_NUMBER",
                            category="field",
                            severity=ImportErrorSeverity.BLOCKING,
                            message=f"Field '{field_name}' must be numeric on row {row_num or '?'}.",
                        )
                    )
                    continue

                if num < 0:
                    errors.append(
                        ImportValidationError(
                            row_number=row_num,
                            sheet_name=entity_type,
                            entity_type=entity_type,
                            field=field_name,
                            entity_id=key,
                            code="NEGATIVE_VALUE",
                            category="field",
                            severity=ImportErrorSeverity.BLOCKING,
                            message=f"Field '{field_name}' cannot be negative ({num}) on row {row_num or '?'}.",
                        )
                    )

        # Non-blocking operational warning when a part/inventory item starts at 0 stock
        if entity_type in ("parts", "inventory"):
            stock = row.get("stock_on_hand")
            if stock is None:
                stock = row.get("initial_stock_units")
            if stock is not None and stock != "":
                try:
                    if float(str(stock).strip()) == 0.0:
                        warnings.append(
                            ImportValidationError(
                                row_number=row_num,
                                sheet_name=entity_type,
                                entity_type=entity_type,
                                field="stock_on_hand",
                                entity_id=key,
                                code="ZERO_STOCK_WARNING",
                                category="business_rule",
                                severity=ImportErrorSeverity.WARNING,
                                message=f"Entity '{key}' in '{entity_type}' has 0 stock on hand at row {row_num or '?'}.",
                            )
                        )
                except (ValueError, TypeError):
                    pass

    return seen_keys


def _validate_relationships(
    parsed_sheets: Dict[str, List[Dict[str, Any]]],
    incoming_ids: Dict[str, Set[str]],
    committed: Dict[str, Dict[str, Dict[str, Any]]],
    errors: List[ImportValidationError],
) -> None:
    """Validate foreign keys and cross-sheet references across entities."""
    known_suppliers = incoming_ids.get("suppliers", set()) | set(committed.get("suppliers", {}).keys())
    known_parts = incoming_ids.get("parts", set()) | set(committed.get("parts", {}).keys())
    known_products = incoming_ids.get("products", set()) | set(committed.get("products", {}).keys())
    known_orders = incoming_ids.get("orders", set()) | set(committed.get("orders", {}).keys())
    known_customers = incoming_ids.get("customers", set()) | set(committed.get("customers", {}).keys())
    known_warehouses = incoming_ids.get("warehouses", set()) | set(committed.get("warehouses", {}).keys())

    if "orders" in parsed_sheets and known_products:
        for row in parsed_sheets["orders"]:
            row_num = _row_number(row)
            prod_id = _pick_field(row, "product_code", "product_id")
            if prod_id and prod_id not in known_products:
                errors.append(
                    ImportValidationError(
                        row_number=row_num,
                        sheet_name="orders",
                        entity_type="orders",
                        field="product_id",
                        entity_id=extract_record_key("orders", row),
                        code="FOREIGN_KEY_VIOLATION",
                        category="relationship",
                        severity=ImportErrorSeverity.BLOCKING,
                        message=f"Order references unknown product '{prod_id}' at row {row_num or '?'}.",
                    )
                )
            cust_id = _pick_field(row, "customer_code", "customer_id")
            if cust_id and known_customers and cust_id not in known_customers:
                errors.append(
                    ImportValidationError(
                        row_number=row_num,
                        sheet_name="orders",
                        entity_type="orders",
                        field="customer_id",
                        entity_id=extract_record_key("orders", row),
                        code="FOREIGN_KEY_VIOLATION",
                        category="cross_file",
                        severity=ImportErrorSeverity.BLOCKING,
                        message=f"Order references unknown customer '{cust_id}' at row {row_num or '?'}.",
                    )
                )

    if "order_lines" in parsed_sheets:
        for row in parsed_sheets["order_lines"]:
            row_num = _row_number(row)
            oid = _pick_field(row, "order_code", "order_id")
            pid = _pick_field(row, "product_code", "product_id")
            if oid and known_orders and oid not in known_orders:
                errors.append(
                    ImportValidationError(
                        row_number=row_num,
                        sheet_name="order_lines",
                        entity_type="order_lines",
                        field="order_id",
                        entity_id=extract_record_key("order_lines", row),
                        code="FOREIGN_KEY_VIOLATION",
                        category="cross_file",
                        severity=ImportErrorSeverity.BLOCKING,
                        message=f"Order line references unknown order '{oid}' at row {row_num or '?'}.",
                    )
                )
            if pid and known_products and pid not in known_products:
                errors.append(
                    ImportValidationError(
                        row_number=row_num,
                        sheet_name="order_lines",
                        entity_type="order_lines",
                        field="product_id",
                        entity_id=extract_record_key("order_lines", row),
                        code="FOREIGN_KEY_VIOLATION",
                        category="cross_file",
                        severity=ImportErrorSeverity.BLOCKING,
                        message=f"Order line references unknown product '{pid}' at row {row_num or '?'}.",
                    )
                )

    if "bom" in parsed_sheets:
        for row in parsed_sheets["bom"]:
            row_num = _row_number(row)
            prod_id = _pick_field(row, "product_code", "product_id", "to_product")
            part_id = _pick_field(row, "material_code", "part_id", "material_id", "from_part")
            if prod_id and known_products and prod_id not in known_products:
                errors.append(
                    ImportValidationError(
                        row_number=row_num,
                        sheet_name="bom",
                        entity_type="bom",
                        field="product_id",
                        code="FOREIGN_KEY_VIOLATION",
                        category="cross_file",
                        severity=ImportErrorSeverity.BLOCKING,
                        message=f"BOM row {row_num or '?'} references unknown product '{prod_id}'.",
                    )
                )
            if part_id and known_parts and part_id not in known_parts:
                errors.append(
                    ImportValidationError(
                        row_number=row_num,
                        sheet_name="bom",
                        entity_type="bom",
                        field="part_id",
                        code="FOREIGN_KEY_VIOLATION",
                        category="cross_file",
                        severity=ImportErrorSeverity.BLOCKING,
                        message=f"BOM row {row_num or '?'} references unknown part '{part_id}'.",
                    )
                )

    if "supplies" in parsed_sheets:
        for row in parsed_sheets["supplies"]:
            row_num = _row_number(row)
            sup_id = _pick_field(row, "supplier_code", "supplier_id", "from_supplier", "source")
            part_id = _pick_field(row, "material_code", "part_id", "material_id", "to_part", "target")
            if sup_id and known_suppliers and sup_id not in known_suppliers:
                errors.append(
                    ImportValidationError(
                        row_number=row_num,
                        sheet_name="supplies",
                        entity_type="supplies",
                        field="supplier_id",
                        code="FOREIGN_KEY_VIOLATION",
                        category="cross_file",
                        severity=ImportErrorSeverity.BLOCKING,
                        message=f"Supplies row {row_num or '?'} references unknown supplier '{sup_id}'.",
                    )
                )
            if part_id and known_parts and part_id not in known_parts:
                errors.append(
                    ImportValidationError(
                        row_number=row_num,
                        sheet_name="supplies",
                        entity_type="supplies",
                        field="part_id",
                        code="FOREIGN_KEY_VIOLATION",
                        category="cross_file",
                        severity=ImportErrorSeverity.BLOCKING,
                        message=f"Supplies row {row_num or '?'} references unknown part '{part_id}'.",
                    )
                )

    if "inventory" in parsed_sheets:
        for row in parsed_sheets["inventory"]:
            row_num = _row_number(row)
            part_id = _pick_field(row, "material_code", "part_id", "material_id")
            prod_id = _pick_field(row, "product_code", "product_id")
            wh_id = _pick_field(row, "warehouse_code", "warehouse_id")
            if part_id and known_parts and part_id not in known_parts:
                errors.append(
                    ImportValidationError(
                        row_number=row_num,
                        sheet_name="inventory",
                        entity_type="inventory",
                        field="part_id",
                        code="FOREIGN_KEY_VIOLATION",
                        category="cross_file",
                        severity=ImportErrorSeverity.BLOCKING,
                        message=f"Inventory row {row_num or '?'} references unknown part '{part_id}'.",
                    )
                )
            if prod_id and known_products and prod_id not in known_products:
                errors.append(
                    ImportValidationError(
                        row_number=row_num,
                        sheet_name="inventory",
                        entity_type="inventory",
                        field="product_id",
                        code="FOREIGN_KEY_VIOLATION",
                        category="cross_file",
                        severity=ImportErrorSeverity.BLOCKING,
                        message=f"Inventory row {row_num or '?'} references unknown product '{prod_id}'.",
                    )
                )
            if wh_id and known_warehouses and wh_id not in known_warehouses:
                errors.append(
                    ImportValidationError(
                        row_number=row_num,
                        sheet_name="inventory",
                        entity_type="inventory",
                        field="warehouse_id",
                        code="FOREIGN_KEY_VIOLATION",
                        category="cross_file",
                        severity=ImportErrorSeverity.BLOCKING,
                        message=f"Inventory row {row_num or '?'} references unknown warehouse '{wh_id}'.",
                    )
                )


def _validate_dag_acyclicity(
    parsed_sheets: Dict[str, List[Dict[str, Any]]],
    errors: List[ImportValidationError],
) -> None:
    """Reject self-loops and circular dependencies within incoming supply-chain edges."""
    edge_pairs: List[Tuple[str, str, str, Optional[int]]] = []

    for row in parsed_sheets.get("supplies", []):
        src = _pick_field(row, "supplier_code", "supplier_id", "from_supplier", "source")
        tgt = _pick_field(row, "material_code", "part_id", "material_id", "to_part", "target")
        if src and tgt:
            edge_pairs.append((src, tgt, "supplies", _row_number(row)))

    for row in parsed_sheets.get("bom", []):
        src = _pick_field(row, "material_code", "part_id", "material_id", "from_part")
        tgt = _pick_field(row, "product_code", "product_id", "to_product")
        if src and tgt:
            edge_pairs.append((src, tgt, "bom", _row_number(row)))

    for row in parsed_sheets.get("orders", []):
        src = _pick_field(row, "product_code", "product_id")
        tgt = _pick_field(row, "order_code", "order_id", "id")
        if src and tgt:
            edge_pairs.append((src, tgt, "orders", _row_number(row)))

    if not edge_pairs:
        return

    g = nx.DiGraph()
    for src, tgt, sheet, row_num in edge_pairs:
        if src == tgt:
            errors.append(
                ImportValidationError(
                    row_number=row_num,
                    sheet_name=sheet,
                    entity_type=sheet,
                    code="SELF_LOOP_DETECTED",
                    category="cross_file",
                    severity=ImportErrorSeverity.BLOCKING,
                    message=f"Self-loop detected on '{src}' in '{sheet}' at row {row_num or '?'}.",
                )
            )
            return
        g.add_edge(src, tgt)

    if not nx.is_directed_acyclic_graph(g):
        errors.append(
            ImportValidationError(
                row_number=None,
                sheet_name="cross_file",
                entity_type="cross_file",
                code="CYCLE_DETECTED",
                category="cross_file",
                severity=ImportErrorSeverity.BLOCKING,
                message="Circular dependency detected across imported supply-chain relationships.",
            )
        )


def validate_import_sheets(
    parsed_sheets: Dict[str, List[Dict[str, Any]]],
    *,
    committed_store: Optional[Dict[str, Dict[str, Dict[str, Any]]]] = None,
    business_rule_hooks: Optional[Iterable[BusinessRuleHook]] = None,
) -> Tuple[List[ImportValidationError], List[ImportValidationError]]:
    """
    Validate normalized import sheets and return ``(blocking_errors, warnings)``.

    Compatible with ``ImportService._try_delegated_validator`` in ``import_service.py``.
    """
    errors: List[ImportValidationError] = []
    warnings: List[ImportValidationError] = []
    committed = committed_store or {}
    normalized_sheets = _normalize_sheet_aliases(parsed_sheets)

    incoming_ids: Dict[str, Set[str]] = {}
    for entity_type, rows in normalized_sheets.items():
        incoming_ids[entity_type] = _validate_single_sheet(
            entity_type=entity_type,
            rows=rows,
            errors=errors,
            warnings=warnings,
        )

    _validate_relationships(
        parsed_sheets=normalized_sheets,
        incoming_ids=incoming_ids,
        committed=committed,
        errors=errors,
    )
    _validate_dag_acyclicity(parsed_sheets=normalized_sheets, errors=errors)

    if business_rule_hooks:
        for hook in business_rule_hooks:
            hook_errors, hook_warnings = hook(normalized_sheets, committed)
            errors.extend(hook_errors)
            warnings.extend(hook_warnings)

    return errors, warnings


def build_preview_summary(
    parsed_sheets: Dict[str, List[Dict[str, Any]]],
    errors: List[ImportValidationError],
    warnings: List[ImportValidationError],
    *,
    committed_store: Optional[Dict[str, Dict[str, Dict[str, Any]]]] = None,
    import_id: str = "",
    filename: str = "",
    strict_warnings: bool = False,
) -> ImportPreviewSummary:
    """Build a structured preview summary with per-entity insert/update/replace counts."""
    committed = committed_store or {}
    normalized_sheets = _normalize_sheet_aliases(parsed_sheets)
    summaries: List[ImportEntitySummarySchema] = []
    total_rows = 0

    for entity_type, rows in normalized_sheets.items():
        total_rows += len(rows)
        existing = committed.get(entity_type, {})
        inserts = 0
        updates = 0

        for row in rows:
            key = extract_record_key(entity_type, row)
            if key and key in existing:
                updates += 1
            elif key:
                inserts += 1

        blocking = sum(1 for err in errors if err.entity_type == entity_type)
        warn_count = sum(1 for warn in warnings if warn.entity_type == entity_type)
        summaries.append(
            ImportEntitySummarySchema(
                entity_type=entity_type,
                sheet_name=entity_type,
                incoming_rows=len(rows),
                valid_rows=max(0, len(rows) - blocking),
                inserts=inserts,
                updates=updates,
                deletes_on_replace=len(existing),
                blocking_errors=blocking,
                warnings=warn_count,
            )
        )

    can_execute = len(errors) == 0 and (not strict_warnings or len(warnings) == 0)
    return ImportPreviewSummary(
        import_id=import_id,
        filename=filename,
        can_execute=can_execute,
        total_incoming_rows=total_rows,
        valid_rows=max(0, total_rows - len(errors)),
        blocking_error_count=len(errors),
        warning_count=len(warnings),
        entities=summaries,
        errors=errors,
        warnings=warnings,
    )


__all__ = [
    "ENTITY_KEY_FIELDS",
    "NUMERIC_NON_NEGATIVE_FIELDS",
    "build_preview_summary",
    "extract_record_key",
    "validate_import_sheets",
]
