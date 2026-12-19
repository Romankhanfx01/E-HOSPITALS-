"""PostgreSQL department repository."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ehospital.modules.identity.domain.department import Department
from ehospital.modules.identity.domain.ports import DepartmentRepository


class PgDepartmentRepository(DepartmentRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: Row[Any]) -> Department:
        m = row._mapping
        return Department(
            id=UUID(str(m["department_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            branch_id=UUID(str(m["branch_id"])),
            name=str(m["name"]),
            code=str(m["code"]),
            description=m["department_type"],
            is_active=str(m["status"]) == "ACTIVE",
        )

    def add(self, department: Department) -> None:
        # The baseline schema names the free-text column ``department_type``.
        self._session.execute(
            text(
                """INSERT INTO ehospital.departments
                   (department_id, hospital_id, branch_id, code, name, department_type, status)
                   VALUES (:id, :hospital_id, :branch_id, :code, :name, :dtype, 'ACTIVE')"""
            ),
            {
                "id": department.id,
                "hospital_id": department.hospital_id,
                "branch_id": department.branch_id,
                "code": department.code,
                "name": department.name,
                "dtype": department.description,
            },
        )

    def get(self, department_id: UUID) -> Department | None:
        row = self._session.execute(
            text(
                """SELECT department_id, hospital_id, branch_id, code, name,
                          department_type, status
                   FROM ehospital.departments WHERE department_id = :id"""
            ),
            {"id": department_id},
        ).first()
        return self._to_domain(row) if row else None

    def list_by_hospital(self, hospital_id: UUID) -> Sequence[Department]:
        rows = self._session.execute(
            text(
                """SELECT department_id, hospital_id, branch_id, code, name,
                          department_type, status
                   FROM ehospital.departments
                   WHERE hospital_id = :hospital_id ORDER BY name"""
            ),
            {"hospital_id": hospital_id},
        ).all()
        return [self._to_domain(row) for row in rows]

    def list_user_departments(self, hospital_id: UUID, user_id: UUID) -> Sequence[str]:
        """Return department names for the top bar; scoped to the user's hospital."""
        rows = self._session.execute(
            text(
                """SELECT d.name FROM ehospital.departments d
                   JOIN ehospital.user_departments ud
                     ON ud.department_id = d.department_id
                   WHERE ud.user_id = :user_id AND ud.hospital_id = :hospital_id
                     AND d.hospital_id = :hospital_id
                   ORDER BY d.name"""
            ),
            {"user_id": user_id, "hospital_id": hospital_id},
        ).scalars()
        return [str(name) for name in rows]

    def assign_user_department(
        self,
        hospital_id: UUID,
        user_id: UUID,
        department_id: UUID,
        assigned_by: UUID | None,
    ) -> None:
        """Assign a user to a same-hospital department (idempotent)."""
        self._session.execute(
            text(
                """INSERT INTO ehospital.user_departments
                   (hospital_id, user_id, department_id, is_primary, assigned_by)
                   SELECT :hospital_id, :user_id, d.department_id, false, :assigned_by
                   FROM ehospital.departments d
                   WHERE d.department_id = :department_id AND d.hospital_id = :hospital_id
                   ON CONFLICT (user_id, department_id) DO NOTHING"""
            ),
            {
                "hospital_id": hospital_id,
                "user_id": user_id,
                "department_id": department_id,
                "assigned_by": assigned_by,
            },
        )
