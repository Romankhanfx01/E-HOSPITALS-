"""PostgreSQL staff repository with encrypted CNIC at rest."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ehospital.config import get_settings
from ehospital.modules.organization.domain.ports import StaffRepository
from ehospital.modules.organization.domain.staff import Staff, StaffStatus

_COLUMNS = (
    "staff_id, hospital_id, branch_id, user_id, employee_no, full_name, department_id, "
    "phone, email, designation, joining_date, cnic_last4, employment_status, "
    "created_at, updated_at"
)


class PgStaffRepository(StaffRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: Row[Any]) -> Staff:
        m = row._mapping
        return Staff(
            id=UUID(str(m["staff_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            branch_id=UUID(str(m["branch_id"])) if m["branch_id"] else UUID(int=0),
            employee_no=str(m["employee_no"]),
            full_name=str(m["full_name"]),
            department_id=UUID(str(m["department_id"])) if m["department_id"] else None,
            phone=m["phone"],
            email=m["email"],
            designation=m["designation"],
            joining_date=m["joining_date"],
            user_id=UUID(str(m["user_id"])) if m["user_id"] else None,
            cnic_last4=m["cnic_last4"],
            status=StaffStatus(str(m["employment_status"])),
            created_at=m["created_at"],
            updated_at=m["updated_at"],
        )

    def add(self, staff: Staff, *, cnic: str | None = None) -> None:
        key = get_settings().secret_key
        self._session.execute(
            text(
                """INSERT INTO ehospital.staff
                   (staff_id, hospital_id, branch_id, user_id, employee_no, full_name,
                    department_id, phone, email, designation, joining_date,
                    cnic_encrypted, cnic_search_hash, cnic_last4, employment_status,
                    created_at, updated_at)
                   VALUES (:id, :hospital_id, :branch_id, :user_id, :employee_no, :full_name,
                    :department_id, :phone, :email, :designation, :joining_date,
                    CASE WHEN CAST(:cnic AS text) IS NULL THEN NULL
                         ELSE pgp_sym_encrypt(CAST(:cnic AS text), CAST(:key AS text)) END,
                    CASE WHEN CAST(:cnic AS text) IS NULL THEN NULL
                         ELSE hmac(
                               convert_to(
                                   regexp_replace(
                                       upper(trim(CAST(:cnic AS text))), '[^A-Z0-9]', '', 'g'
                                   ),
                                   'UTF8'
                               ),
                               convert_to(:key, 'UTF8'), 'sha256'
                           ) END,
                    :cnic_last4, :status, :created_at, :updated_at)"""
            ),
            {
                "id": staff.id,
                "hospital_id": staff.hospital_id,
                "branch_id": staff.branch_id,
                "user_id": staff.user_id,
                "employee_no": staff.employee_no,
                "full_name": staff.full_name,
                "department_id": staff.department_id,
                "phone": staff.phone,
                "email": staff.email,
                "designation": staff.designation,
                "joining_date": staff.joining_date,
                "cnic": cnic,
                "key": key,
                "cnic_last4": staff.cnic_last4,
                "status": staff.status.value,
                "created_at": staff.created_at,
                "updated_at": staff.updated_at,
            },
        )

    def get(self, staff_id: UUID) -> Staff | None:
        row = self._session.execute(
            text(f"SELECT {_COLUMNS} FROM ehospital.staff WHERE staff_id = :id"),  # nosec B608 - static column list; bound params
            {"id": staff_id},
        ).first()
        return self._to_domain(row) if row else None

    def get_by_employee_no(self, hospital_id: UUID, employee_no: str) -> Staff | None:
        row = self._session.execute(
            text(
                f"SELECT {_COLUMNS} FROM ehospital.staff "  # nosec B608 - static column list; bound params
                "WHERE hospital_id = :hospital_id AND employee_no = :employee_no"
            ),
            {"hospital_id": hospital_id, "employee_no": employee_no},
        ).first()
        return self._to_domain(row) if row else None

    def find_by_cnic(
        self, hospital_id: UUID, cnic: str, *, exclude_staff_id: UUID | None = None
    ) -> Staff | None:
        row = self._session.execute(
            text(
                f"""SELECT {_COLUMNS} FROM ehospital.staff
                    WHERE hospital_id = :hospital_id
                      AND cnic_search_hash = hmac(
                           convert_to(
                               regexp_replace(
                                   upper(trim(CAST(:cnic AS text))), '[^A-Z0-9]', '', 'g'
                               ), 'UTF8'
                           ),
                           convert_to(CAST(:key AS text), 'UTF8'), 'sha256'
                       )
                      AND (CAST(:exclude AS uuid) IS NULL OR staff_id <> CAST(:exclude AS uuid))
                    LIMIT 1"""  # nosec B608 - static column list; bound params
            ),
            {
                "hospital_id": hospital_id,
                "cnic": cnic,
                "key": get_settings().secret_key,
                "exclude": str(exclude_staff_id) if exclude_staff_id else None,
            },
        ).first()
        return self._to_domain(row) if row else None

    def list_by_hospital(
        self,
        hospital_id: UUID,
        *,
        branch_id: UUID | None = None,
        department_id: UUID | None = None,
    ) -> Sequence[Staff]:
        rows = self._session.execute(
            text(
                f"""SELECT {_COLUMNS} FROM ehospital.staff
                    WHERE hospital_id = :hospital_id
                      AND (CAST(:branch_id AS uuid) IS NULL
                           OR branch_id = CAST(:branch_id AS uuid))
                      AND (CAST(:department_id AS uuid) IS NULL
                           OR department_id = CAST(:department_id AS uuid))
                    ORDER BY employee_no"""  # nosec B608 - static column list; bound params
            ),
            {
                "hospital_id": hospital_id,
                "branch_id": str(branch_id) if branch_id else None,
                "department_id": str(department_id) if department_id else None,
            },
        ).all()
        return [self._to_domain(row) for row in rows]

    def save(self, staff: Staff) -> None:
        self._session.execute(
            text(
                """UPDATE ehospital.staff SET
                     full_name = :full_name, department_id = :department_id,
                     phone = :phone, email = :email, designation = :designation,
                     employment_status = :status, updated_at = :updated_at
                   WHERE staff_id = :id AND hospital_id = :hospital_id"""
            ),
            {
                "id": staff.id,
                "hospital_id": staff.hospital_id,
                "full_name": staff.full_name,
                "department_id": staff.department_id,
                "phone": staff.phone,
                "email": staff.email,
                "designation": staff.designation,
                "status": staff.status.value,
                "updated_at": staff.updated_at,
            },
        )
