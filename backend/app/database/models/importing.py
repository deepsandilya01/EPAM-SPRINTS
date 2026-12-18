"""Import persistence audit ORM models: import_jobs and import_errors."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base
from backend.app.database.models.mixins import JSONVariant, TimestampMixin, new_uuid


class ImportJob(TimestampMixin, Base):
    """Execution audit record for CSV/XLSX/JSON Replace and Update imports."""

    __tablename__ = "import_jobs"
    __table_args__ = (
        CheckConstraint(
            "import_mode IN ('replace', 'update')",
            name="import_mode_valid",
        ),
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed', 'rolled_back')",
            name="status_valid",
        ),
        CheckConstraint(
            "file_format IS NULL OR file_format IN ('csv', 'xlsx', 'json')",
            name="file_format_valid",
        ),
        CheckConstraint("total_rows >= 0", name="total_rows_non_negative"),
        CheckConstraint("inserted_count >= 0", name="inserted_count_non_negative"),
        CheckConstraint("updated_count >= 0", name="updated_count_non_negative"),
        CheckConstraint("skipped_count >= 0", name="skipped_count_non_negative"),
        CheckConstraint("failed_count >= 0", name="failed_count_non_negative"),
        CheckConstraint("warning_count >= 0", name="warning_count_non_negative"),
        Index("ix_import_jobs_status", "status"),
        Index("ix_import_jobs_dataset_scope", "dataset_scope"),
        Index("ix_import_jobs_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=new_uuid
    )
    dataset_scope: Mapped[str] = mapped_column(String(128), nullable=False)
    import_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending", server_default="pending"
    )
    source_filename: Mapped[Optional[str ]] = mapped_column(String(255), nullable=True)
    file_format: Mapped[Optional[str ]] = mapped_column(String(16), nullable=True)
    total_rows: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    inserted_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    updated_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    skipped_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    failed_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    warning_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    summary_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONVariant, nullable=True
    )
    started_at: Mapped[Optional[datetime ]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[Optional[datetime ]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    errors: Mapped[List[ImportError]] = relationship(
        "ImportError",
        back_populates="import_job",
        lazy="select",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ImportError(TimestampMixin, Base):
    """Structured error or warning recorded for a specific import job row/field."""

    __tablename__ = "import_errors"
    __table_args__ = (
        CheckConstraint(
            "row_number IS NULL OR row_number >= 1",
            name="row_number_positive",
        ),
        CheckConstraint(
            "severity IN ('error', 'warning')",
            name="severity_valid",
        ),
        Index("ix_import_errors_import_job_id", "import_job_id"),
        Index("ix_import_errors_error_code", "error_code"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=new_uuid
    )
    import_job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("import_jobs.id", ondelete="CASCADE"),
        nullable=False,
    )
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    row_number: Mapped[Optional[int ]] = mapped_column(Integer, nullable=True)
    business_key: Mapped[Optional[str ]] = mapped_column(String(128), nullable=True)
    field_name: Mapped[Optional[str ]] = mapped_column(String(128), nullable=True)
    error_code: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(
        String(16), nullable=False, default="error", server_default="error"
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)

    import_job: Mapped[ImportJob] = relationship(
        "ImportJob", back_populates="errors", lazy="select"
    )


class StagedImport(TimestampMixin, Base):
    """Persistent staging record for uploaded and validated CSV/XLSX imports."""

    __tablename__ = "staged_imports"
    __table_args__ = (
        CheckConstraint(
            "file_format IN ('csv', 'xlsx')",
            name="file_format_valid",
        ),
        CheckConstraint(
            "status IN ('uploaded', 'validated_valid', 'validated_invalid', 'committed', 'failed')",
            name="status_valid",
        ),
        CheckConstraint(
            "import_mode IS NULL OR import_mode IN ('replace', 'update')",
            name="import_mode_valid",
        ),
        CheckConstraint("rows_inserted >= 0", name="rows_inserted_non_negative"),
        CheckConstraint("rows_updated >= 0", name="rows_updated_non_negative"),
        CheckConstraint("rows_deleted >= 0", name="rows_deleted_non_negative"),
        Index("ix_staged_imports_status", "status"),
        Index("ix_staged_imports_import_job_id", "import_job_id"),
        Index("ix_staged_imports_uploaded_at", "uploaded_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=new_uuid
    )
    import_code: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, index=True
    )
    source_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_format: Mapped[str] = mapped_column(String(16), nullable=False)
    entity_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="uploaded", server_default="uploaded"
    )
    import_mode: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    rows_inserted: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    rows_updated: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    rows_deleted: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    graph_refreshed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    import_job_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("import_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
    sheet_headers_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONVariant, nullable=True
    )
    parsed_sheets_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONVariant, nullable=True
    )
    sheet_display_names_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONVariant, nullable=True
    )
    errors_json: Mapped[Optional[List[Dict[str, Any]]]] = mapped_column(
        JSONVariant, nullable=True
    )
    warnings_json: Mapped[Optional[List[Dict[str, Any]]]] = mapped_column(
        JSONVariant, nullable=True
    )
    entity_summaries_json: Mapped[Optional[List[Dict[str, Any]]]] = mapped_column(
        JSONVariant, nullable=True
    )
    message: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    validated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    executed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    import_job: Mapped[Optional[ImportJob]] = relationship(
        "ImportJob", lazy="select"
    )


__all__ = ["ImportError", "ImportJob", "StagedImport"]
