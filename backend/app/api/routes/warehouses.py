"""PostgreSQL-backed CRUD endpoints for ``warehouses``."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from backend.app.database.models import Warehouse
from backend.app.database.repositories import (
    DuplicateEntityError,
    EntityNotFoundError,
    ForeignKeyConstraintError,
    WarehouseRepository,
)
from backend.app.database.session import get_db
from backend.app.schemas.warehouse import (
    WarehouseCreateRequest,
    WarehouseResponse,
    WarehouseUpdateRequest,
)

router = APIRouter(prefix="/warehouses", tags=["Warehouses"])


@router.get("", response_model=list[WarehouseResponse])
def list_warehouses(
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    """List persisted warehouses ordered by ``warehouse_code``."""
    repo = WarehouseRepository(db)
    return repo.list_paginated(
        offset=offset,
        limit=limit,
        order_by=Warehouse.warehouse_code.asc(),
    )


@router.get("/{warehouse_code}", response_model=WarehouseResponse)
def get_warehouse(warehouse_code: str, db: Session = Depends(get_db)):
    """Retrieve a single persisted warehouse by its business code."""
    repo = WarehouseRepository(db)
    wh = repo.get_by_code(warehouse_code)
    if wh is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Warehouse '{warehouse_code}' not found.",
        )
    return wh


@router.post("", response_model=WarehouseResponse, status_code=status.HTTP_201_CREATED)
def create_warehouse(payload: WarehouseCreateRequest, db: Session = Depends(get_db)):
    """Create and commit a new warehouse record in PostgreSQL."""
    repo = WarehouseRepository(db)
    try:
        wh = repo.create(
            warehouse_code=payload.warehouse_code,
            name=payload.name,
            location=payload.location,
            is_active=payload.is_active,
        )
        db.commit()
        db.refresh(wh)
        return wh
    except DuplicateEntityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=exc.message,
        ) from exc


@router.put("/{warehouse_code}", response_model=WarehouseResponse)
def update_warehouse(
    warehouse_code: str,
    payload: WarehouseUpdateRequest,
    db: Session = Depends(get_db),
):
    """Update and commit fields of an existing warehouse record."""
    repo = WarehouseRepository(db)
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one updatable field must be provided.",
        )
    try:
        wh = repo.update_by_code(warehouse_code, **updates)
        db.commit()
        db.refresh(wh)
        return wh
    except EntityNotFoundError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=exc.message,
        ) from exc


@router.delete("/{warehouse_code}", status_code=status.HTTP_204_NO_CONTENT)
def delete_warehouse(warehouse_code: str, db: Session = Depends(get_db)):
    """Delete a warehouse by business code when no inventory references block removal."""
    repo = WarehouseRepository(db)
    try:
        repo.delete_by_code(warehouse_code)
        db.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except EntityNotFoundError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=exc.message,
        ) from exc
    except ForeignKeyConstraintError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=exc.message,
        ) from exc
