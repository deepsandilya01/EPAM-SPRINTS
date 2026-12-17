"""FastAPI endpoints for CSV and XLSX supply-chain data imports."""

from __future__ import annotations

import logging
import pathlib
from typing import Optional

from fastapi import APIRouter, Body, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.exc import SQLAlchemyError

from backend.app.database.connection import (
    DatabaseConfigError,
    DatabaseConnectionError,
    DatabaseEmptyError,
)
from backend.app.domain.importing.parser import MAX_UPLOAD_BYTES
from backend.app.schemas.importing import (
    ImportErrorsResponse,
    ImportExecuteRequest,
    ImportExecuteResponse,
    ImportHistoryResponse,
    ImportPreviewResponse,
    ImportUploadResponse,
    ImportValidateRequest,
    ImportValidateResponse,
)
from backend.app.services.import_service import (
    GraphRefreshAfterCommitError,
    import_service,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/import", tags=["Data Import"])
imports_bp = router


@router.post(
    "/upload",
    response_model=ImportUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Stage CSV or XLSX file for import",
)
async def api_upload_import(
    file: UploadFile = File(...),
    entity_type: Optional[str] = Form(default=None),
):
    """Upload and parse a CSV or XLSX file into a staged import job."""
    try:
        chunks: list[bytes] = []
        total_read = 0
        while True:
            chunk = await file.read(65536)
            if not chunk:
                break
            total_read += len(chunk)
            if total_read > MAX_UPLOAD_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail=f"File exceeds maximum allowed size of {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
                )
            chunks.append(chunk)
        raw_bytes = b"".join(chunks)
        safe_filename = pathlib.PurePosixPath((file.filename or "").replace("\\", "/")).name.strip()
        return import_service.upload_file(
            filename=safe_filename,
            raw_bytes=raw_bytes,
            entity_type=entity_type,
        )
    except HTTPException:
        raise
    except (
        DatabaseConfigError,
        DatabaseConnectionError,
        DatabaseEmptyError,
        SQLAlchemyError,
    ):
        raise
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Unhandled error while staging uploaded file")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to stage uploaded file.",
        ) from exc


@router.post(
    "/validate",
    response_model=ImportValidateResponse,
    summary="Validate a staged CSV or XLSX import",
)
def api_validate_import(
    payload: Optional[ImportValidateRequest] = Body(default=None),
    import_id: Optional[str] = Query(default=None),
    strict_warnings: bool = Query(default=False),
):
    """Run blocking and non-blocking validation checks on a staged import job."""
    target_id = payload.import_id if payload is not None else import_id
    if not target_id:
        raise HTTPException(
            status_code=422,
            detail="import_id is required either in request body or query parameter.",
        )

    strict = payload.strict_warnings if payload is not None else strict_warnings
    try:
        return import_service.validate_import(target_id, strict_warnings=strict)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (
        DatabaseConfigError,
        DatabaseConnectionError,
        DatabaseEmptyError,
        SQLAlchemyError,
    ):
        raise
    except Exception as exc:
        logger.exception("Unhandled error during import validation")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Import validation failed.",
        ) from exc


@router.get(
    "/history",
    response_model=ImportHistoryResponse,
    summary="List import execution audit history",
)
def api_import_history():
    """Return audit history for staged and committed imports."""
    return import_service.get_history()


@router.get(
    "/{import_id}/preview",
    response_model=ImportPreviewResponse,
    summary="Preview validated import counts, issues, and sample rows",
)
def api_import_preview(import_id: str):
    """Retrieve row summary, blocking errors, warnings, and sample rows before execution."""
    try:
        return import_service.get_preview(import_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (
        DatabaseConfigError,
        DatabaseConnectionError,
        DatabaseEmptyError,
        SQLAlchemyError,
    ):
        raise
    except Exception as exc:
        logger.exception("Unhandled error generating import preview")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Import preview failed.",
        ) from exc


@router.post(
    "/{import_id}/execute",
    response_model=ImportExecuteResponse,
    summary="Commit validated import via Replace or Update transaction",
)
def api_execute_import(import_id: str, payload: ImportExecuteRequest):
    """Execute transactional Replace or Update and refresh NetworkX graph upon commit."""
    try:
        return import_service.execute_import(import_id, payload)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (
        GraphRefreshAfterCommitError,
        DatabaseConfigError,
        DatabaseConnectionError,
        DatabaseEmptyError,
        SQLAlchemyError,
    ):
        raise
    except RuntimeError as exc:
        logger.exception("Import execution rolled back due to internal runtime failure")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Import execution failed and was rolled back.",
        ) from exc
    except Exception as exc:
        logger.exception("Unhandled error during import execution")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Import execution failed.",
        ) from exc


@router.post(
    "/{import_id}/refresh",
    response_model=ImportExecuteResponse,
    summary="Retry graph refresh for a committed import",
)
def api_retry_import_graph_refresh(import_id: str):
    """Retry NetworkX graph refresh for an already-committed import without re-committing."""
    try:
        return import_service.retry_graph_refresh(import_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (
        GraphRefreshAfterCommitError,
        DatabaseConfigError,
        DatabaseConnectionError,
        DatabaseEmptyError,
        SQLAlchemyError,
    ):
        raise


@router.get(
    "/{import_id}/errors",
    response_model=ImportErrorsResponse,
    summary="Retrieve blocking validation errors and warnings for an import",
)
def api_import_errors(import_id: str):
    """Return detailed blocking errors and warnings for the specified import job."""
    try:
        return import_service.get_errors(import_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (
        DatabaseConfigError,
        DatabaseConnectionError,
        DatabaseEmptyError,
        SQLAlchemyError,
    ):
        raise
    except Exception as exc:
        logger.exception("Unhandled error retrieving import errors")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch import errors.",
        ) from exc


__all__ = ["router", "imports_bp"]
