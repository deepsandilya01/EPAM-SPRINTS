"""FastAPI REST endpoints for disruption simulation and benchmark execution."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError

from backend.app.database.connection import (
    DatabaseConfigError,
    DatabaseConnectionError,
    DatabaseEmptyError,
)
from backend.app.schemas.disruption import DisruptionRequest, SimulationResponse
from backend.app.services.simulation_service import simulation_service

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Disruption Simulation"])
legacy_router = APIRouter(tags=["Disruption Simulation"], include_in_schema=False)
disruptions_bp = router


@router.post(
    "/simulation/disrupt",
    response_model=SimulationResponse,
    summary="Simulate supplier disruption pipeline",
    description="Executes the 5-stage simulation pipeline: ripple → inventory → stockout → intervention (<25ms).",
)
@router.post(
    "/disruptions",
    response_model=SimulationResponse,
    summary="Simulate supplier disruption pipeline (alias)",
)
@legacy_router.post(
    "/disruptions",
    response_model=SimulationResponse,
    summary="Simulate supplier disruption pipeline (legacy alias)",
)
def api_simulate_disruption(request: DisruptionRequest):
    """Run full disruption simulation pipeline."""
    try:
        result = simulation_service.simulate_from_params(
            supplier_id=request.supplier_id,
            delay_duration_hours=request.delay_duration_hours,
            disruption_type=request.disruption_type,
            description=request.description,
            recovery_lead_time_hours=request.recovery_lead_time_hours,
            current_hour=request.current_hour,
            production_duration_hours=request.production_duration_hours,
            at_risk_threshold_hours=request.at_risk_threshold_hours,
        )
        return result
    except ValueError as e:
        raise HTTPException(
            status_code=422,
            detail=str(e),
        )
    except (
        DatabaseConfigError,
        DatabaseConnectionError,
        DatabaseEmptyError,
        SQLAlchemyError,
    ):
        raise
    except Exception:
        logger.exception("Unhandled error during disruption simulation")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Simulation failed",
        )


@router.get(
    "/simulation/benchmark",
    response_model=SimulationResponse,
    summary="Run canonical 8-hour benchmark scenario",
    description="SUP-01 with 8h delay. Verifies AC-01 through AC-10 oracle targets.",
)
@router.get(
    "/disruptions/benchmark",
    response_model=SimulationResponse,
    summary="Run canonical benchmark scenario (alias)",
)
@legacy_router.get(
    "/disruptions/benchmark",
    response_model=SimulationResponse,
    summary="Run canonical benchmark scenario (legacy alias)",
)
def api_benchmark_disruption():
    """Run canonical benchmark simulation."""
    try:
        result = simulation_service.simulate_benchmark()
        return result
    except ValueError as e:
        raise HTTPException(
            status_code=422,
            detail=str(e),
        )
    except (
        DatabaseConfigError,
        DatabaseConnectionError,
        DatabaseEmptyError,
        SQLAlchemyError,
    ):
        raise
    except Exception:
        logger.exception("Unhandled error during benchmark simulation")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Simulation failed",
        )
