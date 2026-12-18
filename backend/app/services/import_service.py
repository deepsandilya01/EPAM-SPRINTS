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

from sqlalchemy import create_engine, delete, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import joinedload, selectinload
from sqlalchemy.pool import StaticPool

from backend.app.core.config import get_database_url
from backend.app.database.base import Base
from backend.app.database.connection import (
    DatabaseConfigError,
    DatabaseConnectionError,
)
from backend.app.database.import_persistence import (
    ImportDatasetPayload,
    ImportFindingInput,
    execute_transactional_import,
)
from backend.app.database.models import (
    BOM,
    BOMItem,
    Customer,
    Inventory,
    Material,
    Order,
    OrderLine,
    Product,
    ProductionUnit,
    StagedImport,
    Supplier,
    SupplierMaterial,
    Warehouse,
)
from backend.app.database.repositories.importing import (
    ImportAuditRepository,
    StagedImportRepository,
)
from backend.app.database.seeds.scenario_seeder import derive_customer_code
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


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_now_iso() -> str:
    return _utc_now().isoformat()


def _parse_iso_dt(raw: Optional[str]) -> Optional[datetime]:
    if not raw:
        return None
    return datetime.fromisoformat(raw)


class GraphRefreshAfterCommitError(RuntimeError):
    """Raised when a PostgreSQL import committed but post-commit graph refresh failed."""

    def __init__(self, message: str, *, import_id: Optional[str] = None) -> None:
        super().__init__(message)
        self.import_id = import_id


_JOB_TO_STAGED_STATUS: Dict[ImportJobStatus, str] = {
    ImportJobStatus.STAGED: "uploaded",
    ImportJobStatus.VALIDATED: "validated_valid",
    ImportJobStatus.VALIDATION_FAILED: "validated_invalid",
    ImportJobStatus.COMMITTED: "committed",
    ImportJobStatus.ROLLED_BACK: "failed",
    ImportJobStatus.FAILED: "failed",
}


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
        self._fixture_engine: Engine | None = None
        self._committed_store: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self._initialized_store = False

    @property
    def _staged(self) -> Dict[str, _StagedImportRecord]:
        """Read-only DB-backed view of staged import records (no in-memory staging cache)."""
        engine = self._resolve_db_engine()
        with session_scope(engine=engine) as session:
            rows = StagedImportRepository(session).list_recent(limit=500)
            return {row.import_code: self._orm_to_record(row) for row in rows}

    @property
    def _history_order(self) -> List[str]:
        """Read-only DB-backed list of staged import codes ordered newest-first."""
        engine = self._resolve_db_engine()
        with session_scope(engine=engine) as session:
            rows = StagedImportRepository(session).list_recent(limit=500)
            return [row.import_code for row in rows]

    def _uses_database(self) -> bool:
        """Return True when import staging, validation, and commits must use a relational DB."""
        return (
            self._db_engine is not None
            or getattr(self._graph_service, "_engine", None) is not None
            or bool(getattr(self._graph_service, "use_database", True))
        )

    def _get_or_create_fixture_engine(self) -> Engine:
        """Create an isolated in-memory SQLite engine ONLY when explicitly in fixture mode."""
        with _IMPORT_LOCK:
            if self._fixture_engine is None:
                engine = create_engine(
                    "sqlite+pysqlite:///:memory:",
                    connect_args={"check_same_thread": False},
                    poolclass=StaticPool,
                )
                Base.metadata.create_all(engine)
                self._fixture_engine = engine
            return self._fixture_engine

    def _resolve_db_engine(self) -> Engine | None:
        """Return Engine for persistence: explicit/PG in DB mode, isolated SQLite only in fixture mode."""
        explicit = self._db_engine or getattr(self._graph_service, "_engine", None)
        if explicit is not None:
            return explicit
        if getattr(self._graph_service, "use_database", True):
            return None
        return self._get_or_create_fixture_engine()

    @staticmethod
    def _empty_store_buckets() -> Dict[str, Dict[str, Dict[str, Any]]]:
        return {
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

    def _load_database_store_snapshot(self) -> Dict[str, Dict[str, Dict[str, Any]]]:
        """Build a canonical validation snapshot directly from PostgreSQL tables."""
        store = self._empty_store_buckets()
        engine = self._resolve_db_engine()
        with session_scope(engine=engine) as session:
            for sup in session.scalars(select(Supplier)).all():
                store["suppliers"][sup.supplier_code] = {
                    "id": sup.supplier_code,
                    "supplier_code": sup.supplier_code,
                    "supplier_id": sup.supplier_code,
                    "name": sup.name,
                    "label": sup.label,
                    "location": sup.location,
                    "recovery_lead_time_hours": sup.recovery_lead_time_hours,
                }
            for mat in session.scalars(select(Material)).all():
                store["parts"][mat.material_code] = {
                    "id": mat.material_code,
                    "material_code": mat.material_code,
                    "part_id": mat.material_code,
                    "name": mat.name,
                    "label": mat.label,
                    "stock_on_hand": mat.stock_on_hand,
                    "daily_consumption": mat.daily_consumption,
                    "initial_stock_units": mat.initial_stock_units,
                    "hourly_consumption_units": mat.hourly_consumption_units,
                }
            for prod in session.scalars(select(Product)).all():
                store["products"][prod.product_code] = {
                    "id": prod.product_code,
                    "product_code": prod.product_code,
                    "product_id": prod.product_code,
                    "name": prod.name,
                    "label": prod.label,
                }
            for cust in session.scalars(select(Customer)).all():
                store["customers"][cust.customer_code] = {
                    "id": cust.customer_code,
                    "customer_code": cust.customer_code,
                    "customer_id": cust.customer_code,
                    "name": cust.name,
                }
            for wh in session.scalars(select(Warehouse)).all():
                store["warehouses"][wh.warehouse_code] = {
                    "id": wh.warehouse_code,
                    "warehouse_code": wh.warehouse_code,
                    "warehouse_id": wh.warehouse_code,
                    "name": wh.name,
                    "location": wh.location,
                }
            for unit in session.scalars(select(ProductionUnit)).all():
                store["production_units"][unit.unit_code] = {
                    "id": unit.unit_code,
                    "unit_code": unit.unit_code,
                    "unit_id": unit.unit_code,
                    "name": unit.name,
                    "location": unit.location,
                    "capacity_per_hour": unit.capacity_per_hour,
                }
            orders_stmt = select(Order).options(
                joinedload(Order.customer),
                selectinload(Order.lines).joinedload(OrderLine.product),
            )
            for ord_obj in session.scalars(orders_stmt).unique().all():
                first_line = ord_obj.lines[0] if ord_obj.lines else None
                prod_code = first_line.product.product_code if first_line and first_line.product else None
                total_qty = sum(int(line.quantity) for line in ord_obj.lines)
                store["orders"][ord_obj.order_code] = {
                    "id": ord_obj.order_code,
                    "order_code": ord_obj.order_code,
                    "order_id": ord_obj.order_code,
                    "product_id": prod_code,
                    "quantity": total_qty,
                    "customer": ord_obj.customer.name if ord_obj.customer else None,
                    "customer_code": ord_obj.customer.customer_code if ord_obj.customer else None,
                    "delivery_deadline_hours": ord_obj.delivery_deadline_hours,
                }
            lines_stmt = select(OrderLine).options(
                joinedload(OrderLine.order),
                joinedload(OrderLine.product),
            )
            for line in session.scalars(lines_stmt).unique().all():
                store["order_lines"][line.order_line_code] = {
                    "id": line.order_line_code,
                    "order_line_code": line.order_line_code,
                    "order_code": line.order.order_code if line.order else None,
                    "product_code": line.product.product_code if line.product else None,
                    "quantity": line.quantity,
                }
            sm_stmt = select(SupplierMaterial).options(
                joinedload(SupplierMaterial.supplier),
                joinedload(SupplierMaterial.material),
            )
            for link in session.scalars(sm_stmt).unique().all():
                sup_code = link.supplier.supplier_code
                mat_code = link.material.material_code
                key = f"{sup_code}->{mat_code}"
                store["supplies"][key] = {
                    "id": key,
                    "supplier_code": sup_code,
                    "supplier_id": sup_code,
                    "from_supplier": sup_code,
                    "source": sup_code,
                    "material_code": mat_code,
                    "part_id": mat_code,
                    "to_part": mat_code,
                    "target": mat_code,
                    "lead_time_hours": link.lead_time_hours,
                    "max_capacity_units_per_day": link.max_capacity_units_per_day,
                    "unit_cost": float(link.unit_cost) if link.unit_cost is not None else None,
                }
            bi_stmt = (
                select(BOMItem)
                .join(BOM, BOMItem.bom_id == BOM.id)
                .where(BOM.is_active.is_(True))
                .options(
                    joinedload(BOMItem.bom).joinedload(BOM.product),
                    joinedload(BOMItem.material),
                )
            )
            for bi in session.scalars(bi_stmt).unique().all():
                mat_code = bi.material.material_code
                prod_code = bi.bom.product.product_code
                key = f"{mat_code}->{prod_code}"
                store["bom"][key] = {
                    "id": key,
                    "material_code": mat_code,
                    "part_id": mat_code,
                    "from_part": mat_code,
                    "source": mat_code,
                    "product_code": prod_code,
                    "product_id": prod_code,
                    "to_product": prod_code,
                    "target": prod_code,
                    "quantity_per_unit": bi.quantity_per_unit,
                }
            inv_stmt = select(Inventory).options(
                joinedload(Inventory.warehouse),
                joinedload(Inventory.material),
                joinedload(Inventory.product),
            )
            for inv in session.scalars(inv_stmt).unique().all():
                wh_code = inv.warehouse.warehouse_code if inv.warehouse else str(inv.warehouse_id)
                item_code = (
                    inv.material.material_code
                    if inv.material is not None
                    else (inv.product.product_code if inv.product is not None else str(inv.id))
                )
                key = f"{wh_code}:{item_code}"
                store["inventory"][key] = {
                    "id": key,
                    "warehouse_code": wh_code,
                    "material_code": inv.material.material_code if inv.material else None,
                    "product_code": inv.product.product_code if inv.product else None,
                    "physical_qty": inv.physical_qty,
                }
        return store

    def _get_validation_store(self) -> Dict[str, Dict[str, Dict[str, Any]]]:
        """Return authoritative committed entity state for validation and preview summaries."""
        if self._uses_database():
            return self._load_database_store_snapshot()
        self._ensure_store_initialized()
        return self._committed_store

    def _ensure_store_initialized(self) -> None:
        """Seed fixture committed store ONLY when explicitly operating in non-DB fixture mode."""
        if self._uses_database():
            return
        if self._initialized_store:
            return
        scenario = self._graph_service.get_scenario_data()
        store = self._empty_store_buckets()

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
        """Reset import store state back to the authoritative baseline."""
        with _IMPORT_LOCK:
            if self._uses_database():
                self._graph_service.refresh_from_database()
                if self._graph_service is service_instance:
                    from backend.app.services.simulation_service import simulation_service

                    simulation_service.reset_to_baseline()
                return

            self._initialized_store = False
            self._ensure_store_initialized()
            if self._fixture_engine is not None:
                with session_scope(engine=self._fixture_engine) as session:
                    session.execute(delete(StagedImport))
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
        uploaded_dt = _utc_now()
        uploaded_at = uploaded_dt.isoformat()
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
            engine = self._resolve_db_engine()
            with session_scope(engine=engine) as session:
                staged_row = StagedImport(
                    import_code=import_id,
                    source_filename=filename,
                    file_format=ext,
                    entity_type=entity_type,
                    status=_JOB_TO_STAGED_STATUS[ImportJobStatus.STAGED],
                    import_mode=None,
                    rows_inserted=0,
                    rows_updated=0,
                    rows_deleted=0,
                    graph_refreshed=False,
                    import_job_id=None,
                    sheet_headers_json=sheet_headers,
                    parsed_sheets_json=parsed_sheets,
                    sheet_display_names_json=display_names,
                    errors_json=[],
                    warnings_json=[],
                    entity_summaries_json=[],
                    message=record.message,
                    uploaded_at=uploaded_dt,
                )
                StagedImportRepository(session).create_staged(staged_row)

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
        """Run blocking and warning checks against a staged import job using live DB state."""
        with _IMPORT_LOCK:
            record = self._get_staged_or_raise(import_id)
            if record.status == ImportJobStatus.COMMITTED:
                raise ValueError(
                    f"Import '{import_id}' has already been committed and cannot be re-executed."
                )
            committed_store = self._get_validation_store()

            delegated_issues = self._try_delegated_validator(record, committed_store)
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
                errors, warnings = self._validate_record(record, committed_store)

            record.errors = errors
            record.warnings = warnings
            record.validated_at = _utc_now_iso()

            is_valid = len(errors) == 0
            can_execute = is_valid and (not strict_warnings or len(warnings) == 0)
            record.status = ImportJobStatus.VALIDATED if is_valid else ImportJobStatus.VALIDATION_FAILED
            record.entity_summaries = self._build_entity_summaries(record, committed_store)
            record.message = (
                f"Validation passed with {len(warnings)} warning(s)."
                if is_valid
                else f"Validation failed with {len(errors)} blocking error(s) and {len(warnings)} warning(s)."
            )

            self._persist_staged_update(record)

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
        committed_store: Dict[str, Dict[str, Dict[str, Any]]],
    ) -> Optional[Tuple[List[ImportIssueSchema], List[ImportIssueSchema]]]:
        try:
            validator_mod = importlib.import_module("backend.app.domain.importing.validator")
            validate_fn = getattr(validator_mod, "validate_import_sheets", None)
            if callable(validate_fn):
                res = validate_fn(record.parsed_sheets, committed_store=committed_store)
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
        committed_store: Dict[str, Dict[str, Dict[str, Any]]],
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
        known_products = incoming_ids.get("products", set()) | set(committed_store.get("products", {}).keys())
        known_parts = incoming_ids.get("parts", set()) | set(committed_store.get("parts", {}).keys())
        known_suppliers = incoming_ids.get("suppliers", set()) | set(committed_store.get("suppliers", {}).keys())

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

    def _build_entity_summaries(
        self,
        record: _StagedImportRecord,
        committed_store: Dict[str, Dict[str, Dict[str, Any]]],
    ) -> List[ImportEntitySummarySchema]:
        summaries: List[ImportEntitySummarySchema] = []
        for entity_type, rows in record.parsed_sheets.items():
            existing = committed_store.get(entity_type, {})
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
                record = self._get_staged_or_raise(import_id)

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
                record = self._get_staged_or_raise(import_id)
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

            if record.status == ImportJobStatus.STAGED:
                self.validate_import(import_id)
                record = self._get_staged_or_raise(import_id)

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

            if self._uses_database():
                return self._execute_import_database(record, payload)
            return self._execute_import_fixture(record, payload)

    def _execute_import_database(
        self,
        record: _StagedImportRecord,
        payload: ImportExecuteRequest,
    ) -> ImportExecuteResponse:
        """Transactional PostgreSQL persistence followed safely by GraphService refresh."""
        rows_inserted = 0
        rows_updated = 0
        rows_deleted = 0
        executed_iso = _utc_now_iso()

        try:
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
                engine=self._resolve_db_engine(),
            )
            if not db_result.committed:
                raise RuntimeError(
                    db_result.error_message or "PostgreSQL import transaction failed and was rolled back."
                )

            record.db_job_id = db_result.import_job_id
            rows_inserted = int(db_result.inserted_count)
            rows_updated = int(db_result.updated_count)
            rows_deleted = int(db_result.deleted_count)
        except Exception as exc:
            record.mode = payload.mode
            record.status = ImportJobStatus.ROLLED_BACK
            record.graph_refreshed = False
            record.executed_at = executed_iso
            record.message = f"Transaction rolled back due to {type(exc).__name__}: {exc}"
            self._persist_staged_update(record)
            logger.exception("Import transaction failed for %s; database state rolled back.", record.import_id)
            raise RuntimeError(f"Import execution failed and was rolled back: {exc}") from exc

        # Database commit already succeeded; record COMMITTED state prior to graph refresh
        record.mode = payload.mode
        record.status = ImportJobStatus.COMMITTED
        record.rows_inserted = rows_inserted
        record.rows_updated = rows_updated
        record.rows_deleted = rows_deleted
        record.graph_refreshed = False
        record.executed_at = executed_iso
        record.message = (
            f"Database committed via {payload.mode.value} ({rows_inserted} inserted, "
            f"{rows_updated} updated, {rows_deleted} deleted); refreshing graph."
        )
        self._persist_staged_update(record)

        try:
            graph_refreshed, node_count, edge_count = self._refresh_graph_after_commit(db_persisted=True)
        except Exception as exc:
            record.graph_refreshed = False
            record.message = (
                f"Database committed via {payload.mode.value} ({rows_inserted} inserted, "
                f"{rows_updated} updated, {rows_deleted} deleted), but post-commit graph refresh failed: {exc}"
            )
            self._persist_staged_update(record)
            logger.exception(
                "Post-commit graph refresh failed for committed import %s; DB commit preserved.",
                record.import_id,
            )
            raise GraphRefreshAfterCommitError(
                f"Database commit succeeded, but graph refresh failed (committed data preserved): {exc}",
                import_id=record.import_id,
            ) from exc

        record.graph_refreshed = graph_refreshed
        record.message = (
            f"Committed via {payload.mode.value}: {rows_inserted} inserted, "
            f"{rows_updated} updated, {rows_deleted} deleted."
        )
        self._persist_staged_update(record)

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

    def _execute_import_fixture(
        self,
        record: _StagedImportRecord,
        payload: ImportExecuteRequest,
    ) -> ImportExecuteResponse:
        """Fixture-mode Replace/Update execution against the isolated fixture store."""
        self._ensure_store_initialized()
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
            self._persist_staged_update(record)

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
            self._persist_staged_update(record)
            logger.exception("Import transaction failed for %s; state rolled back.", record.import_id)
            raise RuntimeError(f"Import execution failed and was rolled back: {exc}") from exc

    def cancel_import(self, import_id: str) -> StagedImport:
        """Cancel a non-committed staged import in PostgreSQL."""
        with _IMPORT_LOCK:
            engine = self._resolve_db_engine()
            with session_scope(engine=engine) as session:
                repo = StagedImportRepository(session)
                staged_row = repo.get_by_import_code(import_id)
                if staged_row is None:
                    raise KeyError(f"Import job '{import_id}' was not found.")
                if staged_row.status == "committed":
                    raise ValueError(
                        f"Import '{import_id}' has already been committed and cannot be cancelled."
                    )
                staged_row.status = "failed"
                staged_row.message = f"Import '{import_id}' was cancelled."
                repo.save(staged_row)
                return staged_row

    def retry_graph_refresh(self, import_id: str) -> ImportExecuteResponse:
        """Retry GraphService refresh for an already-committed DB import without re-committing."""
        with _IMPORT_LOCK:
            record = self._get_staged_or_raise(import_id)
            if record.status != ImportJobStatus.COMMITTED:
                raise ValueError(
                    f"Import '{import_id}' must be in COMMITTED state before retrying graph refresh."
                )
            graph_refreshed, node_count, edge_count = self._refresh_graph_after_commit(
                db_persisted=self._uses_database()
            )
            record.graph_refreshed = graph_refreshed
            record.message = (
                f"Committed via {(record.mode or ImportMode.UPDATE).value}: "
                f"{record.rows_inserted} inserted, {record.rows_updated} updated, "
                f"{record.rows_deleted} deleted."
            )
            self._persist_staged_update(record)
            return ImportExecuteResponse(
                import_id=record.import_id,
                status=record.status,
                mode=record.mode or ImportMode.UPDATE,
                committed=True,
                rolled_back=False,
                rows_inserted=record.rows_inserted,
                rows_updated=record.rows_updated,
                rows_deleted=record.rows_deleted,
                graph_refreshed=graph_refreshed,
                graph_node_count=node_count,
                graph_edge_count=edge_count,
                executed_at=record.executed_at or _utc_now_iso(),
                message=record.message,
            )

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
        seen_customer_codes = {str(c.get("customer_code") or "").strip() for c in customers if c.get("customer_code")}
        seen_customer_names = {str(c.get("name") or "").strip() for c in customers if c.get("name")}
        warehouses = [
            {**row, "warehouse_code": row.get("warehouse_code") or row.get("warehouse_id") or row.get("id")}
            for row in source.get("warehouses", [])
        ]
        production_units = [
            {**row, "unit_code": row.get("unit_code") or row.get("unit_id") or row.get("production_unit_id") or row.get("id")}
            for row in source.get("production_units", [])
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
        explicit_line_orders = {str(ol.get("order_code") or "").strip() for ol in order_lines if ol.get("order_code")}

        orders: List[Dict[str, Any]] = []
        for row in source.get("orders", []):
            ord_code = str(row.get("order_code") or row.get("order_id") or row.get("id") or "").strip()
            cust_name = str(row.get("customer_name") or row.get("customer") or "").strip()
            cust_code = str(row.get("customer_code") or "").strip()
            if cust_name and not cust_code:
                cust_code = derive_customer_code(cust_name)
                if cust_code not in seen_customer_codes and cust_name not in seen_customer_names:
                    customers.append({"customer_code": cust_code, "name": cust_name})
                    seen_customer_codes.add(cust_code)
                    seen_customer_names.add(cust_name)
            ord_entry = {
                **row,
                "order_code": ord_code,
                "deadline_date": row.get("deadline_date") or row.get("deadline"),
            }
            if cust_code:
                ord_entry["customer_code"] = cust_code
            if cust_name:
                ord_entry["customer_name"] = cust_name
            orders.append(ord_entry)

            prod_code = str(row.get("product_code") or row.get("product_id") or "").strip()
            if ord_code and prod_code and ord_code not in explicit_line_orders and row.get("quantity") is not None:
                order_lines.append(
                    {
                        "order_line_code": f"{ord_code}-L01",
                        "order_code": ord_code,
                        "product_code": prod_code,
                        "line_number": 1,
                        "quantity": int(float(row["quantity"])),
                    }
                )
                explicit_line_orders.add(ord_code)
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

    def _refresh_graph_after_commit(self, *, db_persisted: bool = False) -> Tuple[bool, int, int]:
        """Rebuild and swap the active NetworkX graph after commit."""
        if db_persisted and (
            getattr(self._graph_service, "use_database", False)
            or getattr(self._graph_service, "_engine", None) is not None
        ):
            self._graph_service.refresh_from_database()
            g = self._graph_service.get_graph()
            if self._graph_service is service_instance:
                from backend.app.services.simulation_service import simulation_service

                simulation_service.reset_to_baseline()
            return True, g.number_of_nodes(), g.number_of_edges()

        if db_persisted:
            snap = self._load_database_store_snapshot()
            raw_payload = self._build_raw_graph_dict(store=snap)
        else:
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

    def _build_raw_graph_dict(
        self, store: Optional[Dict[str, Dict[str, Dict[str, Any]]]] = None
    ) -> Dict[str, Any]:
        source = store if store is not None else self._committed_store
        orders = list(source.get("orders", {}).values())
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
                "suppliers": list(source.get("suppliers", {}).values()),
                "parts": list(source.get("parts", {}).values()),
                "products": list(source.get("products", {}).values()),
                "orders": orders,
            },
            "edges": {
                "supplies": list(source.get("supplies", {}).values()),
                "used_in": list(source.get("bom", {}).values()),
                "fulfills": fulfills,
            },
        }

    def get_history(self) -> ImportHistoryResponse:
        """Return import execution & validation audit trail ordered newest-first from database."""
        with _IMPORT_LOCK:
            items: List[ImportHistoryItemSchema] = []
            seen_db_ids: set[str] = set()
            engine = self._resolve_db_engine()

            with session_scope(engine=engine) as db_session:
                staged_rows = StagedImportRepository(db_session).list_recent(limit=50)
                for row in staged_rows:
                    rec = self._orm_to_record(row)
                    if rec.db_job_id:
                        seen_db_ids.add(rec.db_job_id)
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

                if self._db_engine is not None or getattr(self._graph_service, "_engine", None) is not None or get_database_url():
                    try:
                        status_map = {
                            "completed": ImportJobStatus.COMMITTED,
                            "rolled_back": ImportJobStatus.ROLLED_BACK,
                            "failed": ImportJobStatus.VALIDATION_FAILED,
                        }
                        mode_map = {
                            "replace": ImportMode.REPLACE,
                            "update": ImportMode.UPDATE,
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
                            "Unable to query PostgreSQL import history (%s); returning staged history only.",
                            type(exc).__name__,
                        )

            return ImportHistoryResponse(total=len(items), items=items)

    def _orm_to_record(self, row: StagedImport) -> _StagedImportRecord:
        db_status = (row.status or "uploaded").lower()
        if db_status == "uploaded":
            job_status = ImportJobStatus.STAGED
        elif db_status == "validated_valid":
            job_status = ImportJobStatus.VALIDATED
        elif db_status == "validated_invalid":
            job_status = ImportJobStatus.VALIDATION_FAILED
        elif db_status == "committed":
            job_status = ImportJobStatus.COMMITTED
        elif "rolled back" in (row.message or "").lower():
            job_status = ImportJobStatus.ROLLED_BACK
        else:
            job_status = ImportJobStatus.FAILED

        mode_val = ImportMode(row.import_mode.upper()) if row.import_mode else None
        return _StagedImportRecord(
            import_id=row.import_code,
            filename=row.source_filename,
            file_type=row.file_format,
            file_size_bytes=0,
            status=job_status,
            uploaded_at=row.uploaded_at.isoformat() if row.uploaded_at else _utc_now_iso(),
            sheet_headers=dict(row.sheet_headers_json or {}),
            parsed_sheets=dict(row.parsed_sheets_json or {}),
            sheet_display_names=dict(row.sheet_display_names_json or {}),
            errors=[ImportIssueSchema.model_validate(item) for item in (row.errors_json or [])],
            warnings=[ImportIssueSchema.model_validate(item) for item in (row.warnings_json or [])],
            entity_summaries=[
                ImportEntitySummarySchema.model_validate(item)
                for item in (row.entity_summaries_json or [])
            ],
            validated_at=row.validated_at.isoformat() if row.validated_at else None,
            executed_at=row.executed_at.isoformat() if row.executed_at else None,
            mode=mode_val,
            rows_inserted=int(row.rows_inserted),
            rows_updated=int(row.rows_updated),
            rows_deleted=int(row.rows_deleted),
            graph_refreshed=bool(row.graph_refreshed),
            db_job_id=str(row.import_job_id) if row.import_job_id else None,
            message=row.message or "",
        )

    def _persist_staged_update(self, record: _StagedImportRecord) -> None:
        engine = self._resolve_db_engine()
        with session_scope(engine=engine) as session:
            repo = StagedImportRepository(session)
            row = repo.get_by_import_code(record.import_id)
            if row is None:
                raise KeyError(f"Import job '{record.import_id}' was not found.")
            row.status = _JOB_TO_STAGED_STATUS[record.status]
            row.import_mode = record.mode.value.lower() if record.mode is not None else None
            row.rows_inserted = int(record.rows_inserted)
            row.rows_updated = int(record.rows_updated)
            row.rows_deleted = int(record.rows_deleted)
            row.graph_refreshed = bool(record.graph_refreshed)
            row.import_job_id = uuid.UUID(record.db_job_id) if record.db_job_id else None
            row.errors_json = [item.model_dump(mode="json") for item in record.errors]
            row.warnings_json = [item.model_dump(mode="json") for item in record.warnings]
            row.entity_summaries_json = [
                item.model_dump(mode="json") for item in record.entity_summaries
            ]
            row.validated_at = _parse_iso_dt(record.validated_at)
            row.executed_at = _parse_iso_dt(record.executed_at)
            row.message = record.message
            repo.save(row)

    def _get_staged_or_raise(self, import_id: str) -> _StagedImportRecord:
        engine = self._resolve_db_engine()
        with session_scope(engine=engine) as session:
            row = StagedImportRepository(session).get_by_import_code(import_id)
            if row is None:
                raise KeyError(f"Import job '{import_id}' was not found.")
            return self._orm_to_record(row)


import_service = ImportService()

__all__ = ["GraphRefreshAfterCommitError", "ImportService", "import_service"]
