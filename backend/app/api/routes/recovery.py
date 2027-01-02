"""REST API endpoint for recovery recommendations."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException

from backend.app.models.recovery import RecoveryRequest, RecoveryResult
from backend.app.recovery import RecoveryEngine

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Recovery Optimization"])

recovery_engine = RecoveryEngine()


@router.post(
    "/recovery/recommend",
    response_model=RecoveryResult,
    summary="Generate optimized supply-chain recovery recommendations",
    description=(
        "Validates recovery constraints and generates feasible recovery "
        "options using the CP-SAT optimizer, including split-supply allocation."
    ),
)
def recommend_recovery(request: RecoveryRequest) -> RecoveryResult:
    """Generate recovery options for a supply-chain disruption."""
    try:
        return recovery_engine.generate_options(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Recovery recommendation failed")
        raise HTTPException(
            status_code=500,
            detail="Recovery recommendation failed.",
        ) from exc
