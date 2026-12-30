"""Authenticated user profile endpoints (``GET`` and ``PATCH /api/v1/auth/me``)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.core.security import AuthenticatedUser, get_current_user
from backend.app.database.session import get_db
from backend.app.schemas.auth import ProfileResponse, ProfileUpdateRequest

router = APIRouter(prefix="/auth", tags=["Auth"])

_ALLOWED_PROFILE_COLUMNS = frozenset({"full_name", "organisation", "job_title"})


def _parse_user_uuid(user_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(user_id)
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token contains an invalid user identifier.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def _build_profile_response(user: AuthenticatedUser, row: object) -> ProfileResponse:
    return ProfileResponse(
        id=user.id,
        email=user.email,
        role=user.role,
        full_name=row.full_name,  # type: ignore[attr-defined]
        organisation=row.organisation,  # type: ignore[attr-defined]
        job_title=row.job_title,  # type: ignore[attr-defined]
    )


@router.get("/me", response_model=ProfileResponse)
def get_my_profile(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileResponse:
    """Return the signed-in user's profile and verified application role."""
    user_uuid = _parse_user_uuid(current_user.id)

    row = db.execute(
        text(
            """
            SELECT full_name, organisation, job_title
            FROM public.profiles
            WHERE id = :user_id
            """
        ),
        {"user_id": user_uuid},
    ).first()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User profile not found.",
        )

    return _build_profile_response(current_user, row)


@router.patch("/me", response_model=ProfileResponse)
def update_my_profile(
    payload: ProfileUpdateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileResponse:
    """Update editable fields on the signed-in user's own profile."""
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one updatable field must be provided.",
        )

    invalid_fields = set(updates.keys()) - _ALLOWED_PROFILE_COLUMNS
    if invalid_fields:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported profile fields: {', '.join(sorted(invalid_fields))}.",
        )

    user_uuid = _parse_user_uuid(current_user.id)
    set_clauses = [f"{col} = :{col}" for col in sorted(updates.keys())]
    set_clauses.append("updated_at = now()")
    params = dict(updates)
    params["user_id"] = user_uuid

    try:
        row = db.execute(
            text(
                f"""
                UPDATE public.profiles
                SET {", ".join(set_clauses)}
                WHERE id = :user_id
                RETURNING full_name, organisation, job_title
                """
            ),
            params,
        ).first()
        if row is None:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User profile not found.",
            )
        db.commit()
    except HTTPException:
        raise
    except Exception:
        db.rollback()
        raise

    return _build_profile_response(current_user, row)
