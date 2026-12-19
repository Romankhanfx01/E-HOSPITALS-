"""PostgreSQL consent history repository."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ehospital.modules.patient.domain.ports import ConsentRepository
from ehospital.modules.patient.domain.value_objects import Consent, ConsentFlags

_COLUMNS = (
    "consent_id, patient_id, treatment, sms, whatsapp, data_sharing, "
    "recorded_on, captured_by, reason"
)


class PgConsentRepository(ConsentRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: Row[Any]) -> Consent:
        m = row._mapping
        return Consent(
            id=UUID(str(m["consent_id"])),
            patient_id=UUID(str(m["patient_id"])),
            flags=ConsentFlags(
                treatment=bool(m["treatment"]),
                sms=bool(m["sms"]),
                whatsapp=bool(m["whatsapp"]),
                data_sharing=bool(m["data_sharing"]),
            ),
            recorded_on=m["recorded_on"],
            captured_by=UUID(str(m["captured_by"])),
            reason=m["reason"],
        )

    def add(self, consent: Consent) -> None:
        self._session.execute(
            text(
                """INSERT INTO ehospital.patient_consents
                   (consent_id, patient_id, treatment, sms, whatsapp, data_sharing,
                    recorded_on, captured_by, reason)
                   VALUES (:id, :patient_id, :treatment, :sms, :whatsapp, :data_sharing,
                    :recorded_on, :captured_by, :reason)"""
            ),
            {
                "id": consent.id,
                "patient_id": consent.patient_id,
                "treatment": consent.flags.treatment,
                "sms": consent.flags.sms,
                "whatsapp": consent.flags.whatsapp,
                "data_sharing": consent.flags.data_sharing,
                "recorded_on": consent.recorded_on,
                "captured_by": consent.captured_by,
                "reason": consent.reason,
            },
        )

    def list_for_patient(self, patient_id: UUID) -> Sequence[Consent]:
        rows = self._session.execute(
            text(
                f"SELECT {_COLUMNS} FROM ehospital.patient_consents "  # nosec B608 - static column list; bound params
                "WHERE patient_id = :patient_id ORDER BY recorded_on DESC, created_at DESC"
            ),
            {"patient_id": patient_id},
        ).all()
        return [self._to_domain(row) for row in rows]
