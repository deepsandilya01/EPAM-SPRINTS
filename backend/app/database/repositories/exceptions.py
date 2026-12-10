"""Typed repository exceptions for PostgreSQL persistence errors."""

from __future__ import annotations

from typing import Any

from backend.app.core.exceptions import ReflowException


class RepositoryError(ReflowException):
    """Base exception for all repository and persistence-layer errors."""

    def __init__(
        self,
        message: str,
        code: str = "REPOSITORY_ERROR",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code=code, details=details)


class EntityNotFoundError(RepositoryError):
    """Raised when a requested entity does not exist."""

    def __init__(self, entity: str, identifier: Any) -> None:
        super().__init__(
            f"{entity} '{identifier}' was not found.",
            code="ENTITY_NOT_FOUND",
            details={"entity": entity, "identifier": str(identifier)},
        )


class DuplicateEntityError(RepositoryError):
    """Raised when creating or updating violates a unique business key."""

    def __init__(self, entity: str, identifier: Any) -> None:
        super().__init__(
            f"{entity} '{identifier}' already exists.",
            code="DUPLICATE_ENTITY",
            details={"entity": entity, "identifier": str(identifier)},
        )


class ForeignKeyConstraintError(RepositoryError):
    """Raised when an operation violates referential integrity or RESTRICT rules."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message,
            code="FOREIGN_KEY_CONSTRAINT_ERROR",
            details=details,
        )


class InvalidRepositoryInputError(RepositoryError):
    """Raised when caller arguments violate domain persistence invariants."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message,
            code="INVALID_REPOSITORY_INPUT",
            details=details,
        )


__all__ = [
    "DuplicateEntityError",
    "EntityNotFoundError",
    "ForeignKeyConstraintError",
    "InvalidRepositoryInputError",
    "RepositoryError",
]
