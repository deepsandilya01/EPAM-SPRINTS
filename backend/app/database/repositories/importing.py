"""Repository for import job history and structured import error logs."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.app.database.models import ImportError, ImportJob, StagedImport
from backend.app.database.repositories.base import BaseRepository
from backend.app.database.repositories.exceptions import (
    DuplicateEntityError,
    EntityNotFoundError,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ImportAuditRepository(BaseRepository[ImportJob]):
    """Persistence helpers for ``import_jobs`` and ``import_errors``."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, ImportJob)

    def create_job(
        self,
        *,
        dataset_scope: str,
        import_mode: str,
        status: str = "running",
        source_filename: str | None = None,
        file_format: str | None = None,
        total_rows: int = 0,
        job_id: uuid.UUID | None = None,
    ) -> ImportJob:
        job = ImportJob(
            id=job_id or uuid.uuid4(),
            dataset_scope=dataset_scope,
            import_mode=import_mode,
            status=status,
            source_filename=source_filename,
            file_format=file_format,
            total_rows=total_rows,
            started_at=_utc_now(),
        )
        return self.add_and_flush(job, identifier=str(job.id))

    def record_error(
        self,
        *,
        import_job_id: uuid.UUID,
        entity_type: str,
        error_code: str,
        message: str,
        severity: str = "error",
        row_number: int | None = None,
        business_key: str | None = None,
        field_name: str | None = None,
    ) -> ImportError:
        err = ImportError(
            import_job_id=import_job_id,
            entity_type=entity_type,
            row_number=row_number,
            business_key=business_key,
            field_name=field_name,
            error_code=error_code,
            severity=severity,
            message=message,
        )
        self.session.add(err)
        self._flush_with_translation(identifier=str(import_job_id))
        return err

    def finalize_job(
        self,
        job_id: uuid.UUID,
        *,
        status: str,
        total_rows: int = 0,
        inserted_count: int = 0,
        updated_count: int = 0,
        skipped_count: int = 0,
        failed_count: int = 0,
        warning_count: int = 0,
        summary_json: dict[str, Any] | None = None,
    ) -> ImportJob:
        job = self.get_by_id(job_id)
        if job is None:
            raise EntityNotFoundError("ImportJob", job_id)
        job.status = status
        job.total_rows = total_rows
        job.inserted_count = inserted_count
        job.updated_count = updated_count
        job.skipped_count = skipped_count
        job.failed_count = failed_count
        job.warning_count = warning_count
        job.summary_json = summary_json
        job.completed_at = _utc_now()
        self._flush_with_translation(identifier=str(job_id))
        return job

    def get_job_with_errors(self, job_id: uuid.UUID) -> ImportJob | None:
        stmt = (
            select(ImportJob)
            .where(ImportJob.id == job_id)
            .options(selectinload(ImportJob.errors))
        )
        return self.session.scalar(stmt)

    def list_jobs(
        self,
        *,
        dataset_scope: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[ImportJob]:
        stmt = select(ImportJob).order_by(ImportJob.created_at.desc())
        if dataset_scope is not None:
            stmt = stmt.where(ImportJob.dataset_scope == dataset_scope)
        stmt = stmt.offset(max(0, offset)).limit(max(1, min(limit, 200)))
        return list(self.session.scalars(stmt).all())

    def get_latest_completed_job(
        self, *, dataset_scope: str | None = None
    ) -> ImportJob | None:
        """Return the most recently completed import/seed job for metadata lookup."""
        stmt = select(ImportJob).where(ImportJob.status == "completed")
        if dataset_scope is not None:
            stmt = stmt.where(ImportJob.dataset_scope == dataset_scope)
        stmt = stmt.order_by(
            ImportJob.completed_at.desc(),
            ImportJob.created_at.desc(),
        ).limit(1)
        return self.session.scalar(stmt)


class StagedImportRepository(BaseRepository[StagedImport]):
    """CRUD and lifecycle queries for ``staged_imports``."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, StagedImport)

    def get_by_import_code(self, import_code: str) -> StagedImport | None:
        stmt = select(StagedImport).where(
            StagedImport.import_code == import_code.strip()
        )
        return self.session.scalar(stmt)

    def list_recent(
        self, *, offset: int = 0, limit: int = 50
    ) -> list[StagedImport]:
        stmt = (
            select(StagedImport)
            .order_by(
                StagedImport.uploaded_at.desc(),
                StagedImport.created_at.desc(),
            )
            .offset(max(0, offset))
            .limit(max(1, min(limit, 500)))
        )
        return list(self.session.scalars(stmt).all())

    def create_staged(self, staged: StagedImport) -> StagedImport:
        if self.get_by_import_code(staged.import_code) is not None:
            raise DuplicateEntityError("StagedImport", staged.import_code)
        return self.add_and_flush(staged, identifier=staged.import_code)

    def save(self, staged: StagedImport) -> StagedImport:
        self._flush_with_translation(identifier=staged.import_code)
        return staged

    def delete_by_import_code(self, import_code: str) -> None:
        existing = self.get_by_import_code(import_code)
        if existing is None:
            raise EntityNotFoundError("StagedImport", import_code)
        self.delete_instance(existing, identifier=import_code)


__all__ = ["ImportAuditRepository", "StagedImportRepository"]
