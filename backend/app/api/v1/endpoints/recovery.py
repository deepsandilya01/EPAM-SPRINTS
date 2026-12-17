"""FastAPI endpoints for OR-Tools recovery optimization and plan comparison."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError

from backend.app.database.connection import (
    DatabaseConfigError,
    DatabaseConnectionError,
    DatabaseEmptyError,
)
from backend.app.schemas.recovery import (
    RecoveryCompareResponseSchema,
    RecoveryPlanResponseSchema,
    RecoveryRecommendRequest,
)
from backend.app.services.recovery_service import recovery_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/recovery", tags=["Recovery Engine"])
recovery_bp = router


@router.post(
    "/recommend",
    response_model=RecoveryPlanResponseSchema,
    summary="Generate and rank feasible recovery options",
)
@router.post(
    "/generate",
    response_model=RecoveryPlanResponseSchema,
    summary="Generate and rank feasible recovery options (alias)",
)
def api_recommend_recovery(request: RecoveryRecommendRequest):
    """Generate candidate recovery actions and return ranked feasible options."""
    try:
        return recovery_service.recommend(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (
        DatabaseConfigError,
        DatabaseConnectionError,
        DatabaseEmptyError,
        SQLAlchemyError,
    ):
        raise
    except Exception as exc:
        logger.exception("Unhandled error during recovery generation")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Recovery generation failed.",
        ) from exc


@router.get(
    "/{plan_id}/compare",
    response_model=RecoveryCompareResponseSchema,
    summary="Compare ranked recovery options side-by-side",
)
def api_compare_recovery_plan(plan_id: str):
    """Return cost and delivery trade-off comparison for a generated recovery plan."""
    comparison = recovery_service.compare_plan(plan_id)
    if comparison is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Recovery plan '{plan_id}' not found.",
        )
    return comparison


@router.get(
    "/{plan_id}",
    response_model=RecoveryPlanResponseSchema,
    summary="Fetch stored recovery plan by ID",
)
def api_get_recovery_plan(plan_id: str):
    """Retrieve a previously generated recovery plan."""
    plan = recovery_service.get_plan(plan_id)
    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Recovery plan '{plan_id}' not found.",
        )
    return plan


__all__ = ["router", "recovery_bp"]
