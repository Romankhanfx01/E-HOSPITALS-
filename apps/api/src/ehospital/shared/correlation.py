"""Correlation ID propagation without passing it through every function."""

from __future__ import annotations

from contextvars import ContextVar
from uuid import UUID, uuid4

_correlation_id: ContextVar[str] = ContextVar("correlation_id", default="")


def new_correlation_id() -> str:
    return str(uuid4())


def is_valid_correlation_id(value: str) -> bool:
    try:
        UUID(value)
    except ValueError:
        return False
    return True


def set_correlation_id(value: str | None = None) -> str:
    resolved = value or new_correlation_id()
    if not is_valid_correlation_id(resolved):
        raise ValueError("Correlation ID must be a UUID")
    _correlation_id.set(resolved)
    return resolved


def get_correlation_id() -> str:
    return _correlation_id.get()
