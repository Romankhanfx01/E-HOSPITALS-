"""Organization re-export of the shared application error taxonomy."""

from __future__ import annotations

from ehospital.shared.errors import (
    ApplicationError,
    AuthorizationError,
    ConflictError,
    NotFoundError,
)

__all__ = ["ApplicationError", "AuthorizationError", "ConflictError", "NotFoundError"]
