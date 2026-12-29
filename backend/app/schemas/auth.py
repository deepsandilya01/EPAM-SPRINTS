"""Pydantic v2 request and response schemas for Auth profile endpoints."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.core.security import AppRole

JobTitle = Literal["Planner", "Procurement", "Operations", "Warehouse", "Other"]

ALLOWED_JOB_TITLES: tuple[str, ...] = (
    "Planner",
    "Procurement",
    "Operations",
    "Warehouse",
    "Other",
)


class ProfileUpdateRequest(BaseModel):
    """Request payload for updating the signed-in user's own profile.

    Extra fields (including ``role``, ``id``, and ``email``) are strictly forbidden.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    full_name: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=80,
        description="User's display name (2 to 80 characters).",
    )
    organisation: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=120,
        description="User's company or team name (2 to 120 characters).",
    )
    job_title: Optional[JobTitle] = Field(
        default=None,
        description="One of: Planner, Procurement, Operations, Warehouse, Other.",
    )

    @field_validator("full_name", "organisation", "job_title", mode="before")
    @classmethod
    def reject_explicit_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("Field cannot be null.")
        return value


class ProfileResponse(BaseModel):
    """Response payload returned by ``GET`` and ``PATCH /api/v1/auth/me``."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: Optional[str] = None
    role: AppRole
    full_name: str
    organisation: str
    job_title: JobTitle


__all__ = [
    "ALLOWED_JOB_TITLES",
    "JobTitle",
    "ProfileResponse",
    "ProfileUpdateRequest",
]
