"""Error taxonomy and the single API error envelope."""

from __future__ import annotations

from ehospital.shared.correlation import get_correlation_id


class AppError(Exception):
    """Transport-level error rendered as the single error envelope."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class ApplicationError(Exception):
    """Base class for expected application-layer errors."""


class AuthorizationError(ApplicationError):
    """The actor is not allowed to perform this operation (maps to 403)."""


class NotFoundError(ApplicationError):
    """The target does not exist within the actor's tenant scope (maps to 404)."""


class ConflictError(ApplicationError):
    """The request conflicts with current state, e.g. duplicates or in-use data (409)."""


def error_envelope(error: AppError, correlation_id: str | None = None) -> dict[str, str]:
    return {
        "code": error.code,
        "message": error.message,
        "correlation_id": correlation_id or get_correlation_id() or "unknown",
    }
