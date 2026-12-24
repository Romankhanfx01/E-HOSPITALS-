"""PostgreSQL prescription repository. No dispensing operations live here."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any, cast
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from ehospital.shared.errors import ConflictError

from ..domain.ports import PrescriptionRepository
from ..domain.prescription import (
    InteractionStatus,
    Prescription,
    PrescriptionItem,
    PrescriptionStatus,
    SafetyResult,
)


class PgPrescriptionRepository(PrescriptionRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, prescription: Prescription) -> None:
        self._session.execute(
            text("""INSERT INTO ehospital.prescriptions
          (prescription_id, consultation_id, patient_id, prescriber_id, hospital_id, branch_id,
           status, prescribed_at, valid_from, valid_until, version)
          VALUES (:id,:consultation,:patient,:prescriber,:hospital,:branch,'DRAFT',now(),:valid_from,:valid_until,1)"""),  # noqa: E501
            {
                "id": prescription.id,
                "consultation": prescription.consultation_id,
                "patient": prescription.patient_id,
                "prescriber": prescription.prescriber_id,
                "hospital": prescription.hospital_id,
                "branch": prescription.branch_id,
                "valid_from": prescription.valid_from,
                "valid_until": prescription.valid_until,
            },
        )
        for item in prescription.items:
            self._session.execute(
                text("""INSERT INTO ehospital.prescription_items
              (prescription_item_id,prescription_id,medicine_id,active_ingredient,dose,route,frequency,duration_days,prescribed_quantity,instructions)
              VALUES (:id,:prescription,:medicine,:ingredient,:dose,:route,:frequency,:duration,:quantity,:instructions)"""),  # noqa: E501
                {
                    "id": item.id,
                    "prescription": prescription.id,
                    "medicine": item.medicine_id,
                    "ingredient": item.active_ingredient,
                    "dose": item.dose,
                    "route": item.route,
                    "frequency": item.frequency,
                    "duration": item.duration_days,
                    "quantity": item.prescribed_quantity,
                    "instructions": item.instructions,
                },
            )

    def doctor_for_user(self, user_id: UUID, hospital_id: UUID) -> UUID | None:
        row = self._session.execute(
            text(
                """SELECT d.doctor_id
                   FROM ehospital.doctors d
                   JOIN ehospital.staff s ON s.staff_id = d.staff_id
                  WHERE s.user_id = :user_id
                    AND d.hospital_id = :hospital_id
                    AND s.hospital_id = :hospital_id
                    AND d.status = 'ACTIVE'
                  LIMIT 1"""
            ),
            {"user_id": user_id, "hospital_id": hospital_id},
        ).first()
        return UUID(str(row[0])) if row else None

    def get(self, prescription_id: UUID) -> Prescription | None:
        row = self._session.execute(
            text("""SELECT p.*, i.prescription_item_id, i.medicine_id, i.active_ingredient,
          i.dose, i.route, i.frequency, i.duration_days, i.prescribed_quantity, i.instructions
          FROM ehospital.prescriptions p JOIN ehospital.prescription_items i USING (prescription_id)
          WHERE p.prescription_id=:id ORDER BY i.prescription_item_id"""),
            {"id": prescription_id},
        ).all()
        if not row:
            return None
        m = row[0]._mapping
        items = tuple(
            PrescriptionItem(
                UUID(str(r._mapping["prescription_item_id"])),
                UUID(str(r._mapping["medicine_id"])),
                r._mapping["active_ingredient"],
                r._mapping["dose"],
                r._mapping["route"],
                r._mapping["frequency"],
                r._mapping["duration_days"],
                str(r._mapping["prescribed_quantity"]),
                r._mapping["instructions"],
            )
            for r in row
        )
        safety = None
        if m["safety_result"]:
            s = m["safety_result"]
            safety = SafetyResult(
                tuple(s.get("allergy_conflicts", [])),
                tuple(s.get("duplicate_therapy", [])),
                InteractionStatus(s["interaction_status"]),
                s.get("interaction_message"),
            )
        return Prescription(
            UUID(str(m["prescription_id"])),
            UUID(str(m["hospital_id"])),
            UUID(str(m["branch_id"])),
            UUID(str(m["consultation_id"])),
            UUID(str(m["patient_id"])),
            UUID(str(m["prescriber_id"])),
            m["valid_from"],
            m["valid_until"],
            items,
            PrescriptionStatus(m["status"]),
            m["finalized_at"],
            UUID(str(m["finalized_by"])) if m["finalized_by"] else None,
            safety,
            m["version"],
        )

    def save_finalized(
        self,
        prescription: Prescription,
        expected_version: int,
        hospital_id: UUID,
        branch_id: UUID,
    ) -> None:
        safety_result = prescription.safety
        if safety_result is None:
            raise ValueError("finalized prescription requires a safety result")
        safety: dict[str, Any] = {
            "allergy_conflicts": list(safety_result.allergy_conflicts),
            "duplicate_therapy": list(safety_result.duplicate_therapy),
            "interaction_status": safety_result.interaction_status.value,
            "interaction_message": safety_result.interaction_message,
        }
        result = cast(
            Any,
            self._session.execute(
                text("""UPDATE ehospital.prescriptions SET status='FINALIZED', finalized_at=:at,
          finalized_by=:by, safety_result=CAST(:safety AS jsonb), version=version+1
          WHERE prescription_id=:id AND hospital_id=:hospital AND branch_id=:branch
            AND status='DRAFT' AND version=:expected_version"""),
                {
                    "at": prescription.finalized_at,
                    "by": prescription.finalized_by,
                    "safety": json.dumps(safety),
                    "id": prescription.id,
                    "hospital": hospital_id,
                    "branch": branch_id,
                    "expected_version": expected_version,
                },
            ),
        )
        if result.rowcount != 1:
            raise ConflictError("Prescription was modified concurrently; retry")

    def patient_allergens(
        self, hospital_id: UUID, branch_id: UUID, patient_id: UUID
    ) -> Sequence[str]:
        del branch_id  # patient_allergies is hospital/patient scoped (no branch column)
        return [
            r[0]
            for r in self._session.execute(
                text(
                    "SELECT allergen FROM ehospital.patient_allergies WHERE hospital_id=:h AND patient_id=:p"  # noqa: E501
                ),
                {"h": hospital_id, "p": patient_id},
            ).all()
        ]

    def medicine_ingredient(
        self, medicine_id: UUID, hospital_id: UUID, branch_id: UUID
    ) -> str | None:
        del branch_id  # medicines are hospital-scoped (no branch column)
        row = self._session.execute(
            text(
                "SELECT active_ingredient FROM ehospital.medicines "
                "WHERE medicine_id=:id AND hospital_id=:h AND status='ACTIVE'"
            ),
            {"id": medicine_id, "h": hospital_id},
        ).first()
        if row is None or not row[0]:
            return None
        return str(row[0])

    def consultation_patient(
        self, consultation_id: UUID, hospital_id: UUID, branch_id: UUID
    ) -> UUID | None:
        row = self._session.execute(
            text(
                """SELECT v.patient_id
                   FROM ehospital.consultations c
                   JOIN ehospital.patient_visits v ON v.visit_id = c.visit_id
                  WHERE c.consultation_id = :c
                    AND c.hospital_id = :h
                    AND c.branch_id = :b
                    AND v.hospital_id = :h
                    AND v.branch_id = :b"""
            ),
            {"c": consultation_id, "h": hospital_id, "b": branch_id},
        ).first()
        return UUID(str(row[0])) if row else None

    def patient_accepts_care(self, patient_id: UUID, hospital_id: UUID, branch_id: UUID) -> bool:
        del branch_id
        row = self._session.execute(
            text(
                """SELECT 1 FROM ehospital.patients
                  WHERE patient_id = :p
                    AND hospital_id = :h
                    AND deceased_at IS NULL
                    AND status NOT IN ('MERGED','DEACTIVATED','DECEASED')"""
            ),
            {"p": patient_id, "h": hospital_id},
        ).first()
        return row is not None

    def active_ingredients(
        self, hospital_id: UUID, branch_id: UUID, patient_id: UUID
    ) -> Sequence[str]:
        return [
            str(r[0])
            for r in self._session.execute(
                text("""SELECT DISTINCT COALESCE(i.active_ingredient, m.active_ingredient)
          FROM ehospital.prescriptions p
          JOIN ehospital.prescription_items i USING (prescription_id)
          JOIN ehospital.medicines m ON m.medicine_id = i.medicine_id
          WHERE p.hospital_id=:h AND p.branch_id=:b AND p.patient_id=:p
            AND p.status='FINALIZED'
            AND m.hospital_id=:h
            AND (p.valid_until IS NULL OR p.valid_until >= CURRENT_DATE)"""),
                {"h": hospital_id, "b": branch_id, "p": patient_id},
            ).all()
            if r[0]
        ]
