"""
Sprint: 3
File: backend/app/models/importing.py

Primary Owner: Aadee
Role: Data Validation & NetworkX Graph Integration

Purpose:
Domain-level Pydantic models for Sprint 3 CSV/XLSX import validation,
preview summaries, and post-commit execution results.
"""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from backend.app.schemas.importing import (
    ImportEntitySummarySchema,
    ImportErrorSeverity,
    ImportIssueSchema,
    ImportJobStatus,
    ImportMode,
)

# Domain alias aligned with ImportIssueSchema used across API and service layers
ImportValidationError = ImportIssueSchema


class ImportPreviewSummary(BaseModel):
    """Structured preview summary produced by the validation layer before commit."""

    model_config = ConfigDict(populate_by_name=True)

    import_id: str = ""
    filename: str = ""
    can_execute: bool
    total_incoming_rows: int = Field(ge=0)
    valid_rows: int = Field(ge=0)
    blocking_error_count: int = Field(ge=0)
    warning_count: int = Field(ge=0)
    entities: List[ImportEntitySummarySchema] = Field(default_factory=list)
    errors: List[ImportValidationError] = Field(default_factory=list)
    warnings: List[ImportValidationError] = Field(default_factory=list)


class ImportExecutionResult(BaseModel):
    """Outcome summary after an import execution attempt and graph refresh check."""

    model_config = ConfigDict(populate_by_name=True)

    import_id: str = ""
    mode: ImportMode
    status: ImportJobStatus
    committed: bool = False
    graph_refreshed: bool = False
    graph_node_count: int = Field(default=0, ge=0)
    graph_edge_count: int = Field(default=0, ge=0)
    rows_inserted: int = Field(default=0, ge=0)
    rows_updated: int = Field(default=0, ge=0)
    rows_deleted: int = Field(default=0, ge=0)
    message: Optional[str] = None


__all__ = [
    "ImportMode",
    "ImportJobStatus",
    "ImportErrorSeverity",
    "ImportValidationError",
    "ImportIssueSchema",
    "ImportEntitySummarySchema",
    "ImportPreviewSummary",
    "ImportExecutionResult",
]
