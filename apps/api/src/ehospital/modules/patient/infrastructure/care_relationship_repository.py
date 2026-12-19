"""Doctor-to-patient care assignments used for record-scope checks."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from ehospital.modules.patient.domain.ports import CareRelationshipRepository


class PgCareRelationshipRepository(CareRelationshipRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def has(self, patient_id: UUID, doctor_user_id: UUID) -> bool:
        value = self._session.execute(
            text(
                """SELECT 1 FROM ehospital.care_relationships
                   WHERE patient_id = :patient_id AND doctor_user_id = :doctor_user_id"""
            ),
            {"patient_id": patient_id, "doctor_user_id": doctor_user_id},
        ).first()
        return value is not None

    def add(
        self,
        hospital_id: UUID,
        patient_id: UUID,
        doctor_user_id: UUID,
        relationship_type: str = "ASSIGNED",
    ) -> None:
        self._session.execute(
            text(
                """INSERT INTO ehospital.care_relationships
                   (hospital_id, patient_id, doctor_user_id, relationship_type)
                   VALUES (:hospital_id, :patient_id, :doctor_user_id, :relationship_type)
                   ON CONFLICT (patient_id, doctor_user_id) DO NOTHING"""
            ),
            {
                "hospital_id": hospital_id,
                "patient_id": patient_id,
                "doctor_user_id": doctor_user_id,
                "relationship_type": relationship_type,
            },
        )
