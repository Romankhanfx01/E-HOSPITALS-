"""MRN alias table: merged numbers keep resolving to the surviving patient."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from ehospital.modules.patient.domain.ports import PatientIdentifierRepository


class PgPatientIdentifierRepository(PatientIdentifierRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def add_alias(self, patient_id: UUID, mrn: str, reason: str | None) -> None:
        self._session.execute(
            text(
                """INSERT INTO ehospital.patient_identifiers (patient_id, mrn, reason)
                   VALUES (:patient_id, :mrn, :reason)"""
            ),
            {"patient_id": patient_id, "mrn": mrn, "reason": reason},
        )

    def resolve(self, hospital_id: UUID, mrn: str) -> UUID | None:
        # Aliases take precedence: a merged patient's old MRN must resolve to the survivor.
        value = self._session.execute(
            text(
                """SELECT i.patient_id
                   FROM ehospital.patient_identifiers i
                   JOIN ehospital.patients p ON p.patient_id = i.patient_id
                   WHERE p.hospital_id = :hospital_id AND i.mrn = :mrn"""
            ),
            {"hospital_id": hospital_id, "mrn": mrn},
        ).scalar_one_or_none()
        if value is not None:
            return UUID(str(value))
        value = self._session.execute(
            text(
                """SELECT patient_id FROM ehospital.patients
                   WHERE hospital_id = :hospital_id AND mrn = :mrn"""
            ),
            {"hospital_id": hospital_id, "mrn": mrn},
        ).scalar_one_or_none()
        return UUID(str(value)) if value is not None else None
