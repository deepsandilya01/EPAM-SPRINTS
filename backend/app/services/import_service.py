"""
Project: RE:Flow
Sprint: 3
File: backend/app/services/import_service.py

Primary Owner: Ansh
Role: Backend API Development & Service Orchestration Lead

Purpose:
Orchestrates the end-to-end Sprint 3 CSV / XLSX import pipeline:
  1. File staging & template parsing (CSV stdlib + XLSX openpyxl, or Team 1 parser if present)
  2. Field, uniqueness, relationship, and cross-file validation (blocking vs warnings)
  3. Impact preview (inserts, updates, scoped replace deletes)
  4. Transactional Replace / Update commit (with rollback on error & explicit Replace confirmation)
  5. Audit history & error retrieval
  6. Post-commit NetworkX graph refresh (never mutating graph on failed or uncommitted imports)
"""

from __future__ import annotations

import copy
import csv
import importlib
import io
import logging
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from backend.app.core.config import get_database_url
from backend.app.data.loader import load_scenario_dataset
from backend.app.database.import_persistence import (
    ImportDatasetPayload,
    ImportFindingInput,
    execute_transactional_import,
)
from backend.app.graph.builder import build_graph
from backend.app.importing.validator import (
    ENTITY_KEY_FIELDS,
    extract_record_key,
)
from backend.app.schemas.importing import (
    ImportEntitySummarySchema,
    ImportErrorSeverity,
    ImportErrorsResponse,
    ImportExecuteRequest,
    ImportExecuteResponse,
    ImportHistoryItemSchema,
    ImportHistoryResponse,
    ImportIssueSchema,
    ImportJobStatus,
    ImportMode,
    ImportPreviewResponse,
    ImportUploadResponse,
    ImportValidateResponse,
)
from backend.app.services.graph_service import GraphService, service_instance

logger = logging.getLogger(__name__)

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
    "supplies": ("supplier_code|supplier_id|from_supplier|source", "material_code|part_id|material_id|to_part|target"),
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

_IMPORT_LOCK = threading.RLock()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_cell(val: Any) -> Any:
    if isinstance(val, str):
        stripped = val.strip()
        return stripped if stripped != "" else None
    return val


def _normalize_header(header: Any) -> str:
    return str(header or "").strip().lower().replace(" ", "_")


def _to_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    if isinstance(val, (int, float)):
        return float(val)
    return float(str(val).strip())


def _canonicalize_sheet_name(raw_name: str) -> Optional[str]:
    cleaned = str(raw_name or "").strip().lower().replace(" ", "_").replace("-", "_")
    return SHEET_ALIASES.get(cleaned)


def _infer_entity_from_csv(filename: str, headers: List[str]) -> Optional[str]:
    stem = filename.rsplit(".", 1)[0].lower()
    for token in stem.replace("-", "_").split("_"):
        mapped = _canonicalize_sheet_name(token)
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
            if {"customer", "customer_code", "customer_id", "deadline", "deadline_date", "delivery_deadline_hours"} & header_set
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


def _extract_record_key(entity_type: str, row: Dict[str, Any]) -> Optional[str]:
    return extract_record_key(entity_type, row)


@dataclass
class _StagedImportRecord:
    import_id: str
    filename: str
    file_type: str
    file_size_bytes: int
    status: ImportJobStatus
    uploaded_at: str
    sheet_headers: Dict[str, List[str]] = field(default_factory=dict)
    parsed_sheets: Dict[str, List[Dict[str, Any]]] = field(default_factory=dict)
    sheet_display_names: Dict[str, str] = field(default_factory=dict)
    errors: List[ImportIssueSchema] = field(default_factory=list)
    warnings: List[ImportIssueSchema] = field(default_factory=list)
    entity_summaries: List[ImportEntitySummarySchema] = field(default_factory=list)
    validated_at: Optional[str] = None
    executed_at: Optional[str] = None
    mode: Optional[ImportMode] = None
    rows_inserted: int = 0
    rows_updated: int = 0
    rows_deleted: int = 0
    graph_refreshed: bool = False
    message: str = ""


class ImportService:
    """Service coordinating CSV/XLSX staging, validation, transactional persistence, and graph refresh."""

    def __init__(self, graph_svc: GraphService | None = None, db_engine: Any = None) -> None:
        self._graph_service = graph_svc or service_instance
        self._db_engine = db_engine
        self._staged: Dict[str, _StagedImportRecord] = {}
        self._history_order: List[str] = []
        self._committed_store: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self._initialized_store = False

    def _ensure_store_initialized(self) -> None:
        """Seed initial committed entity store lazily from the canonical Sprint 2 dataset."""
        if self._initialized_store:
            return
        try:
            scenario = load_scenario_dataset()
        except Exception:
            scenario = {}

        store: Dict[str, Dict[str, Dict[str, Any]]] = {
            "suppliers": {},
            "parts": {},
            "products": {},
            "bom": {},
            "inventory": {},
            "customers": {},
            "orders": {},
            "order_lines": {},
            "warehouses": {},
            "production_units": {},
            "supplies": {},
        }

        nodes = scenario.get("nodes", {})
        for category in ("suppliers", "parts", "products", "orders"):
            for item in nodes.get(category, []):
                rec = copy.deepcopy(item)
                key = _extract_record_key(category, rec)
                if key:
                    store[category][key] = rec

        edges = scenario.get("edges", {})
        for edge in edges.get("supplies", []):
            rec = copy.deepcopy(edge)
            key = _extract_record_key("supplies", rec)
            if key:
                store["supplies"][key] = rec
        for edge in edges.get("used_in", []):
            rec = copy.deepcopy(edge)
            key = _extract_record_key("bom", rec)
            if key:
                store["bom"][key] = rec

        self._committed_store = store
        self._initialized_store = True

    def reset_committed_store(self) -> None:
        """Reset committed import store back to the canonical baseline dataset."""
        with _IMPORT_LOCK:
            self._initialized_store = False
            self._ensure_store_initialized()
            if self._graph_service is service_instance:
                from backend.app.services.simulation_service import simulation_service

                simulation_service.reset_to_baseline()

    # ── Stage 1: Upload & Parse ──────────────────────────────────────

    def upload_file(
        self,
        filename: str,
        raw_bytes: bytes,
        entity_type: Optional[str] = None,
    ) -> ImportUploadResponse:
        """Stage and parse an uploaded CSV or XLSX file without modifying active DB or graph state."""
        if not filename:
            raise ValueError("Uploaded file must include a valid filename.")

        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if ext not in ("csv", "xlsx"):
            raise ValueError(f"Unsupported file type '.{ext}'. Only .csv and .xlsx files are accepted.")

        if not raw_bytes:
            raise ValueError("Uploaded file is empty.")

        if len(raw_bytes) > MAX_UPLOAD_BYTES:
            raise ValueError(f"File exceeds maximum allowed size of {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")

        # Delegate to Divyanshu's parser module if merged, otherwise use built-in strict parser
        parsed_sheets, sheet_headers, display_names = self._parse_payload(
            filename=filename,
            ext=ext,
            raw_bytes=raw_bytes,
            entity_type=entity_type,
        )

        import_id = f"IMP-{uuid.uuid4().hex[:8].upper()}"
        uploaded_at = _utc_now_iso()
        row_counts = {sheet: len(rows) for sheet, rows in parsed_sheets.items()}

        record = _StagedImportRecord(
            import_id=import_id,
            filename=filename,
            file_type=ext,
            file_size_bytes=len(raw_bytes),
            status=ImportJobStatus.STAGED,
            uploaded_at=uploaded_at,
            sheet_headers=sheet_headers,
            parsed_sheets=parsed_sheets,
            sheet_display_names=display_names,
            message="File parsed and staged successfully. Run validation before execution.",
        )

        with _IMPORT_LOCK:
            self._staged[import_id] = record
            self._history_order.insert(0, import_id)

        return ImportUploadResponse(
            import_id=import_id,
            filename=filename,
            file_type=ext,
            file_size_bytes=len(raw_bytes),
            status=record.status,
            detected_sheets=list(parsed_sheets.keys()),
            row_counts_by_sheet=row_counts,
            uploaded_at=uploaded_at,
            message=record.message,
        )

    def _parse_payload(
        self,
        *,
        filename: str,
        ext: str,
        raw_bytes: bytes,
        entity_type: Optional[str],
    ) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, List[str]], Dict[str, str]]:
        # Check optional Team 1 parser if present
        try:
            parser_mod = importlib.import_module("backend.app.importing.parser")
            parse_fn = getattr(parser_mod, "parse_import_bytes", None)
            if callable(parse_fn):
                delegated = parse_fn(filename=filename, content=raw_bytes, entity_type=entity_type)
                if isinstance(delegated, tuple) and len(delegated) == 3:
                    return delegated
        except ImportError:
            pass

        if ext == "csv":
            return self._parse_csv_bytes(filename=filename, raw_bytes=raw_bytes, entity_type=entity_type)
        return self._parse_xlsx_bytes(raw_bytes=raw_bytes, entity_type=entity_type)

    def _parse_csv_bytes(
        self,
        *,
        filename: str,
        raw_bytes: bytes,
        entity_type: Optional[str],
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

        headers = [_normalize_header(h) for h in raw_rows[0]]
        if not any(headers):
            raise ValueError("CSV header row is empty.")

        resolved_entity = _canonicalize_sheet_name(entity_type) if entity_type else _infer_entity_from_csv(filename, headers)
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
                    row_dict[col_name] = _normalize_cell(val)
            rows.append(row_dict)

        return (
            {resolved_entity: rows},
            {resolved_entity: [h for h in headers if h]},
            {resolved_entity: filename},
        )

    def _parse_xlsx_bytes(
        self,
        *,
        raw_bytes: bytes,
        entity_type: Optional[str],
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
                canonical = _canonicalize_sheet_name(sheet_name)
                if canonical is None:
                    if len(wb.sheetnames) == 1 and entity_type:
                        canonical = _canonicalize_sheet_name(entity_type)
                    if canonical is None:
                        continue

                ws = wb[sheet_name]
                rows_iter = ws.iter_rows(values_only=True)
                header_row = next(rows_iter, None)
                if not header_row:
                    continue

                headers = [_normalize_header(h) for h in header_row]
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
                            row_dict[col_name] = _normalize_cell(val)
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

    # ── Stage 2: Validation ──────────────────────────────────────────

    def validate_import(
        self,
        import_id: str,
        *,
        strict_warnings: bool = False,
    ) -> ImportValidateResponse:
        """Run blocking and warning checks against a staged import job."""
        with _IMPORT_LOCK:
            record = self._get_staged_or_raise(import_id)
            if record.status == ImportJobStatus.COMMITTED:
                raise ValueError(
                    f"Import '{import_id}' has already been committed and cannot be re-executed."
                )
            self._ensure_store_initialized()

            # Check optional Team 1 validator hook first, while preserving required header checks
            delegated_issues = self._try_delegated_validator(record)
            if delegated_issues is not None:
                delegated_errors, warnings = delegated_issues
                header_errors = self._check_required_headers(record)
                existing_codes = {
                    (getattr(e, "entity_type", None), getattr(e, "code", None), getattr(e, "field", None))
                    for e in delegated_errors
                }
                errors = [
                    *header_errors,
                    *[
                        e
                        for e in delegated_errors
                        if (getattr(e, "entity_type", None), getattr(e, "code", None), getattr(e, "field", None))
                        not in existing_codes
                        or getattr(e, "code", None) != "MISSING_REQUIRED_HEADER"
                    ],
                ]
            else:
                errors, warnings = self._validate_record(record)

            record.errors = errors
            record.warnings = warnings
            record.validated_at = _utc_now_iso()

            is_valid = len(errors) == 0
            can_execute = is_valid and (not strict_warnings or len(warnings) == 0)
            record.status = ImportJobStatus.VALIDATED if is_valid else ImportJobStatus.VALIDATION_FAILED
            record.entity_summaries = self._build_entity_summaries(record)
            record.message = (
                f"Validation passed with {len(warnings)} warning(s)."
                if is_valid
                else f"Validation failed with {len(errors)} blocking error(s) and {len(warnings)} warning(s)."
            )

            return ImportValidateResponse(
                import_id=record.import_id,
                status=record.status,
                is_valid=is_valid,
                can_execute=can_execute,
                blocking_error_count=len(errors),
                warning_count=len(warnings),
                errors=errors,
                warnings=warnings,
                validated_at=record.validated_at,
                message=record.message,
            )

    def _try_delegated_validator(
        self,
        record: _StagedImportRecord,
    ) -> Optional[Tuple[List[ImportIssueSchema], List[ImportIssueSchema]]]:
        try:
            validator_mod = importlib.import_module("backend.app.importing.validator")
            validate_fn = getattr(validator_mod, "validate_import_sheets", None)
            if callable(validate_fn):
                res = validate_fn(record.parsed_sheets, committed_store=self._committed_store)
                if isinstance(res, tuple) and len(res) == 2:
                    return res
        except ImportError:
            pass
        return None

    def _check_required_headers(self, record: _StagedImportRecord) -> List[ImportIssueSchema]:
        """Verify that every staged sheet includes its required template columns."""
        errors: List[ImportIssueSchema] = []
        for entity_type in record.parsed_sheets:
            sheet_display = record.sheet_display_names.get(entity_type, entity_type)
            headers = set(record.sheet_headers.get(entity_type, []))
            for col_group in REQUIRED_COLUMNS.get(entity_type, ()):
                alternatives = col_group.split("|")
                if not any(alt in headers for alt in alternatives):
                    errors.append(
                        ImportIssueSchema(
                            row_number=1,
                            sheet_name=sheet_display,
                            entity_type=entity_type,
                            field=alternatives[0],
                            code="MISSING_REQUIRED_HEADER",
                            category="file",
                            severity=ImportErrorSeverity.BLOCKING,
                            message=(
                                f"Sheet '{sheet_display}' is missing required header "
                                f"({' or '.join(alternatives)})."
                            ),
                        )
                    )
        return errors

    def _validate_record(
        self,
        record: _StagedImportRecord,
    ) -> Tuple[List[ImportIssueSchema], List[ImportIssueSchema]]:
        errors: List[ImportIssueSchema] = self._check_required_headers(record)
        warnings: List[ImportIssueSchema] = []

        # Collect incoming IDs per entity for cross-sheet FK checks alongside committed store
        incoming_ids: Dict[str, set[str]] = {}
        for entity_type, rows in record.parsed_sheets.items():
            seen_keys: set[str] = set()
            sheet_display = record.sheet_display_names.get(entity_type, entity_type)

            id_set: set[str] = set()
            for row in rows:
                row_num = int(row.get("__row_number__", 0) or 0)
                key = _extract_record_key(entity_type, row)

                if not key:
                    errors.append(
                        ImportIssueSchema(
                            row_number=row_num,
                            sheet_name=sheet_display,
                            entity_type=entity_type,
                            field=ENTITY_KEY_FIELDS.get(entity_type, ("id",))[0],
                            code="MISSING_PRIMARY_ID",
                            category="field",
                            severity=ImportErrorSeverity.BLOCKING,
                            message=f"Row {row_num} in '{sheet_display}' is missing a primary business identifier.",
                        )
                    )
                    continue

                if key in seen_keys:
                    errors.append(
                        ImportIssueSchema(
                            row_number=row_num,
                            sheet_name=sheet_display,
                            entity_type=entity_type,
                            entity_id=key,
                            code="DUPLICATE_ID",
                            category="uniqueness",
                            severity=ImportErrorSeverity.BLOCKING,
                            message=f"Duplicate identifier '{key}' found in '{sheet_display}' at row {row_num}.",
                        )
                    )
                else:
                    seen_keys.add(key)
                    id_set.add(key)

                # Check numeric non-negative fields
                for field_name in NUMERIC_NON_NEGATIVE_FIELDS:
                    if field_name in row and row[field_name] is not None:
                        try:
                            num = _to_float(row[field_name])
                            if num is not None and num < 0:
                                errors.append(
                                    ImportIssueSchema(
                                        row_number=row_num,
                                        sheet_name=sheet_display,
                                        entity_type=entity_type,
                                        field=field_name,
                                        entity_id=key,
                                        code="NEGATIVE_VALUE",
                                        category="field",
                                        severity=ImportErrorSeverity.BLOCKING,
                                        message=f"Field '{field_name}' cannot be negative ({num}) on row {row_num}.",
                                    )
                                )
                        except (ValueError, TypeError):
                            errors.append(
                                ImportIssueSchema(
                                    row_number=row_num,
                                    sheet_name=sheet_display,
                                    entity_type=entity_type,
                                    field=field_name,
                                    entity_id=key,
                                    code="INVALID_NUMBER",
                                    category="field",
                                    severity=ImportErrorSeverity.BLOCKING,
                                    message=f"Field '{field_name}' must be numeric on row {row_num}.",
                                )
                            )

                # Non-blocking operational warnings
                if entity_type == "parts":
                    stock = row.get("stock_on_hand")
                    if stock is None:
                        stock = row.get("initial_stock_units")
                    if stock is not None:
                        try:
                            if float(stock) == 0:
                                warnings.append(
                                    ImportIssueSchema(
                                        row_number=row_num,
                                        sheet_name=sheet_display,
                                        entity_type=entity_type,
                                        field="stock_on_hand",
                                        entity_id=key,
                                        code="ZERO_STOCK_WARNING",
                                        category="business_rule",
                                        severity=ImportErrorSeverity.WARNING,
                                        message=f"Part '{key}' has 0 stock on hand at row {row_num}.",
                                    )
                                )
                        except (ValueError, TypeError):
                            pass

            incoming_ids[entity_type] = id_set

        # Relationship / cross-file foreign-key checks
        known_products = incoming_ids.get("products", set()) | set(self._committed_store.get("products", {}).keys())
        known_parts = incoming_ids.get("parts", set()) | set(self._committed_store.get("parts", {}).keys())
        known_suppliers = incoming_ids.get("suppliers", set()) | set(self._committed_store.get("suppliers", {}).keys())

        if "orders" in record.parsed_sheets and known_products:
            sheet_display = record.sheet_display_names.get("orders", "orders")
            for row in record.parsed_sheets["orders"]:
                prod_id = row.get("product_id")
                if prod_id and str(prod_id) not in known_products:
                    row_num = int(row.get("__row_number__", 0) or 0)
                    errors.append(
                        ImportIssueSchema(
                            row_number=row_num,
                            sheet_name=sheet_display,
                            entity_type="orders",
                            field="product_id",
                            entity_id=str(row.get("order_id") or row.get("id") or ""),
                            code="FOREIGN_KEY_VIOLATION",
                            category="relationship",
                            severity=ImportErrorSeverity.BLOCKING,
                            message=f"Order references unknown product '{prod_id}' at row {row_num}.",
                        )
                    )

        if "bom" in record.parsed_sheets:
            sheet_display = record.sheet_display_names.get("bom", "bom")
            for row in record.parsed_sheets["bom"]:
                row_num = int(row.get("__row_number__", 0) or 0)
                prod_id = row.get("product_id") or row.get("to_product")
                part_id = row.get("part_id") or row.get("from_part")
                if prod_id and known_products and str(prod_id) not in known_products:
                    errors.append(
                        ImportIssueSchema(
                            row_number=row_num,
                            sheet_name=sheet_display,
                            entity_type="bom",
                            field="product_id",
                            code="FOREIGN_KEY_VIOLATION",
                            category="cross_file",
                            severity=ImportErrorSeverity.BLOCKING,
                            message=f"BOM row {row_num} references unknown product '{prod_id}'.",
                        )
                    )
                if part_id and known_parts and str(part_id) not in known_parts:
                    errors.append(
                        ImportIssueSchema(
                            row_number=row_num,
                            sheet_name=sheet_display,
                            entity_type="bom",
                            field="part_id",
                            code="FOREIGN_KEY_VIOLATION",
                            category="cross_file",
                            severity=ImportErrorSeverity.BLOCKING,
                            message=f"BOM row {row_num} references unknown part '{part_id}'.",
                        )
                    )

        if "supplies" in record.parsed_sheets:
            sheet_display = record.sheet_display_names.get("supplies", "supplies")
            for row in record.parsed_sheets["supplies"]:
                row_num = int(row.get("__row_number__", 0) or 0)
                sup_id = row.get("supplier_id") or row.get("from_supplier") or row.get("source")
                part_id = row.get("part_id") or row.get("to_part") or row.get("target")
                if sup_id and known_suppliers and str(sup_id) not in known_suppliers:
                    errors.append(
                        ImportIssueSchema(
                            row_number=row_num,
                            sheet_name=sheet_display,
                            entity_type="supplies",
                            field="supplier_id",
                            code="FOREIGN_KEY_VIOLATION",
                            category="cross_file",
                            severity=ImportErrorSeverity.BLOCKING,
                            message=f"Supplies row {row_num} references unknown supplier '{sup_id}'.",
                        )
                    )
                if part_id and known_parts and str(part_id) not in known_parts:
                    errors.append(
                        ImportIssueSchema(
                            row_number=row_num,
                            sheet_name=sheet_display,
                            entity_type="supplies",
                            field="part_id",
                            code="FOREIGN_KEY_VIOLATION",
                            category="cross_file",
                            severity=ImportErrorSeverity.BLOCKING,
                            message=f"Supplies row {row_num} references unknown part '{part_id}'.",
                        )
                    )

        return errors, warnings

    def _build_entity_summaries(self, record: _StagedImportRecord) -> List[ImportEntitySummarySchema]:
        summaries: List[ImportEntitySummarySchema] = []
        for entity_type, rows in record.parsed_sheets.items():
            existing = self._committed_store.get(entity_type, {})
            inserts = 0
            updates = 0
            for row in rows:
                key = _extract_record_key(entity_type, row)
                if key and key in existing:
                    updates += 1
                elif key:
                    inserts += 1

            blocking = sum(1 for e in record.errors if e.entity_type == entity_type)
            warns = sum(1 for w in record.warnings if w.entity_type == entity_type)
            summaries.append(
                ImportEntitySummarySchema(
                    entity_type=entity_type,
                    sheet_name=record.sheet_display_names.get(entity_type, entity_type),
                    incoming_rows=len(rows),
                    valid_rows=max(0, len(rows) - blocking),
                    inserts=inserts,
                    updates=updates,
                    deletes_on_replace=len(existing),
                    blocking_errors=blocking,
                    warnings=warns,
                )
            )
        return summaries

    # ── Stage 3: Preview & Errors ────────────────────────────────────

    def get_preview(self, import_id: str) -> ImportPreviewResponse:
        """Return row counts, blocking/warning issues, and sample rows prior to commit."""
        with _IMPORT_LOCK:
            record = self._get_staged_or_raise(import_id)
            if record.status == ImportJobStatus.STAGED:
                self.validate_import(import_id)

            total_rows = sum(len(r) for r in record.parsed_sheets.values())
            valid_rows = max(0, total_rows - len(record.errors))
            samples: Dict[str, List[Dict[str, Any]]] = {}
            for entity_type, rows in record.parsed_sheets.items():
                clean_rows = [
                    {k: v for k, v in row.items() if k != "__row_number__"}
                    for row in rows[:5]
                ]
                samples[entity_type] = clean_rows

            can_execute = len(record.errors) == 0 and record.status in (
                ImportJobStatus.VALIDATED,
                ImportJobStatus.COMMITTED,
            )

            return ImportPreviewResponse(
                import_id=record.import_id,
                filename=record.filename,
                status=record.status,
                can_execute=can_execute,
                replace_requires_confirmation=True,
                total_incoming_rows=total_rows,
                valid_rows=valid_rows,
                blocking_error_count=len(record.errors),
                warning_count=len(record.warnings),
                entities=record.entity_summaries,
                errors=record.errors,
                warnings=record.warnings,
                sample_rows=samples,
                message=record.message,
            )

    def get_errors(self, import_id: str) -> ImportErrorsResponse:
        """Retrieve blocking errors and warnings for a staged import."""
        with _IMPORT_LOCK:
            record = self._get_staged_or_raise(import_id)
            if record.status == ImportJobStatus.STAGED:
                self.validate_import(import_id)
            return ImportErrorsResponse(
                import_id=record.import_id,
                status=record.status,
                blocking_error_count=len(record.errors),
                warning_count=len(record.warnings),
                errors=record.errors,
                warnings=record.warnings,
            )

    # ── Stage 4: Transactional Execute & Post-Commit Graph Refresh ──

    def execute_import(
        self,
        import_id: str,
        payload: ImportExecuteRequest,
    ) -> ImportExecuteResponse:
        """Execute transactional Replace or Update and refresh NetworkX graph only on commit."""
        with _IMPORT_LOCK:
            record = self._get_staged_or_raise(import_id)
            if record.status == ImportJobStatus.COMMITTED:
                raise ValueError(
                    f"Import '{import_id}' has already been committed and cannot be re-executed."
                )
            self._ensure_store_initialized()

            if record.status == ImportJobStatus.STAGED:
                self.validate_import(import_id)

            if record.errors or record.status == ImportJobStatus.VALIDATION_FAILED:
                raise ValueError(
                    f"Import '{import_id}' cannot execute because it has {len(record.errors)} blocking error(s)."
                )

            if payload.mode == ImportMode.REPLACE:
                if not payload.confirm_replace:
                    raise ValueError(
                        "REPLACE mode requires explicit confirmation (confirm_replace=true)."
                    )
                if not payload.replace_scope:
                    raise ValueError(
                        "REPLACE mode requires a non-empty replace_scope (e.g. ['ALL'] or entity names)."
                    )

            snapshot = copy.deepcopy(self._committed_store)
            rows_inserted = 0
            rows_updated = 0
            rows_deleted = 0

            try:
                if payload.mode == ImportMode.REPLACE:
                    normalized_scopes = {
                        "ALL" if s.strip().upper() == "ALL" else (_canonicalize_sheet_name(s) or s.strip().lower())
                        for s in payload.replace_scope
                    }
                    target_entities = (
                        set(record.parsed_sheets.keys())
                        if "ALL" in normalized_scopes
                        else (normalized_scopes & set(self._committed_store.keys()))
                    )
                    for entity_type in target_entities:
                        rows_deleted += len(self._committed_store.get(entity_type, {}))
                        self._committed_store[entity_type] = {}

                for entity_type, rows in record.parsed_sheets.items():
                    bucket = self._committed_store.setdefault(entity_type, {})
                    for raw_row in rows:
                        clean_row = {k: v for k, v in raw_row.items() if k != "__row_number__"}
                        key = _extract_record_key(entity_type, clean_row)
                        if not key:
                            continue
                        clean_row = self._coerce_entity_record(entity_type, key, clean_row)
                        if key in bucket:
                            bucket[key].update(clean_row)
                            rows_updated += 1
                        else:
                            bucket[key] = clean_row
                            rows_inserted += 1

                # Optional Soumya PostgreSQL persistence hook inside same atomic boundary
                self._persist_to_db_if_configured(record, payload, self._committed_store)

                # Refresh NetworkX graph ONLY after transaction commits cleanly (IMP-11)
                graph_refreshed, node_count, edge_count = self._refresh_graph_after_commit()

                record.mode = payload.mode
                record.status = ImportJobStatus.COMMITTED
                record.rows_inserted = rows_inserted
                record.rows_updated = rows_updated
                record.rows_deleted = rows_deleted
                record.graph_refreshed = graph_refreshed
                record.executed_at = _utc_now_iso()
                record.message = (
                    f"Committed via {payload.mode.value}: {rows_inserted} inserted, "
                    f"{rows_updated} updated, {rows_deleted} deleted."
                )

                return ImportExecuteResponse(
                    import_id=record.import_id,
                    status=record.status,
                    mode=payload.mode,
                    committed=True,
                    rolled_back=False,
                    rows_inserted=rows_inserted,
                    rows_updated=rows_updated,
                    rows_deleted=rows_deleted,
                    graph_refreshed=graph_refreshed,
                    graph_node_count=node_count,
                    graph_edge_count=edge_count,
                    executed_at=record.executed_at,
                    message=record.message,
                )

            except Exception as exc:
                self._committed_store = snapshot
                record.mode = payload.mode
                record.status = ImportJobStatus.ROLLED_BACK
                record.graph_refreshed = False
                record.executed_at = _utc_now_iso()
                record.message = f"Transaction rolled back due to failure: {exc}"
                logger.exception("Import transaction failed for %s; state rolled back.", import_id)
                raise RuntimeError(f"Import execution failed and was rolled back: {exc}") from exc

    def _coerce_entity_record(
        self,
        entity_type: str,
        key: str,
        row: Dict[str, Any],
    ) -> Dict[str, Any]:
        rec = dict(row)
        rec.setdefault("id", key)
        if entity_type == "suppliers":
            rec.setdefault("supplier_code", key)
            rec.setdefault("supplier_id", key)
            rec.setdefault("kind", "supplier")
            rec.setdefault("label", rec.get("name") or key)
        elif entity_type == "parts":
            rec.setdefault("material_code", key)
            rec.setdefault("part_id", key)
            rec.setdefault("kind", "part")
            rec.setdefault("label", rec.get("name") or key)
        elif entity_type == "products":
            rec.setdefault("product_code", key)
            rec.setdefault("product_id", key)
            rec.setdefault("kind", "product")
            rec.setdefault("label", rec.get("name") or key)
        elif entity_type == "customers":
            rec.setdefault("customer_code", key)
            rec.setdefault("customer_id", key)
        elif entity_type == "warehouses":
            rec.setdefault("warehouse_code", key)
            rec.setdefault("warehouse_id", key)
        elif entity_type == "production_units":
            rec.setdefault("unit_code", key)
            rec.setdefault("unit_id", key)
        elif entity_type == "orders":
            rec.setdefault("order_code", key)
            rec.setdefault("order_id", key)
            rec.setdefault("kind", "order")
            rec.setdefault("label", rec.get("label") or f"Order {key}")
            if rec.get("product_code") and not rec.get("product_id"):
                rec["product_id"] = rec["product_code"]
        for field_name in NUMERIC_NON_NEGATIVE_FIELDS:
            if field_name in rec and rec[field_name] is not None:
                rec[field_name] = _to_float(rec[field_name])
        return rec

    def build_database_import_payload(
        self,
        sheets: Optional[Dict[str, List[Dict[str, Any]]]] = None,
    ) -> ImportDatasetPayload:
        """Map canonical import sheets onto PostgreSQL ``ImportDatasetPayload`` table keys."""
        source = sheets or {
            entity: list(bucket.values())
            for entity, bucket in self._committed_store.items()
        }
        suppliers = [
            {**row, "supplier_code": row.get("supplier_code") or row.get("supplier_id") or row.get("id")}
            for row in source.get("suppliers", [])
        ]
        materials_src = source.get("parts") or source.get("materials") or []
        materials = [
            {**row, "material_code": row.get("material_code") or row.get("part_id") or row.get("material_id") or row.get("id")}
            for row in materials_src
        ]
        supplies_src = source.get("supplies") or source.get("supplier_materials") or []
        supplier_materials = [
            {
                **row,
                "supplier_code": row.get("supplier_code") or row.get("supplier_id") or row.get("from_supplier") or row.get("source"),
                "material_code": row.get("material_code") or row.get("part_id") or row.get("material_id") or row.get("to_part") or row.get("target"),
            }
            for row in supplies_src
        ]
        products = [
            {**row, "product_code": row.get("product_code") or row.get("product_id") or row.get("id")}
            for row in source.get("products", [])
        ]
        bom_rows = (
            source.get("bom")
            or source.get("bom_items")
            or source.get("used_in")
            or []
        )
        explicit_boms = source.get("boms") or []
        bom_by_product: Dict[str, str] = {}
        boms: List[Dict[str, Any]] = []
        for row in explicit_boms:
            prod_code = str(row.get("product_code") or row.get("product_id") or "").strip()
            bom_code = str(row.get("bom_code") or (f"BOM-{prod_code}-V1" if prod_code else "")).strip()
            if prod_code and bom_code:
                bom_by_product[prod_code] = bom_code
                boms.append({**row, "bom_code": bom_code, "product_code": prod_code})

        bom_items: List[Dict[str, Any]] = []
        for row in bom_rows:
            prod_code = str(row.get("product_code") or row.get("product_id") or row.get("to_product") or "").strip()
            mat_code = str(row.get("material_code") or row.get("part_id") or row.get("material_id") or row.get("from_part") or "").strip()
            if not (prod_code and mat_code):
                continue
            bom_code = str(row.get("bom_code") or bom_by_product.get(prod_code) or f"BOM-{prod_code}-V1").strip()
            if prod_code not in bom_by_product:
                bom_by_product[prod_code] = bom_code
                boms.append({"bom_code": bom_code, "product_code": prod_code, "version": str(row.get("version") or "v1"), "is_active": True})
            bom_items.append({"bom_code": bom_code, "material_code": mat_code, "quantity_per_unit": int(row.get("quantity_per_unit") or 1)})

        customers = [
            {**row, "customer_code": row.get("customer_code") or row.get("customer_id") or row.get("id")}
            for row in source.get("customers", [])
        ]
        warehouses = [
            {**row, "warehouse_code": row.get("warehouse_code") or row.get("warehouse_id") or row.get("id")}
            for row in source.get("warehouses", [])
        ]
        production_units = [
            {**row, "unit_code": row.get("unit_code") or row.get("unit_id") or row.get("production_unit_id") or row.get("id")}
            for row in source.get("production_units", [])
        ]
        orders = [
            {**row, "order_code": row.get("order_code") or row.get("order_id") or row.get("id")}
            for row in source.get("orders", [])
        ]
        order_lines = [
            {
                **row,
                "order_line_code": row.get("order_line_code") or row.get("order_line_id") or row.get("id"),
                "order_code": row.get("order_code") or row.get("order_id"),
                "product_code": row.get("product_code") or row.get("product_id"),
            }
            for row in source.get("order_lines", [])
        ]
        inventory = [
            {
                **row,
                "warehouse_code": row.get("warehouse_code") or row.get("warehouse_id"),
                "material_code": row.get("material_code") or row.get("part_id") or row.get("material_id"),
                "product_code": row.get("product_code") or row.get("product_id"),
            }
            for row in source.get("inventory", [])
        ]
        return ImportDatasetPayload(
            suppliers=suppliers,
            materials=materials,
            supplier_materials=supplier_materials,
            products=products,
            boms=boms,
            bom_items=bom_items,
            warehouses=warehouses,
            inventory=inventory,
            customers=customers,
            orders=orders,
            order_lines=order_lines,
            production_units=production_units,
        )

    def _resolve_database_scope(self, payload: ImportExecuteRequest) -> str:
        """Map API replace_scope entries onto supported PostgreSQL dataset_scope names."""
        if payload.mode == ImportMode.UPDATE or not payload.replace_scope:
            return "full_dataset"

        scope_aliases = {
            "all": "full_dataset",
            "full_dataset": "full_dataset",
            "parts": "materials",
            "materials": "materials",
            "bom": "boms",
            "boms": "boms",
            "bom_items": "boms",
            "used_in": "boms",
            "supplies": "supplier_materials",
            "supplier_materials": "supplier_materials",
        }
        mapped = {
            scope_aliases.get(s.strip().lower(), s.strip().lower())
            for s in payload.replace_scope
            if s.strip()
        }
        if "full_dataset" in mapped or len(mapped) != 1:
            return "full_dataset"
        candidate = next(iter(mapped))
        valid_scopes = {
            "suppliers",
            "materials",
            "supplier_materials",
            "products",
            "boms",
            "warehouses",
            "inventory",
            "customers",
            "orders",
            "order_lines",
            "production_units",
        }
        return candidate if candidate in valid_scopes else "full_dataset"

    def _persist_to_db_if_configured(
        self,
        record: _StagedImportRecord,
        payload: ImportExecuteRequest,
        store: Dict[str, Dict[str, Dict[str, Any]]],
    ) -> None:
        """Persist committed import records to PostgreSQL when database is configured."""
        if self._db_engine is None and not get_database_url():
            return

        db_payload = self.build_database_import_payload(record.parsed_sheets)
        db_payload.warnings = [
            ImportFindingInput(
                entity_type=w.entity_type or w.sheet_name or "import",
                error_code=w.code,
                message=w.message,
                severity="warning",
                row_number=w.row_number,
                business_key=w.entity_id,
                field_name=w.field,
            )
            for w in record.warnings
        ]
        execute_transactional_import(
            payload=db_payload,
            dataset_scope=self._resolve_database_scope(payload),
            import_mode=payload.mode.value.lower(),
            confirm_replace=payload.confirm_replace,
            source_filename=record.filename,
            file_format=record.file_type,
            engine=self._db_engine,
        )

    def _refresh_graph_after_commit(self) -> Tuple[bool, int, int]:
        """Rebuild and swap the active NetworkX graph and simulation scenario from committed data only."""
        raw_payload = self._build_raw_graph_dict()

        if hasattr(self._graph_service, "refresh_from_committed_data"):
            self._graph_service.refresh_from_committed_data(raw_payload)  # type: ignore[attr-defined]
            g = self._graph_service.get_graph()
            if self._graph_service is service_instance:
                from backend.app.services.simulation_service import simulation_service

                simulation_service.refresh_from_committed_data(raw_payload)
            return True, g.number_of_nodes(), g.number_of_edges()

        fresh = build_graph(raw_payload)
        active = self._graph_service.get_graph()
        active.clear()
        active.add_nodes_from(fresh.nodes(data=True))
        active.add_edges_from(fresh.edges(data=True))
        if self._graph_service is service_instance:
            from backend.app.services.simulation_service import simulation_service

            simulation_service.refresh_from_committed_data(raw_payload)
        return True, active.number_of_nodes(), active.number_of_edges()

    def _build_raw_graph_dict(self) -> Dict[str, Any]:
        orders = list(self._committed_store.get("orders", {}).values())
        fulfills = []
        for order in orders:
            oid = order.get("order_id") or order.get("id")
            pid = order.get("product_id")
            if oid and pid:
                fulfills.append(
                    {
                        "relation": "FULFILLS",
                        "source": pid,
                        "target": oid,
                        "from_product": pid,
                        "to_order": oid,
                    }
                )

        return {
            "nodes": {
                "suppliers": list(self._committed_store.get("suppliers", {}).values()),
                "parts": list(self._committed_store.get("parts", {}).values()),
                "products": list(self._committed_store.get("products", {}).values()),
                "orders": orders,
            },
            "edges": {
                "supplies": list(self._committed_store.get("supplies", {}).values()),
                "used_in": list(self._committed_store.get("bom", {}).values()),
                "fulfills": fulfills,
            },
        }

    # ── Stage 5: Audit History ───────────────────────────────────────

    def get_history(self) -> ImportHistoryResponse:
        """Return import execution & validation audit trail ordered newest-first."""
        with _IMPORT_LOCK:
            items: List[ImportHistoryItemSchema] = []
            for import_id in self._history_order:
                rec = self._staged[import_id]
                total_rows = sum(len(r) for r in rec.parsed_sheets.values())
                valid_rows = max(0, total_rows - len(rec.errors))
                items.append(
                    ImportHistoryItemSchema(
                        import_id=rec.import_id,
                        filename=rec.filename,
                        file_type=rec.file_type,
                        mode=rec.mode,
                        status=rec.status,
                        total_rows=total_rows,
                        valid_rows=valid_rows,
                        blocking_error_count=len(rec.errors),
                        warning_count=len(rec.warnings),
                        rows_inserted=rec.rows_inserted,
                        rows_updated=rec.rows_updated,
                        rows_deleted=rec.rows_deleted,
                        graph_refreshed=rec.graph_refreshed,
                        uploaded_at=rec.uploaded_at,
                        executed_at=rec.executed_at,
                        message=rec.message,
                    )
                )
            return ImportHistoryResponse(total=len(items), items=items)

    def _get_staged_or_raise(self, import_id: str) -> _StagedImportRecord:
        if import_id not in self._staged:
            raise KeyError(f"Import job '{import_id}' was not found.")
        return self._staged[import_id]


import_service = ImportService()

__all__ = ["ImportService", "import_service"]
