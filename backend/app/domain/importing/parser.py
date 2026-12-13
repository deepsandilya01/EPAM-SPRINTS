"""CSV and XLSX template parsing, entity inference, and header/cell normalization."""

from __future__ import annotations

import csv
import importlib
import io
from typing import Any, Dict, List, Optional, Tuple

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB

# Canonical entity mapping supporting both Sprint 1-2 dataset keys and Sprint 3 XLSX sheets
SHEET_ALIASES: Dict[str, str] = {
    "suppliers": "suppliers",
    "supplier": "suppliers",
    "parts": "parts",
    "part": "parts",
    "materials": "parts",
    "material": "parts",
    "products": "products",
    "product": "products",
    "bom": "bom",
    "boms": "bom",
    "bom_items": "bom",
    "bom_item": "bom",
    "used_in": "bom",
    "inventory": "inventory",
    "stock": "inventory",
    "customers": "customers",
    "customer": "customers",
    "orders": "orders",
    "order": "orders",
    "order_lines": "order_lines",
    "orderlines": "order_lines",
    "warehouses": "warehouses",
    "warehouse": "warehouses",
    "production_units": "production_units",
    "productionunits": "production_units",
    "supplies": "supplies",
    "supplier_materials": "supplies",
    "supplier_material": "supplies",
}

REQUIRED_COLUMNS: Dict[str, Tuple[str, ...]] = {
    "suppliers": ("supplier_code|supplier_id|id", "name"),
    "parts": ("material_code|part_id|material_id|id", "name"),
    "products": ("product_code|product_id|id", "name"),
    "bom": ("product_code|product_id|to_product", "material_code|part_id|material_id|from_part"),
    "inventory": ("material_code|part_id|material_id|product_code|product_id|id",),
    "customers": ("customer_code|customer_id|id", "name"),
    "orders": ("order_code|order_id|id", "product_code|product_id"),
    "order_lines": ("order_code|order_id", "product_code|product_id"),
    "warehouses": ("warehouse_code|warehouse_id|id", "name"),
    "production_units": ("unit_code|unit_id|production_unit_id|id", "name"),
    "supplies": (
        "supplier_code|supplier_id|from_supplier|source",
        "material_code|part_id|material_id|to_part|target",
    ),
}

NUMERIC_NON_NEGATIVE_FIELDS = {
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


def normalize_cell(val: Any) -> Any:
    if isinstance(val, str):
        stripped = val.strip()
        return stripped if stripped != "" else None
    return val


def normalize_header(header: Any) -> str:
    return str(header or "").strip().lower().replace(" ", "_")


def to_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    if isinstance(val, (int, float)):
        return float(val)
    return float(str(val).strip())


def canonicalize_sheet_name(raw_name: str) -> Optional[str]:
    cleaned = str(raw_name or "").strip().lower().replace(" ", "_").replace("-", "_")
    return SHEET_ALIASES.get(cleaned)


def infer_entity_from_csv(filename: str, headers: List[str]) -> Optional[str]:
    stem = filename.rsplit(".", 1)[0].lower()
    for token in stem.replace("-", "_").split("_"):
        mapped = canonicalize_sheet_name(token)
        if mapped:
            return mapped

    header_set = set(headers)
    has_order = bool({"order_code", "order_id"} & header_set)
    has_product = bool({"product_code", "product_id", "to_product"} & header_set)
    has_part = bool({"material_code", "part_id", "material_id", "from_part", "to_part"} & header_set)
    has_supplier = bool({"supplier_code", "supplier_id", "from_supplier"} & header_set)

    if {"order_line_code", "order_line_id"} & header_set:
        return "order_lines"
    if has_order and has_product and "quantity" in header_set:
        return (
            "orders"
            if {
                "customer",
                "customer_code",
                "customer_id",
                "deadline",
                "deadline_date",
                "delivery_deadline_hours",
            }
            & header_set
            else "order_lines"
        )
    if has_part and has_product:
        return "bom"
    if has_supplier and has_part:
        return "supplies"
    if {"supplier_code", "supplier_id"} & header_set:
        return "suppliers"
    if {"material_code", "part_id", "material_id"} & header_set:
        return "parts"
    if {"product_code", "product_id"} & header_set:
        return "products"
    if {"customer_code", "customer_id"} & header_set:
        return "customers"
    if {"warehouse_code", "warehouse_id"} & header_set:
        return "warehouses"
    if {"unit_code", "unit_id", "production_unit_id"} & header_set:
        return "production_units"
    return None


def parse_csv_bytes(
    *,
    filename: str,
    raw_bytes: bytes,
    entity_type: Optional[str] = None,
) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, List[str]], Dict[str, str]]:
    try:
        decoded = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"CSV file must be UTF-8 encoded: {exc}") from exc

    try:
        reader = csv.reader(io.StringIO(decoded))
        raw_rows = list(reader)
    except csv.Error as exc:
        raise ValueError(f"Malformed or oversized CSV file: {exc}") from exc
    if not raw_rows:
        raise ValueError("CSV file contains no header row.")

    headers = [normalize_header(h) for h in raw_rows[0]]
    if not any(headers):
        raise ValueError("CSV header row is empty.")

    resolved_entity = (
        canonicalize_sheet_name(entity_type)
        if entity_type
        else infer_entity_from_csv(filename, headers)
    )
    if not resolved_entity:
        raise ValueError(
            "Could not determine entity type from CSV filename or headers. "
            "Specify entity_type (e.g. 'suppliers', 'parts', 'orders') or use an official template header."
        )

    rows: List[Dict[str, Any]] = []
    for idx, values in enumerate(raw_rows[1:], start=2):
        if not any(str(v).strip() for v in values):
            continue
        row_dict: Dict[str, Any] = {"__row_number__": idx}
        for col_idx, col_name in enumerate(headers):
            if col_name:
                val = values[col_idx] if col_idx < len(values) else None
                row_dict[col_name] = normalize_cell(val)
        rows.append(row_dict)

    return (
        {resolved_entity: rows},
        {resolved_entity: [h for h in headers if h]},
        {resolved_entity: filename},
    )


def parse_xlsx_bytes(
    *,
    raw_bytes: bytes,
    entity_type: Optional[str] = None,
) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, List[str]], Dict[str, str]]:
    try:
        openpyxl = importlib.import_module("openpyxl")
    except ImportError as exc:
        raise ValueError("openpyxl is required to parse .xlsx workbooks.") from exc

    try:
        wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True, read_only=True)
    except Exception as exc:
        raise ValueError(f"Corrupt or unreadable .xlsx workbook: {exc}") from exc

    parsed: Dict[str, List[Dict[str, Any]]] = {}
    headers_by_sheet: Dict[str, List[str]] = {}
    display_names: Dict[str, str] = {}

    try:
        for sheet_name in wb.sheetnames:
            canonical = canonicalize_sheet_name(sheet_name)
            if canonical is None:
                if len(wb.sheetnames) == 1 and entity_type:
                    canonical = canonicalize_sheet_name(entity_type)
                if canonical is None:
                    continue

            ws = wb[sheet_name]
            rows_iter = ws.iter_rows(values_only=True)
            header_row = next(rows_iter, None)
            if not header_row:
                continue

            headers = [normalize_header(h) for h in header_row]
            if not any(headers):
                continue

            sheet_rows: List[Dict[str, Any]] = []
            for idx, values in enumerate(rows_iter, start=2):
                if not any(v is not None and str(v).strip() != "" for v in values):
                    continue
                row_dict: Dict[str, Any] = {"__row_number__": idx}
                for col_idx, col_name in enumerate(headers):
                    if col_name:
                        val = values[col_idx] if col_idx < len(values) else None
                        row_dict[col_name] = normalize_cell(val)
                sheet_rows.append(row_dict)

            parsed[canonical] = sheet_rows
            headers_by_sheet[canonical] = [h for h in headers if h]
            display_names[canonical] = sheet_name
    finally:
        wb.close()

    if not parsed:
        raise ValueError(
            "XLSX workbook contained no recognized template sheets "
            "(expected sheets such as Suppliers, Materials/Parts, Products, BOM, Orders)."
        )

    return parsed, headers_by_sheet, display_names


def parse_import_bytes(
    *,
    filename: str,
    content: bytes,
    entity_type: Optional[str] = None,
) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, List[str]], Dict[str, str]]:
    """Dispatch CSV or XLSX parsing based on validated filename extension."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == "csv":
        return parse_csv_bytes(filename=filename, raw_bytes=content, entity_type=entity_type)
    if ext == "xlsx":
        return parse_xlsx_bytes(raw_bytes=content, entity_type=entity_type)
    raise ValueError(f"Unsupported file type '.{ext}'. Only .csv and .xlsx files are accepted.")


__all__ = [
    "MAX_UPLOAD_BYTES",
    "NUMERIC_NON_NEGATIVE_FIELDS",
    "REQUIRED_COLUMNS",
    "SHEET_ALIASES",
    "canonicalize_sheet_name",
    "infer_entity_from_csv",
    "normalize_cell",
    "normalize_header",
    "parse_csv_bytes",
    "parse_import_bytes",
    "parse_xlsx_bytes",
    "to_float",
]
