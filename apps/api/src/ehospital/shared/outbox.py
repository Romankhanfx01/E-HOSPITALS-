"""Versioned event envelope and transactional-outbox ports."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True)
class EventEnvelope:
    event_id: UUID
    event_type: str
    version: int
    occurred_at: datetime
    actor: str
    hospital_id: UUID
    branch_id: UUID
    aggregate_id: UUID
    correlation_id: str
    payload: dict[str, object]
    aggregate_type: str = ""

    def __post_init__(self) -> None:
        for field in ("actor", "correlation_id"):
            value: str = str(getattr(self, field))
            try:
                UUID(value)
            except ValueError as exc:
                raise ValueError(f"EventEnvelope.{field} must be a UUID") from exc
        if self.version < 1:
            raise ValueError("Event version must be at least 1")
        if not self.correlation_id.strip():
            raise ValueError("Event correlation_id is required")
        if not self.event_type.strip():
            raise ValueError("Event type is required")


class OutboxRepository(Protocol):
    def append(self, event: EventEnvelope) -> None: ...

    def claim_batch(self, limit: int) -> Sequence[EventEnvelope]: ...

    def mark_published(self, event_id: UUID) -> None: ...

    def record_processed(self, event_id: UUID, consumer: str) -> bool: ...

    def release_processed(self, event_id: UUID, consumer: str) -> None: ...
