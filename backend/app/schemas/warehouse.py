"""Pydantic v2 request and response schemas for Warehouse endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class WarehouseCreateRequest(BaseModel):
    """Request payload to create a persisted warehouse record."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    warehouse_code: str = Field(
        ...,
        min_length=1,
        max_length=64,
        description="Unique business warehouse identifier (e.g. 'WH-PUNE-01').",
    )
    name: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Human-readable warehouse facility name.",
    )
    location: Optional[str] = Field(
        default=None,
        max_length=255,
        description="City or region of the storage site.",
    )
    is_active: bool = Field(default=True, description="Whether the warehouse is active.")


class WarehouseUpdateRequest(BaseModel):
    """Request payload to update an existing warehouse record."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    location: Optional[str] = Field(default=None, max_length=255)
    is_active: Optional[bool] = None


class WarehouseResponse(BaseModel):
    """Serialized PostgreSQL warehouse record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    warehouse_code: str
    name: str
    location: Optional[str] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


__all__ = [
    "WarehouseCreateRequest",
    "WarehouseResponse",
    "WarehouseUpdateRequest",
]
