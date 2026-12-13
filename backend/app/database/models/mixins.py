"""Shared SQLAlchemy 2.x mixins and portable column type helpers."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Text, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


def new_uuid() -> uuid.UUID:
    """Generate a random UUID4 primary key value."""
    return uuid.uuid4()


# Portable JSON column: native JSONB on PostgreSQL, standard JSON on SQLite.
JSONVariant = JSON().with_variant(JSONB(astext_type=Text()), "postgresql")


class TimestampMixin:
    """Standard audit timestamps managed server-side and on updates."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )


def uuid_pk_column() -> Mapped[uuid.UUID]:
    """Build a standard UUID primary key column."""
    return mapped_column(Uuid(as_uuid=True), primary_key=True, default=new_uuid)


__all__ = ["JSONVariant", "TimestampMixin", "new_uuid", "utc_now", "uuid_pk_column"]
