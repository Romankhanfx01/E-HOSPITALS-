"""JSON logging with correlation and scope, never PHI."""

from __future__ import annotations

from collections.abc import Mapping

import structlog

ALLOWED_CONTEXT_KEYS = frozenset({"correlation_id", "user_id", "hospital_id", "branch_id"})


def safe_log_context(values: Mapping[str, object]) -> dict[str, object]:
    return {key: str(value) for key, value in values.items() if key in ALLOWED_CONTEXT_KEYS}


def bind_log_context(values: Mapping[str, object]) -> None:
    """Bind only allow-listed fields into the structlog context."""
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(**safe_log_context(values))


def configure_logging() -> None:
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ]
    )
