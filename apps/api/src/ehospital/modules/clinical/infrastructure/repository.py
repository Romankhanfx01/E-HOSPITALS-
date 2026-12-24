from __future__ import annotations

from collections.abc import Sequence
from typing import Any, cast
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from ehospital.modules.clinical.domain.consultation import (
    Addendum,
    Consultation,
    ConsultationStatus,
    Diagnosis,
    Vital,
)
from ehospital.modules.clinical.domain.ports import ConsultationRepository
from ehospital.shared.errors import ConflictError


class PgConsultationRepository(ConsultationRepository):
    def __init__(self, session: Session) -> None:
        self.s = session

    def _map(self, row: Any) -> Consultation:
        m = row._mapping
        return Consultation(
            UUID(str(m["consultation_id"])),
            UUID(str(m["hospital_id"])),
            UUID(str(m["branch_id"])),
            UUID(str(m["visit_id"])),
            UUID(str(m["doctor_id"])),
            m["note_text"],
            m["assessment"],
            m["plan"],
            ConsultationStatus(m["status"]),
            m["finalized_at"],
            m["version"],
        )

    def get(self, id: UUID) -> Consultation | None:
        r = self.s.execute(
            text("SELECT * FROM ehospital.consultations WHERE consultation_id=:id"), {"id": id}
        ).first()
        return self._map(r) if r else None

    def doctor_for_user(self, user_id: UUID, hospital_id: UUID) -> UUID | None:
        row = self.s.execute(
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

    def context_is_scoped(
        self, visit_id: UUID, doctor_id: UUID, hospital_id: UUID, branch_id: UUID
    ) -> bool:
        row = self.s.execute(
            text(
                """SELECT 1
                   FROM ehospital.patient_visits v
                   JOIN ehospital.doctors d ON d.doctor_id=:doctor_id
                   JOIN ehospital.staff s ON s.staff_id=d.staff_id
                  WHERE v.visit_id=:visit_id
                    AND v.hospital_id=:hospital_id
                    AND v.branch_id=:branch_id
                    AND d.hospital_id=:hospital_id
                    AND s.hospital_id=:hospital_id"""
            ),
            {
                "visit_id": visit_id,
                "doctor_id": doctor_id,
                "hospital_id": hospital_id,
                "branch_id": branch_id,
            },
        ).first()
        return row is not None

    def visit_patient_accepts_care(
        self, visit_id: UUID, hospital_id: UUID, branch_id: UUID
    ) -> bool:
        row = self.s.execute(
            text(
                """SELECT 1
                   FROM ehospital.patient_visits v
                   JOIN ehospital.patients p ON p.patient_id = v.patient_id
                  WHERE v.visit_id = :visit_id
                    AND v.hospital_id = :hospital_id
                    AND v.branch_id = :branch_id
                    AND p.hospital_id = :hospital_id
                    AND p.deceased_at IS NULL
                    AND p.status NOT IN ('MERGED','DEACTIVATED','DECEASED')"""
            ),
            {"visit_id": visit_id, "hospital_id": hospital_id, "branch_id": branch_id},
        ).first()
        return row is not None

    def list_worklist(
        self, hospital_id: UUID, branch_id: UUID, doctor_id: UUID | None = None
    ) -> Sequence[Consultation]:
        rows = self.s.execute(
            text(
                "SELECT * FROM ehospital.consultations WHERE hospital_id=:h AND branch_id=:b AND (:d IS NULL OR doctor_id=:d) ORDER BY created_at"  # noqa: E501
            ),
            {"h": hospital_id, "b": branch_id, "d": doctor_id},
        ).all()
        return [self._map(r) for r in rows]

    def add(self, c: Consultation) -> None:
        self.s.execute(
            text(
                "INSERT INTO ehospital.consultations(consultation_id,hospital_id,branch_id,visit_id,doctor_id) VALUES (:id,:h,:b,:v,:d)"  # noqa: E501
            ),
            {"id": c.id, "h": c.hospital_id, "b": c.branch_id, "v": c.visit_id, "d": c.doctor_id},
        )

    def save(self, c: Consultation, expected_version: int) -> None:
        r = cast(
            Any,
            self.s.execute(
                text(
                    "UPDATE ehospital.consultations SET note_text=:n,assessment=:a,plan=:p,status=:st,finalized_at=:f,version=:v,updated_at=now() WHERE consultation_id=:id AND hospital_id=:h AND branch_id=:b AND version=:e"  # noqa: E501
                ),
                {
                    "n": c.note_text,
                    "a": c.assessment,
                    "p": c.plan,
                    "st": c.status.value,
                    "f": c.finalized_at,
                    "v": c.version,
                    "id": c.id,
                    "h": c.hospital_id,
                    "b": c.branch_id,
                    "e": expected_version,
                },
            ),
        )
        if r.rowcount != 1:
            raise ConflictError("Consultation was modified concurrently; retry")

    def add_vital(self, v: Vital, visit_id: UUID, hospital_id: UUID, branch_id: UUID) -> None:
        self.s.execute(
            text(
                "INSERT INTO ehospital.vital_signs(vital_id,hospital_id,branch_id,consultation_id,visit_id,vital_type,value_numeric,value_text,unit,measured_at,measured_by) VALUES (:id,:h,:b,:c,:visit,:t,:n,:x,:u,:m,:by)"  # noqa: E501
            ),
            {
                "id": v.id,
                "h": hospital_id,
                "b": branch_id,
                "visit": visit_id,
                "c": v.consultation_id,
                "t": v.vital_type,
                "n": v.value_numeric,
                "x": v.value_text,
                "u": v.unit,
                "m": v.measured_at,
                "by": v.measured_by,
            },
        )

    def add_diagnosis(self, d: Diagnosis, hospital_id: UUID, branch_id: UUID) -> None:
        self.s.execute(
            text(
                "INSERT INTO ehospital.diagnoses(diagnosis_id,hospital_id,branch_id,consultation_id,diagnosis_code,description,is_primary) VALUES (:id,:h,:b,:c,:code,:desc,:p)"  # noqa: E501
            ),
            {
                "id": d.id,
                "h": hospital_id,
                "b": branch_id,
                "c": d.consultation_id,
                "code": d.code,
                "desc": d.description,
                "p": d.is_primary,
            },
        )

    def add_addendum(self, a: Addendum, hospital_id: UUID, branch_id: UUID) -> None:
        self.s.execute(
            text(
                "INSERT INTO ehospital.consultation_addenda(addendum_id,hospital_id,branch_id,consultation_id,author_id,reason,addendum_text) VALUES (:id,:h,:b,:c,:by,:r,:t)"  # noqa: E501
            ),
            {
                "id": a.id,
                "h": hospital_id,
                "b": branch_id,
                "c": a.consultation_id,
                "by": a.author_id,
                "r": a.reason,
                "t": a.text,
            },
        )
