"""
Project: RE:Flow
Sprint: 3
File: backend/app/schemas/importing.py

Primary Owner: Ansh
Role: Backend API Development & Service Orchestration Lead

Purpose:
Pydantic v2 request and response schemas for CSV / XLSX supply-chain data import:
upload staging, blocking vs warning validation, impact preview, transactional execution
(Replace / Update), import history, and error reporting.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ImportMode(str, Enum):
    """Supported transactional execution modes for validated imports."""

    REPLACE = "REPLACE"
    UPDATE = "UPDATE"


class ImportJobStatus(str, Enum):
    """Lifecycle states of a staged import job."""

    STAGED = "STAGED"
    VALIDATED = "VALIDATED"
    VALIDATION_FAILED = "VALIDATION_FAILED"
    COMMITTED = "COMMITTED"
    ROLLED_BACK = "ROLLED_BACK"
    FAILED = "FAILED"


class ImportErrorSeverity(str, Enum):
    """Blocking errors prevent commit; warnings allow commit after review."""

    BLOCKING = "BLOCKING"
    WARNING = "WARNING"


class ImportIssueSchema(BaseModel):
    """Structured row/sheet validation error or operational warning."""

    model_config = ConfigDict(populate_by_name=True)

    row_number: Optional[int] = Field(default=None, description="1-based row number in CSV/sheet")
    sheet_name: str = Field(default="default", description="CSV entity sheet or XLSX worksheet name")
    entity_type: Optional[str] = Field(default=None, description="Normalized entity type (e.g. 'suppliers', 'parts')")
    field: Optional[str] = Field(default=None, description="Offending column or attribute name")
    entity_id: Optional[str] = Field(default=None, description="Stable business identifier if available")
    code: str = Field(..., description="Machine-readable error/warning code")
    category: str = Field(
        default="field",
        description="Validation category: file | field | uniqueness | relationship | cross_file | business_rule",
    )
    severity: ImportErrorSeverity = Field(default=ImportErrorSeverity.BLOCKING)
    message: str = Field(..., description="Human-readable explanation")


class ImportUploadResponse(BaseModel):
    """Response payload after staging an uploaded CSV or XLSX file."""

    model_config = ConfigDict(populate_by_name=True)

    import_id: str
    filename: str
    file_type: str = Field(description="Detected file extension: csv | xlsx")
    file_size_bytes: int = Field(ge=0)
    status: ImportJobStatus
    detected_sheets: List[str] = Field(default_factory=list)
    row_counts_by_sheet: Dict[str, int] = Field(default_factory=dict)
    uploaded_at: str
    message: str


class ImportValidateRequest(BaseModel):
    """Optional JSON body for POST /api/import/validate."""

    model_config = ConfigDict(populate_by_name=True)

    import_id: str = Field(..., description="Staged import identifier returned by /api/import/upload")
    strict_warnings: bool = Field(
        default=False,
        description="If True, non-blocking warnings also mark can_execute=False",
    )


class ImportValidateResponse(BaseModel):
    """Validation outcome distinguishing blocking errors from non-blocking warnings."""

    model_config = ConfigDict(populate_by_name=True)

    import_id: str
    status: ImportJobStatus
    is_valid: bool
    can_execute: bool
    blocking_error_count: int = Field(ge=0)
    warning_count: int = Field(ge=0)
    errors: List[ImportIssueSchema] = Field(default_factory=list)
    warnings: List[ImportIssueSchema] = Field(default_factory=list)
    validated_at: str
    message: str


class ImportEntitySummarySchema(BaseModel):
    """Per-entity proposed impact breakdown shown during import preview."""

    model_config = ConfigDict(populate_by_name=True)

    entity_type: str
    sheet_name: str
    incoming_rows: int = Field(ge=0)
    valid_rows: int = Field(ge=0)
    inserts: int = Field(default=0, ge=0)
    updates: int = Field(default=0, ge=0)
    deletes_on_replace: int = Field(default=0, ge=0)
    blocking_errors: int = Field(default=0, ge=0)
    warnings: int = Field(default=0, ge=0)


class ImportPreviewResponse(BaseModel):
    """Complete preview payload shown before transactional commit."""

    model_config = ConfigDict(populate_by_name=True)

    import_id: str
    filename: str
    status: ImportJobStatus
    can_execute: bool
    supported_modes: List[ImportMode] = Field(
        default_factory=lambda: [ImportMode.UPDATE, ImportMode.REPLACE]
    )
    replace_requires_confirmation: bool = True
    total_incoming_rows: int = Field(ge=0)
    valid_rows: int = Field(ge=0)
    blocking_error_count: int = Field(ge=0)
    warning_count: int = Field(ge=0)
    entities: List[ImportEntitySummarySchema] = Field(default_factory=list)
    errors: List[ImportIssueSchema] = Field(default_factory=list)
    warnings: List[ImportIssueSchema] = Field(default_factory=list)
    sample_rows: Dict[str, List[Dict[str, Any]]] = Field(default_factory=dict)
    message: str


class ImportExecuteRequest(BaseModel):
    """Execution parameters for committing a validated import."""

    model_config = ConfigDict(populate_by_name=True)

    mode: ImportMode = Field(
        default=ImportMode.UPDATE,
        description="UPDATE performs idempotent upsert by stable ID; REPLACE overwrites selected scope",
    )
    replace_scope: List[str] = Field(
        default_factory=list,
        description="Entity scopes affected when mode=REPLACE (e.g. ['ALL'] or ['Suppliers', 'Materials'])",
    )
    confirm_replace: bool = Field(
        default=False,
        description="Must be True to execute a destructive REPLACE operation",
    )


class ImportExecuteResponse(BaseModel):
    """Transactional execution summary including post-commit NetworkX graph refresh status."""

    model_config = ConfigDict(populate_by_name=True)

    import_id: str
    status: ImportJobStatus
    mode: ImportMode
    committed: bool
    rolled_back: bool = False
    rows_inserted: int = Field(ge=0)
    rows_updated: int = Field(ge=0)
    rows_deleted: int = Field(ge=0)
    graph_refreshed: bool
    graph_node_count: int = Field(ge=0)
    graph_edge_count: int = Field(ge=0)
    executed_at: str
    message: str


class ImportHistoryItemSchema(BaseModel):
    """Audit log entry summarizing an uploaded/executed import job."""

    model_config = ConfigDict(populate_by_name=True)

    import_id: str
    filename: str
    file_type: str
    mode: Optional[ImportMode] = None
    status: ImportJobStatus
    total_rows: int = Field(ge=0)
    valid_rows: int = Field(ge=0)
    blocking_error_count: int = Field(ge=0)
    warning_count: int = Field(ge=0)
    rows_inserted: int = Field(default=0, ge=0)
    rows_updated: int = Field(default=0, ge=0)
    rows_deleted: int = Field(default=0, ge=0)
    graph_refreshed: bool = False
    uploaded_at: str
    executed_at: Optional[str] = None
    message: str = ""


class ImportHistoryResponse(BaseModel):
    """Paginated/listed audit trail for /api/import/history."""

    model_config = ConfigDict(populate_by_name=True)

    total: int = Field(ge=0)
    items: List[ImportHistoryItemSchema] = Field(default_factory=list)


class ImportErrorsResponse(BaseModel):
    """Detailed validation errors & warnings for /api/import/{id}/errors."""

    model_config = ConfigDict(populate_by_name=True)

    import_id: str
    status: ImportJobStatus
    blocking_error_count: int = Field(ge=0)
    warning_count: int = Field(ge=0)
    errors: List[ImportIssueSchema] = Field(default_factory=list)
    warnings: List[ImportIssueSchema] = Field(default_factory=list)


__all__ = [
    "ImportMode",
    "ImportJobStatus",
    "ImportErrorSeverity",
    "ImportIssueSchema",
    "ImportUploadResponse",
    "ImportValidateRequest",
    "ImportValidateResponse",
    "ImportEntitySummarySchema",
    "ImportPreviewResponse",
    "ImportExecuteRequest",
    "ImportExecuteResponse",
    "ImportHistoryItemSchema",
    "ImportHistoryResponse",
    "ImportErrorsResponse",
]
