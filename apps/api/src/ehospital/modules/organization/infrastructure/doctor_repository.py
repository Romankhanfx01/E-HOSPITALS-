"""PostgreSQL doctor repository."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ehospital.modules.organization.domain.ports import DoctorRepository
from ehospital.modules.organization.domain.staff import Doctor, StaffStatus

_COLUMNS = (
    "doctor_id, staff_id, hospital_id, branch_id, registration_no, specialty, qualification, "
    "consultation_fee, credential_expiry, credential_alert_days, status, created_at, updated_at"
)


class PgDoctorRepository(DoctorRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: Row[Any]) -> Doctor:
        m = row._mapping
        return Doctor(
            id=UUID(str(m["doctor_id"])),
            staff_id=UUID(str(m["staff_id"])),
            hospital_id=UUID(str(m["hospital_id"])) if m["hospital_id"] else UUID(int=0),
            branch_id=UUID(str(m["branch_id"])) if m["branch_id"] else UUID(int=0),
            registration_no=str(m["registration_no"] or ""),
            credential_expiry=m["credential_expiry"],
            specialty=m["specialty"],
            qualification=m["qualification"],
            consultation_fee=Decimal(str(m["consultation_fee"] or "0")),
            credential_alert_days=int(m["credential_alert_days"] or 30),
            status=StaffStatus(str(m["status"] or "ACTIVE")),
            created_at=m["created_at"],
            updated_at=m["updated_at"],
        )

    def add(self, doctor: Doctor) -> None:
        self._session.execute(
            text(
                """INSERT INTO ehospital.doctors
                   (doctor_id, staff_id, hospital_id, branch_id, registration_no, specialty,
                    qualification, consultation_fee, credential_expiry,
                    credential_alert_days, status, created_at, updated_at)
                   VALUES (:id, :staff_id, :hospital_id, :branch_id, :registration_no,
                    :specialty, :qualification, :consultation_fee, :credential_expiry,
                    :credential_alert_days, :status, :created_at, :updated_at)"""
            ),
            self._params(doctor),
        )

    @staticmethod
    def _params(doctor: Doctor) -> dict[str, object]:
        return {
            "id": doctor.id,
            "staff_id": doctor.staff_id,
            "hospital_id": doctor.hospital_id,
            "branch_id": doctor.branch_id,
            "registration_no": doctor.registration_no,
            "specialty": doctor.specialty,
            "qualification": doctor.qualification,
            "consultation_fee": doctor.consultation_fee,
            "credential_expiry": doctor.credential_expiry,
            "credential_alert_days": doctor.credential_alert_days,
            "status": doctor.status.value,
            "created_at": doctor.created_at,
            "updated_at": doctor.updated_at,
        }

    def get(self, doctor_id: UUID) -> Doctor | None:
        row = self._session.execute(
            text(f"SELECT {_COLUMNS} FROM ehospital.doctors WHERE doctor_id = :id"),  # nosec B608 - static column list; bound params
            {"id": doctor_id},
        ).first()
        return self._to_domain(row) if row else None

    def get_by_staff(self, staff_id: UUID) -> Doctor | None:
        row = self._session.execute(
            text(f"SELECT {_COLUMNS} FROM ehospital.doctors WHERE staff_id = :staff_id"),  # nosec B608 - static column list; bound params
            {"staff_id": staff_id},
        ).first()
        return self._to_domain(row) if row else None

    def list_by_hospital(self, hospital_id: UUID) -> Sequence[Doctor]:
        rows = self._session.execute(
            text(
                f"SELECT {_COLUMNS} FROM ehospital.doctors "  # nosec B608 - static column list; bound params
                "WHERE hospital_id = :hospital_id ORDER BY registration_no"
            ),
            {"hospital_id": hospital_id},
        ).all()
        return [self._to_domain(row) for row in rows]

    def save(self, doctor: Doctor) -> None:
        self._session.execute(
            text(
                """UPDATE ehospital.doctors SET
                     registration_no = :registration_no, specialty = :specialty,
                     qualification = :qualification, consultation_fee = :consultation_fee,
                     credential_expiry = :credential_expiry,
                     credential_alert_days = :credential_alert_days,
                     status = :status, updated_at = :updated_at
                   WHERE doctor_id = :id AND hospital_id = :hospital_id"""
            ),
            self._params(doctor),
        )
