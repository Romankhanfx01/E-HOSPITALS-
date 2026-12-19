"""Transactional-outbox publisher worker logic.

Claims unpublished rows with SKIP LOCKED, reserves the consumer idempotently,
publishes, then marks the row published. A crash after publish but before mark is
safe: the retry sees the reservation and does not publish again. A failed publish
releases the reservation so the event is retried.
"""

from __future__ import annotations

from collections.abc import Callable

from ehospital.shared.outbox import EventEnvelope, OutboxRepository

CONSUMER = "outbox-publisher"


def publish_pending(
    repository: OutboxRepository,
    publish: Callable[[EventEnvelope], None],
    limit: int = 100,
) -> int:
    events = repository.claim_batch(limit)
    for event in events:
        if repository.record_processed(event.event_id, CONSUMER):
            try:
                publish(event)
            except Exception:
                repository.release_processed(event.event_id, CONSUMER)
                raise
        repository.mark_published(event.event_id)
    return len(events)
