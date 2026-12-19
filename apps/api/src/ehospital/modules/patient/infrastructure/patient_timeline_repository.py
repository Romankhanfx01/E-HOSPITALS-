"""PostgreSQL patient timeline read model derived from the append-only audit trail."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ehospital.modules.patient.domain.ports import PatientTimelineRepository
from ehospital.modules.patient.domain.value_objects import TimelineEntry


def _optional_uuid(value: Any) -> UUID | None:
    return UUID(str(value)) if value is not None else None


class PgPatientTimelineRepository(PatientTimelineRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: Row[Any]) -> TimelineEntry:
        m = row._mapping
        return TimelineEntry(
            occurred_at=m["occurred_at"],
            action=str(m["action"]),
            actor_user_id=_optional_uuid(m["actor_user_id"]),
            entity_type=str(m["entity_type"]),
            entity_id=_optional_uuid(m["entity_id"]),
            reason=m["reason"],
            correlation_id=_optional_uuid(m["correlation_id"]),
        )

    def list_for_patient(self, hospital_id: UUID, patient_id: UUID) -> Sequence[TimelineEntry]:
        rows = self._session.execute(
            text(
                """SELECT a.occurred_at, a.action, a.actor_user_id, a.entity_type,
                          a.entity_id, a.reason, a.correlation_id
                   FROM ehospital.audit_logs a
                   WHERE a.hospital_id = :hospital_id
                     AND (
                       (a.entity_type = 'patients' AND a.entity_id = :patient_id)
                       OR (
                         a.entity_type = 'patient_consents'
                         AND a.entity_id IN (
                           SELECT c.consent_id FROM ehospital.patient_consents c
                           WHERE c.patient_id = :patient_id
                         )
                       )
                     )
                   ORDER BY a.occurred_at ASC, a.audit_id ASC"""
            ),
            {"hospital_id": hospital_id, "patient_id": patient_id},
        ).all()
        return [self._to_domain(row) for row in rows]
