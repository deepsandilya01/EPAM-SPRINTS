"""Orchestrates CSV and XLSX supply-chain data imports:
staging, validation, impact preview, transactional Replace/Update persistence,
audit history, and post-commit NetworkX graph refresh.
"""

from __future__ import annotations

import copy
import importlib
import logging
import pathlib
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from backend.app.core.config import get_database_url
from backend.app.data.loader import load_scenario_dataset
from backend.app.database.connection import (
    DatabaseConfigError,
    DatabaseConnectionError,
)
from backend.app.database.import_persistence import (
    ImportDatasetPayload,
    ImportFindingInput,
    execute_transactional_import,
)
from backend.app.database.repositories.importing import ImportAuditRepository
from backend.app.database.session import session_scope
from backend.app.domain.graph.builder import build_graph
from backend.app.domain.importing.parser import (
    MAX_UPLOAD_BYTES,
    NUMERIC_NON_NEGATIVE_FIELDS,
    REQUIRED_COLUMNS,
    canonicalize_sheet_name,
    parse_import_bytes,
    to_float,
)
from backend.app.domain.importing.validator import (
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

_IMPORT_LOCK = threading.RLock()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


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
    db_job_id: Optional[str] = None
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
        """Seed initial committed entity store lazily from active GraphService (PostgreSQL or JSON)."""
        if self._initialized_store:
            return
        try:
            scenario = self._graph_service.get_scenario_data()
        except Exception:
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

    def upload_file(
        self,
        filename: str,
        raw_bytes: bytes,
        entity_type: Optional[str] = None,
    ) -> ImportUploadResponse:
        """Stage and parse an uploaded CSV or XLSX file without modifying active DB or graph state."""
        filename = pathlib.PurePosixPath(filename.replace("\\", "/")).name.strip()
        if not filename:
            raise ValueError("Uploaded file must include a valid filename.")

        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if ext not in ("csv", "xlsx"):
            raise ValueError(f"Unsupported file type '.{ext}'. Only .csv and .xlsx files are accepted.")

        if not raw_bytes:
            raise ValueError("Uploaded file is empty.")

        if len(raw_bytes) > MAX_UPLOAD_BYTES:
            raise ValueError(f"File exceeds maximum allowed size of {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")

        parsed_sheets, sheet_headers, display_names = parse_import_bytes(
            filename=filename,
            content=raw_bytes,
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
            validator_mod = importlib.import_module("backend.app.domain.importing.validator")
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

                for field_name in NUMERIC_NON_NEGATIVE_FIELDS:
                    if field_name in row and row[field_name] is not None:
                        try:
                            num = to_float(row[field_name])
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
                        "ALL" if s.strip().upper() == "ALL" else (canonicalize_sheet_name(s) or s.strip().lower())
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

                db_persisted = self._persist_to_db_if_configured(record, payload, self._committed_store)

                # Refresh NetworkX graph ONLY after transaction commits cleanly (IMP-11)
                graph_refreshed, node_count, edge_count = self._refresh_graph_after_commit()
                if db_persisted and hasattr(self._graph_service, "data_source"):
                    self._graph_service.data_source = "postgresql"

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
                record.message = f"Transaction rolled back due to {type(exc).__name__}."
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
        elif entity_type == "supplies":
            src = rec.get("source") or rec.get("from_supplier") or rec.get("supplier_code") or rec.get("supplier_id")
            tgt = rec.get("target") or rec.get("to_part") or rec.get("material_code") or rec.get("part_id") or rec.get("material_id")
            if src:
                rec.setdefault("source", str(src))
                rec.setdefault("from_supplier", str(src))
                rec.setdefault("supplier_id", str(src))
            if tgt:
                rec.setdefault("target", str(tgt))
                rec.setdefault("to_part", str(tgt))
                rec.setdefault("part_id", str(tgt))
            rec.setdefault("relation", "SUPPLIES")
        elif entity_type == "bom":
            src = rec.get("source") or rec.get("from_part") or rec.get("material_code") or rec.get("part_id") or rec.get("material_id")
            tgt = rec.get("target") or rec.get("to_product") or rec.get("product_code") or rec.get("product_id")
            if src:
                rec.setdefault("source", str(src))
                rec.setdefault("from_part", str(src))
                rec.setdefault("part_id", str(src))
            if tgt:
                rec.setdefault("target", str(tgt))
                rec.setdefault("to_product", str(tgt))
                rec.setdefault("product_id", str(tgt))
            rec.setdefault("relation", "USED_IN")
        for field_name in NUMERIC_NON_NEGATIVE_FIELDS:
            if field_name in rec and rec[field_name] is not None:
                rec[field_name] = to_float(rec[field_name])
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
    ) -> bool:
        """Persist committed import records to PostgreSQL when database is configured.

        Returns True when committed to PostgreSQL, False when running in JSON/in-memory mode.
        Raises RuntimeError if PostgreSQL execution rolls back so caller rolls back cleanly.
        """
        if self._db_engine is None and not get_database_url():
            return False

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
        db_result = execute_transactional_import(
            payload=db_payload,
            dataset_scope=self._resolve_database_scope(payload),
            import_mode=payload.mode.value.lower(),
            confirm_replace=payload.confirm_replace,
            source_filename=record.filename,
            file_format=record.file_type,
            engine=self._db_engine,
        )
        if not db_result.committed:
            raise RuntimeError(
                db_result.error_message or "PostgreSQL import transaction failed and was rolled back."
            )
        record.db_job_id = db_result.import_job_id
        return True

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

            if self._db_engine is not None or get_database_url():
                try:
                    from sqlalchemy.exc import SQLAlchemyError

                    status_map = {
                        "completed": ImportJobStatus.COMMITTED,
                        "rolled_back": ImportJobStatus.ROLLED_BACK,
                        "failed": ImportJobStatus.VALIDATION_FAILED,
                    }
                    mode_map = {
                        "replace": ImportMode.REPLACE,
                        "update": ImportMode.UPDATE,
                    }
                    with session_scope(engine=self._db_engine) as db_session:
                        seen_db_ids = {
                            rec.db_job_id
                            for rec in self._staged.values()
                            if rec.db_job_id
                        }
                        db_jobs = ImportAuditRepository(db_session).list_jobs(limit=50)
                        for job in db_jobs:
                            if str(job.id) in seen_db_ids:
                                continue
                            summary = job.summary_json if isinstance(job.summary_json, dict) else {}
                            deleted_cnt = int(summary.get("deleted_count", 0) or 0)
                            uploaded_iso = (
                                job.started_at.isoformat()
                                if job.started_at
                                else (job.created_at.isoformat() if job.created_at else _utc_now_iso())
                            )
                            executed_iso = job.completed_at.isoformat() if job.completed_at else None
                            items.append(
                                ImportHistoryItemSchema(
                                    import_id=f"DB-{str(job.id)[:8].upper()}",
                                    filename=job.source_filename or f"{job.dataset_scope}-import",
                                    file_type=job.file_format or "db",
                                    mode=mode_map.get((job.import_mode or "").lower()),
                                    status=status_map.get((job.status or "").lower(), ImportJobStatus.STAGED),
                                    total_rows=job.total_rows,
                                    valid_rows=max(0, job.total_rows - job.failed_count),
                                    blocking_error_count=job.failed_count,
                                    warning_count=job.warning_count,
                                    rows_inserted=job.inserted_count,
                                    rows_updated=job.updated_count,
                                    rows_deleted=deleted_cnt,
                                    graph_refreshed=job.status == "completed",
                                    uploaded_at=uploaded_iso,
                                    executed_at=executed_iso,
                                    message=f"PostgreSQL {job.import_mode} ({job.dataset_scope}) — {job.status}.",
                                )
                            )
                except (DatabaseConfigError, DatabaseConnectionError, SQLAlchemyError) as exc:
                    logger.warning(
                        "Unable to query PostgreSQL import history (%s); returning session history only.",
                        type(exc).__name__,
                    )

            return ImportHistoryResponse(total=len(items), items=items)

    def _get_staged_or_raise(self, import_id: str) -> _StagedImportRecord:
        if import_id not in self._staged:
            raise KeyError(f"Import job '{import_id}' was not found.")
        return self._staged[import_id]


import_service = ImportService()

__all__ = ["ImportService", "import_service"]
