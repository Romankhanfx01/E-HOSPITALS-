"""PostgreSQL implementation of the transactional-outbox port."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any, cast

from sqlalchemy import text
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from ehospital.shared.correlation import new_correlation_id
from ehospital.shared.outbox import EventEnvelope


class PgOutboxRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def append(self, event: EventEnvelope) -> None:
        self._session.execute(
            text(
                """INSERT INTO ehospital.outbox_events
                   (event_id, aggregate_type, aggregate_id, event_type, event_version,
                    payload, occurred_at, actor, hospital_id, branch_id, correlation_id)
                   VALUES (:event_id, :aggregate_type, :aggregate_id, :event_type, :version,
                    CAST(:payload AS jsonb), :occurred_at, :actor, :hospital_id, :branch_id,
                    CAST(:correlation_id AS uuid))"""
            ),
            {
                "event_id": event.event_id,
                "aggregate_type": event.aggregate_type or event.event_type,
                "aggregate_id": event.aggregate_id,
                "event_type": event.event_type,
                "version": event.version,
                "payload": json.dumps(event.payload),
                "occurred_at": event.occurred_at,
                "actor": event.actor,
                "hospital_id": event.hospital_id,
                "branch_id": event.branch_id,
                "correlation_id": event.correlation_id,
            },
        )

    def claim_batch(self, limit: int) -> Sequence[EventEnvelope]:
        rows = self._session.execute(
            text(
                """SELECT event_id, event_type, event_version, occurred_at, actor,
                          hospital_id, branch_id, aggregate_id, correlation_id, payload
                   FROM ehospital.outbox_events
                   WHERE published_at IS NULL
                   ORDER BY occurred_at
                   LIMIT :limit
                   FOR UPDATE SKIP LOCKED"""
            ),
            {"limit": limit},
        ).mappings()
        return [
            EventEnvelope(
                event_id=row["event_id"],
                event_type=row["event_type"],
                version=row["event_version"],
                occurred_at=row["occurred_at"],
                actor=row["actor"] or "system",
                hospital_id=row["hospital_id"],
                branch_id=row["branch_id"],
                aggregate_id=row["aggregate_id"],
                correlation_id=str(row["correlation_id"])
                if row["correlation_id"]
                else new_correlation_id(),
                payload=dict(row["payload"]),
                aggregate_type=row["event_type"],
            )
            for row in rows
        ]

    def mark_published(self, event_id: Any) -> None:
        self._session.execute(
            text("UPDATE ehospital.outbox_events SET published_at = now() WHERE event_id = :id"),
            {"id": event_id},
        )

    def record_processed(self, event_id: Any, consumer: str) -> bool:
        result = cast(
            CursorResult[Any],
            self._session.execute(
                text(
                    """INSERT INTO ehospital.processed_events (event_id, consumer)
                   VALUES (:id, :consumer) ON CONFLICT DO NOTHING"""
                ),
                {"id": event_id, "consumer": consumer},
            ),
        )
        return bool(result.rowcount == 1)

    def release_processed(self, event_id: Any, consumer: str) -> None:
        self._session.execute(
            text(
                "DELETE FROM ehospital.processed_events "
                "WHERE event_id = :id AND consumer = :consumer"
            ),
            {"id": event_id, "consumer": consumer},
        )
