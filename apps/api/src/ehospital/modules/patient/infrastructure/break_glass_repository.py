"""Time-limited break-glass windows, append-only."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ehospital.modules.patient.domain.ports import BreakGlassRepository
from ehospital.modules.patient.domain.value_objects import BreakGlassEvent

_COLUMNS = (
    "event_id, hospital_id, patient_id, actor_user_id, reason, window_minutes, "
    "expires_at, created_at"
)


class PgBreakGlassRepository(BreakGlassRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: Row[Any]) -> BreakGlassEvent:
        m = row._mapping
        return BreakGlassEvent(
            id=UUID(str(m["event_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            patient_id=UUID(str(m["patient_id"])),
            actor_user_id=UUID(str(m["actor_user_id"])),
            reason=str(m["reason"]),
            window_minutes=int(m["window_minutes"]),
            expires_at=m["expires_at"],
            created_at=m["created_at"],
        )

    def add(self, event: BreakGlassEvent) -> None:
        self._session.execute(
            text(
                """INSERT INTO ehospital.break_glass_events
                   (event_id, hospital_id, patient_id, actor_user_id, reason,
                    window_minutes, expires_at, created_at)
                   VALUES (:id, :hospital_id, :patient_id, :actor_user_id, :reason,
                    :window_minutes, :expires_at, :created_at)"""
            ),
            {
                "id": event.id,
                "hospital_id": event.hospital_id,
                "patient_id": event.patient_id,
                "actor_user_id": event.actor_user_id,
                "reason": event.reason,
                "window_minutes": event.window_minutes,
                "expires_at": event.expires_at,
                "created_at": event.created_at,
            },
        )

    def active(self, patient_id: UUID, actor_id: UUID, now: datetime) -> BreakGlassEvent | None:
        row = self._session.execute(
            text(
                f"""SELECT {_COLUMNS} FROM ehospital.break_glass_events
                    WHERE patient_id = :patient_id AND actor_user_id = :actor_id
                      AND expires_at > :now
                    ORDER BY expires_at DESC LIMIT 1"""  # nosec B608 - static column list; bound params
            ),
            {"patient_id": patient_id, "actor_id": actor_id, "now": now},
        ).first()
        return self._to_domain(row) if row else None
