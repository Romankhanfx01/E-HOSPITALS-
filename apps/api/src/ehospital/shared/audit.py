"""Audit event shape. Storage is append-only in the database."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

REASON_MAX_LENGTH = 1000
"""Bound free text before it is written to the immutable, chained audit store."""

# Audit rows are append-only and replicated into exports/reports, so an operator
# typing a patient identifier into a free-text reason must not copy PHI into the
# permanent trail. Redact the common identifier shapes at the write boundary.
_PHI_REASON_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b\d{5}-\d{7}-\d\b"), "[CNIC_REDACTED]"),
    (re.compile(r"\b(?:\+92[-\s]?)?03\d{2}[-\s]?\d{7}\b"), "[PHONE_REDACTED]"),
    (re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"), "[EMAIL_REDACTED]"),
)


def sanitize_audit_reason(reason: str | None) -> str | None:
    """Strip, redact obvious PHI and bound a free-text audit reason."""
    if reason is None:
        return None
    value = reason.strip()
    for pattern, replacement in _PHI_REASON_PATTERNS:
        value = pattern.sub(replacement, value)
    if len(value) > REASON_MAX_LENGTH:
        value = f"{value[:REASON_MAX_LENGTH]}...[TRUNCATED]"
    return value


@dataclass(frozen=True)
class AuditEvent:
    actor: str | None
    action: str
    entity_type: str
    entity_id: UUID | None
    before: dict[str, object] | None
    after: dict[str, object] | None
    reason: str | None
    correlation_id: str
    hospital_id: UUID | None
    branch_id: UUID | None

    def __post_init__(self) -> None:
        # Sanitize first: every appender (service, route or import) is covered,
        # and the override-reason check below evaluates the stored value.
        object.__setattr__(self, "reason", sanitize_audit_reason(self.reason))
        for field in ("actor", "correlation_id"):
            raw = getattr(self, field)
            if raw is None and field == "actor":
                continue
            value: str = str(raw)
            try:
                UUID(value)
            except ValueError as exc:
                raise ValueError(f"AuditEvent.{field} must be a UUID") from exc
        if self.action.endswith(":override") and not (self.reason or "").strip():
            raise ValueError("Overrides require a reason")


class AuditWriter(Protocol):
    """Port for appending audit events (PostgreSQL in production)."""

    def append(self, event: AuditEvent) -> None:
        """Append one event; the store is append-only."""
        ...
